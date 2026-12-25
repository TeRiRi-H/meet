from datetime import UTC, datetime, timedelta, timezone

import httpx
from sqlalchemy import select

from app.agent.templates import render_final_notice
from app.core.config import Settings
from app.engine.conflict_resolver import evaluate_gathering
from app.engine.types import (
    ConstraintLevel,
    EngineInput,
    MemberInput,
    OpenWindow,
    OutcomeType,
    RestaurantInput,
    RouteInput,
    TravelMode,
)
from app.main import create_app
from app.models import Base
from app.models.memory import MemoryProfile
from app.providers.amap import WeightedOrigin, select_search_centers
from app.providers.city_hubs import CityHubRegistry, Coord
from app.providers.mock import haversine_km
from app.services.text_import import parse_restaurant_rules

CST = timezone(timedelta(hours=8))


async def _make_test_app():
    cfg = Settings(
        app_env="test",
        database_url="sqlite+aiosqlite:///:memory:",
        map_provider_mode="mock",
        allow_insecure_cookies=True,
        enable_cleanup_scheduler=False,
    )
    app = create_app(cfg)
    async with app.state.db_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return app


def test_inverse_speed_weighted_center_and_local_hub_snapping() -> None:
    registry = CityHubRegistry()
    all_hubs = registry.get_all_hubs("beijing")
    hot_hubs = registry.get_hot_areas("beijing")
    walk_origin = Coord(lng=116.4618, lat=39.9088)  # 国贸
    drive_origin = Coord(lng=116.3100, lat=39.9920)  # 海淀

    centers_equal = select_search_centers(
        [walk_origin, drive_origin], hot_hubs, max_centers=1, all_hubs=all_hubs
    )
    centers_weighted = select_search_centers(
        [walk_origin, drive_origin],
        hot_hubs,
        max_centers=2,
        weighted_origins=[
            WeightedOrigin(coord=walk_origin, mode=TravelMode.WALKING),
            WeightedOrigin(coord=drive_origin, mode=TravelMode.DRIVING),
        ],
        all_hubs=all_hubs,
    )
    assert len(centers_weighted) == 2
    assert haversine_km(centers_weighted[0], walk_origin) < haversine_km(
        centers_equal[0], walk_origin
    )
    # Snapped centers must be real local hubs and deduplicated >= 1.2 km apart.
    hub_coords = {(h.lng, h.lat) for h in all_hubs}
    assert (centers_weighted[0].lng, centers_weighted[0].lat) in hub_coords
    assert haversine_km(centers_weighted[0], centers_weighted[1]) >= 1.2


def test_engine_optional_commute_conflict_and_cuisine_match() -> None:
    target = datetime(2026, 12, 25, 19, 0, tzinfo=CST)
    win = [OpenWindow(start_minute=17 * 60, end_minute=22 * 60)]
    members = [
        MemberInput(
            id="m1",
            display_name="我",
            earliest_departure_at=target - timedelta(minutes=50),
            preferred_cuisines=["火锅"],
            max_commute_min=30,
        ),
        MemberInput(
            id="m2",
            display_name="朋友",
            earliest_departure_at=target - timedelta(minutes=50),
            budget_max=90,
            budget_level=ConstraintLevel.MUST,
        ),
    ]
    restaurants = [
        RestaurantInput(
            id="r_cheap_far",
            name="实惠火锅",
            avg_cost_est=80,
            open_windows=win,
            cuisine="火锅",
            tags=["火锅"],
        ),
        RestaurantInput(
            id="r_close_pricey",
            name="近处小馆",
            avg_cost_est=115,
            open_windows=win,
            cuisine="家常菜",
            tags=["家常菜"],
        ),
    ]
    routes = [
        RouteInput(restaurant_id="r_cheap_far", member_id="m1", duration_min=42),
        RouteInput(restaurant_id="r_cheap_far", member_id="m2", duration_min=20),
        RouteInput(restaurant_id="r_close_pricey", member_id="m1", duration_min=20),
        RouteInput(restaurant_id="r_close_pricey", member_id="m2", duration_min=18),
    ]
    res = evaluate_gathering(
        EngineInput(
            target_time=target,
            strict_arrival_time=False,
            members=members,
            restaurants=restaurants,
            routes=routes,
        )
    )
    assert res.outcome_type == OutcomeType.CONFLICT
    keys = {opt.option_key for opt in res.conflict_options}
    assert keys == {"keep_budget", "keep_time"}
    kb = next(opt for opt in res.conflict_options if opt.option_key == "keep_budget")
    kt = next(opt for opt in res.conflict_options if opt.option_key == "keep_time")
    assert kb.commute_over_min == 12
    assert kt.budget_over_yuan == 25
    assert "火锅" in kb.evaluation.matched_cuisines


def test_parse_restaurant_rules_and_cap() -> None:
    text = """
    1. 兰溪小馆（国贸店）人均¥98
    2. 四季民福烤鸭 人均128元
    【山茶小院·江浙菜】¥86/人 https://dpurl.cn/abc
    https://uri.amap.com/navigation?to=116.4618,39.9088,南门涮肉&mode=bus
    5. 聚宝源
    6. 多余的第六家店
    """
    hits = parse_restaurant_rules(text)
    assert len(hits) == 5
    names = [h.name for h in hits]
    assert "南门涮肉" in names
    assert "兰溪小馆" in names
    assert "四季民福烤鸭" in names
    assert "山茶小院·江浙菜" in names
    lanxi = next(h for h in hits if h.name == "兰溪小馆")
    assert lanxi.avg_cost_hint == 98
    assert lanxi.area_hint == "国贸店"
    nanmen = next(h for h in hits if h.name == "南门涮肉")
    assert nanmen.coord_lng == 116.4618
    assert nanmen.coord_lat == 39.9088


def test_render_final_notice_has_no_pii() -> None:
    notice = render_final_notice(
        target_time=datetime(2026, 12, 25, 19, 5, tzinfo=CST),
        restaurant_name="巷里小馆",
        near_station="中心站 C 口",
        avg_cost_est=92,
        max_duration_min=29,
        approved_count=2,
        total_members=3,
        nav_url="https://uri.amap.com/navigation?to=116.4,39.9,test",
        weekday_label="周五",
    )
    assert "巷里小馆" in notice
    assert "2/3 人" in notice
    assert "uri.amap.com" in notice
    assert "望京" not in notice


async def test_single_page_optional_create_field_cas_member_isolation_and_batch_import() -> None:
    app = await _make_test_app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Create with only city + origins + optional cuisine/commute (no target_time!).
            created = (
                await client.post(
                    "/api/v1/gatherings",
                    json={
                        "title": "极简推荐",
                        "mode": "collab",
                        "city": "beijing",
                        "participants": [
                            {
                                "display_name": "我",
                                "role": "host",
                                "origin": {"label": "国贸站", "lng": 116.4618, "lat": 39.9088},
                                "preferred_cuisines": ["火锅"],
                                "max_commute_min": 45,
                            },
                            {
                                "display_name": "朋友A",
                                "role": "member",
                                "origin": {"label": "望京站", "lng": 116.4694, "lat": 39.9985},
                            },
                        ],
                    },
                )
            )
            assert created.status_code == 200
            data = created.json()
            assert data["strict_arrival_time"] is False
            assert data["decision"] is not None
            assert data["final_notice_draft"]
            gid = data["id"]
            share_code = data["share_code"]
            host_secret = data["host_secret"]

            # 2. Field-level CAS: unrelated field change succeeds; stale same-field returns 409.
            rc_ok = await client.post(
                f"/api/v1/gatherings/{share_code}/recompute",
                headers={"X-Host-Secret": host_secret},
                json={
                    "expected_fields": {"strategy": "minimax", "cuisine_keywords": ["stale"]},
                    "strategy": "min_total",
                },
            )
            assert rc_ok.status_code == 200
            assert rc_ok.json()["strategy"] == "min_total"

            rc_conflict = await client.post(
                f"/api/v1/gatherings/{share_code}/recompute",
                headers={"X-Host-Secret": host_secret},
                json={
                    "expected_fields": {"strategy": "minimax"},
                    "strategy": "minimax",
                },
            )
            assert rc_conflict.status_code == 409
            assert "strategy" in rc_conflict.json()["error"]["details"]["conflict_fields"]

            # 3. Member-isolated concurrency + redacted activity log.
            inv = (
                await client.post(
                    f"/api/v1/gatherings/{gid}/invite/toggle",
                    headers={"X-Host-Secret": host_secret},
                    json={"action": "enable"},
                )
            ).json()
            token = inv["invite_token"]
            j1 = (
                await client.post(
                    f"/api/v1/g/{share_code}/participants",
                    json={
                        "invite_token": token,
                        "display_name": "小满",
                        "origin_label": "西直门站",
                        "origin_lng": 116.3554,
                        "origin_lat": 39.9403,
                    },
                )
            ).json()
            j2 = (
                await client.post(
                    f"/api/v1/g/{share_code}/participants",
                    json={
                        "invite_token": token,
                        "display_name": "阿哲",
                        "origin_label": "三元桥站",
                        "origin_lng": 116.4567,
                        "origin_lat": 39.9613,
                    },
                )
            ).json()
            t1, v1 = j1["participant_token"], j1["my_profile"]["row_version"]
            t2, v2 = j2["participant_token"], j2["my_profile"]["row_version"]

            # Both members update concurrently without passing room expected_revision -> both 200!
            u1 = await client.patch(
                f"/api/v1/g/{share_code}/me",
                headers={"X-Participant-Token": t1},
                json={"expected_participant_version": v1, "budget_max": 68, "budget_level": "must"},
            )
            u2 = await client.patch(
                f"/api/v1/g/{share_code}/me",
                headers={"X-Participant-Token": t2},
                json={"expected_participant_version": v2, "late_by_minutes": 20},
            )
            assert u1.status_code == 200
            assert u2.status_code == 200
            # Same member reusing stale row_version gets 409.
            u1_stale = await client.patch(
                f"/api/v1/g/{share_code}/me",
                headers={"X-Participant-Token": t1},
                json={"expected_participant_version": v1, "late_by_minutes": 10},
            )
            assert u1_stale.status_code == 409

            # Activity log redacts sensitive budget/address updates.
            log_text = " ".join(entry["summary"] for entry in u2.json()["recent_changes"])
            assert "68" not in log_text
            assert "西直门" not in log_text
            assert "有成员更新了出行或预算条件" in log_text
            assert "阿哲" in log_text and "20 分钟" in log_text

            # 4. Text parse + batch import restaurants.
            parsed = (
                await client.post(
                    f"/api/v1/gatherings/{share_code}/restaurants/parse-text",
                    headers={"X-Host-Secret": host_secret},
                    json={"text": "1. 兰溪小馆 人均¥98\n2. 四季民福 人均¥128"},
                )
            ).json()
            assert len(parsed["candidates"]) == 2
            imported = (
                await client.post(
                    f"/api/v1/gatherings/{share_code}/restaurants/batch-import",
                    headers={"X-Host-Secret": host_secret},
                    json={"items": parsed["candidates"]},
                )
            ).json()
            assert len(imported["imported_names"]) == 2

            # 5. Demo import-text endpoint works with zero keys.
            demo_res = await client.post(
                "/api/v1/demo/dinner/import-text",
                json={"text": "【山茶小院】人均¥88\n2. 南门涮肉 人均¥105"},
            )
            assert demo_res.status_code == 200
            assert set(demo_res.json()["imported_names"]) == {"山茶小院", "南门涮肉"}
            assert demo_res.json()["final_notice"]


async def test_memory_90_day_staleness_and_confirm() -> None:
    app = await _make_test_app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            saved = (
                await client.put(
                    "/api/v1/memory/profile",
                    json={
                        "memory_opt_in": True,
                        "preferences": {
                            "default_city": "beijing",
                            "default_origin_label": "国贸站",
                            "default_origin_lng": 116.4618,
                            "default_origin_lat": 39.9088,
                            "default_travel_mode": "transit",
                            "default_budget_max": 100,
                            "dietary_tags": [],
                            "favorite_poi_ids": [],
                            "blocked_poi_ids": [],
                        },
                    },
                )
            ).json()
            mem_token = saved["memory_token"]

            async with app.state.session_factory() as session:
                profile = (await session.execute(select(MemoryProfile))).scalar_one()
                profile.updated_at = datetime.now(UTC) - timedelta(days=95)
                await session.commit()

            stale = (
                await client.get(
                    "/api/v1/memory/profile", headers={"X-Memory-Token": mem_token}
                )
            ).json()
            assert stale["needs_reconfirm"] is True
            assert stale["stale_days"] >= 95

            confirmed = (
                await client.post(
                    "/api/v1/memory/confirm", headers={"X-Memory-Token": mem_token}
                )
            ).json()
            assert confirmed["needs_reconfirm"] is False
            assert confirmed["stale_days"] == 0


async def test_file_sqlite_provider_cache_write_no_lock(tmp_path) -> None:
    from app.models.cache import PoiCache, RouteCache
    from app.providers.base import ExternalRestaurant, RouteResult
    from app.providers.cache import (
        POI_CACHE_TTL_SECONDS,
        ROUTE_CACHE_TTL_SECONDS,
        LayeredCacheStore,
        poi_cache_key,
        route_cache_key,
    )
    from app.providers.mock import DemoMockProvider

    class CachingMockProvider(DemoMockProvider):
        def __init__(self, cache: LayeredCacheStore) -> None:
            super().__init__()
            self._cache = cache

        async def search_restaurants(
            self,
            city: str,
            center: Coord,
            radius_m: int = 2000,
            keywords: str | None = None,
        ) -> list[ExternalRestaurant]:
            items = await super().search_restaurants(city, center, radius_m, keywords)
            key = poi_cache_key(city, center.lng, center.lat, keywords)
            await self._cache.set(
                "poi",
                key,
                {"items": [i.model_dump(mode="json") for i in items]},
                POI_CACHE_TTL_SECONDS,
                city=city,
                geohash_5="test",
            )
            return items

        async def estimate_route(
            self,
            origin: Coord,
            dest: Coord,
            city_code: str,
            mode: TravelMode,
            depart_at: datetime,
            *,
            dest_id: str = "",
        ) -> RouteResult:
            res = await super().estimate_route(
                origin, dest, city_code, mode, depart_at, dest_id=dest_id
            )
            key = route_cache_key(origin.lng, origin.lat, dest_id, mode, depart_at)
            await self._cache.set(
                "route",
                key,
                res.model_dump(mode="json"),
                ROUTE_CACHE_TTL_SECONDS,
            )
            return res

    db_file = tmp_path / "cache_lock.db"
    cfg = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        map_provider_mode="mock",
        allow_insecure_cookies=True,
        enable_cleanup_scheduler=False,
    )
    app = create_app(cfg)
    cache_store = LayeredCacheStore(app.state.session_factory)
    caching_provider = CachingMockProvider(cache_store)
    app.state.providers.location = caching_provider
    app.state.providers.routing = caching_provider

    async with app.state.db_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/api/v1/gatherings",
                json={
                    "title": "WAL缓存并发测试",
                    "mode": "solo",
                    "city": "beijing",
                    "is_demo": True,
                    "participants": [
                        {
                            "display_name": "A",
                            "role": "host",
                            "origin": {"label": "国贸站", "lng": 116.4618, "lat": 39.9088},
                        },
                        {
                            "display_name": "B",
                            "role": "member",
                            "origin": {"label": "望京站", "lng": 116.4694, "lat": 39.9985},
                        },
                    ],
                },
            )
            assert resp.status_code == 200
            assert resp.json()["decision"]["recommended"] is not None

        async with app.state.session_factory() as session:
            poi_rows = list((await session.execute(select(PoiCache))).scalars())
            route_rows = list((await session.execute(select(RouteCache))).scalars())
            assert len(poi_rows) > 0
            assert len(route_rows) > 0


async def test_validation_error_chinese_format_and_relaxed_ranges() -> None:
    app = await _make_test_app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            bad = await client.post(
                "/api/v1/gatherings",
                json={
                    "title": "校验测试",
                    "mode": "solo",
                    "city": "shanghai",
                    "participants": [
                        {
                            "display_name": "我",
                            "role": "host",
                            "origin": {"label": "人民广场站", "lng": 121.4751, "lat": 31.2328},
                            "max_commute_min": 999,
                        }
                    ],
                },
            )
            assert bad.status_code == 422
            body = bad.json()
            assert body["error"]["code"] == "validation_error"
            assert "预期通勤时间" in body["error"]["message"]
            assert "300" in body["error"]["message"]

            ok = await client.post(
                "/api/v1/gatherings",
                json={
                    "title": "放宽范围测试",
                    "mode": "solo",
                    "city": "shanghai",
                    "participants": [
                        {
                            "display_name": "我",
                            "role": "host",
                            "origin": {"label": "人民广场站", "lng": 121.4751, "lat": 31.2328},
                            "max_commute_min": 3,
                            "budget_max": 20000,
                        }
                    ],
                },
            )
            assert ok.status_code == 200


async def test_china_cities_catalog_and_custom_city_meta_resolution() -> None:
    registry = CityHubRegistry()
    assert registry.resolve_city_meta("杭州") == ("0571", "330100")
    assert registry.resolve_city_meta("hangzhou") == ("0571", "330100")

    app = await _make_test_app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            res = (await client.get("/api/v1/cities")).json()
            cities = res["cities"]
            assert len(cities) >= 30
            names = {c["city_name"] for c in cities}
            assert {"北京", "上海", "杭州", "深圳", "成都"}.issubset(names)

            # Arbitrary custom city outside catalog works with origin city_code/adcode.
            created = await client.post(
                "/api/v1/gatherings",
                json={
                    "title": "大理碰面",
                    "mode": "solo",
                    "city": "大理",
                    "participants": [
                        {
                            "display_name": "我",
                            "role": "host",
                            "origin": {
                                "label": "大理古城",
                                "lng": 100.1636,
                                "lat": 25.6942,
                                "city_code": "0872",
                                "adcode": "532901",
                            },
                        }
                    ],
                },
            )
            assert created.status_code == 200
            assert created.json()["city"] == "大理"
