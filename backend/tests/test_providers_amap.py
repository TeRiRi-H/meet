import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.core.exceptions import ExternalProviderError
from app.engine.types import TravelMode
from app.providers.amap import AmapProvider, select_search_centers
from app.providers.city_hubs import CityHubRegistry, Coord
from app.providers.limiter import AsyncTokenBucket, QuotaTracker

CST = timezone(timedelta(hours=8))


async def test_amap_poi_and_transit_and_weather_parsing() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        if request.url.path == "/v5/place/around":
            assert request.url.params["show_fields"] == "business"
            return httpx.Response(
                200,
                json={
                    "status": "1",
                    "pois": [
                        {
                            "id": "B001",
                            "name": "青禾砂锅",
                            "address": "西桥路66号",
                            "location": "116.4040,39.9150",
                            "type": "餐饮服务;中餐厅;家常菜",
                            "business": {
                                "cost": "72",
                                "opentime_week": "11:00-22:00",
                                "rating": "4.6",
                                "tag": "家常菜;砂锅",
                                "business_area": "西桥",
                            },
                        },
                        {
                            "id": "B002",
                            "name": "街角小馆",
                            "address": "老街9号",
                            "location": "116.4100,39.9200",
                            "business": {},
                        },
                    ],
                },
            )
        if request.url.path == "/v5/direction/transit/integrated":
            assert request.url.params["show_fields"] == "cost"
            assert request.url.params["date"] == "2026-12-25"
            assert request.url.params["time"] == "18-10"
            return httpx.Response(
                200,
                json={
                    "status": "1",
                    "route": {
                        "transits": [
                            {
                                "walking_distance": "420",
                                "cost": {"duration": "1450", "transit_fee": "4"},
                            }
                        ]
                    },
                },
            )
        if request.url.path == "/v3/weather/weatherInfo":
            assert request.url.params["extensions"] == "all"
            return httpx.Response(
                200,
                json={
                    "status": "1",
                    "forecasts": [
                        {
                            "city": "北京市",
                            "casts": [
                                {
                                    "date": "2026-12-25",
                                    "dayweather": "多云",
                                    "nightweather": "中雨",
                                    "nighttemp": "5",
                                    "nightpower": "6",
                                }
                            ],
                        }
                    ],
                },
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = AmapProvider(
            "fake_key",
            client=client,
            limiter=AsyncTokenBucket(rate_per_sec=100, capacity=100),
        )
        pois = await provider.search_restaurants(
            "beijing", Coord(lng=116.40, lat=39.91), keywords="家常菜"
        )
        assert len(pois) == 2
        assert pois[0].avg_cost_est == 72
        assert pois[0].open_hours_raw == "11:00-22:00"
        # Missing cost/opentime must remain None, never fabricated.
        assert pois[1].avg_cost_est is None
        assert pois[1].open_hours_raw is None

        # Second call hits cache with zero extra HTTP requests.
        before = len(captured)
        cached_pois = await provider.search_restaurants(
            "beijing", Coord(lng=116.40, lat=39.91), keywords="家常菜"
        )
        assert len(cached_pois) == 2
        assert len(captured) == before

        route = await provider.estimate_route(
            Coord(lng=116.35, lat=39.90),
            Coord(lng=116.40, lat=39.91),
            "010",
            TravelMode.TRANSIT,
            datetime(2026, 12, 25, 18, 10, tzinfo=CST),
            dest_id="B001",
        )
        assert route.duration_min == 25
        assert route.walk_distance_m == 420
        assert route.transit_cost_yuan == 4.0

        weather = await provider.get_forecast("110000", datetime(2026, 12, 25, 19, 0, tzinfo=CST))
        assert weather.condition_text == "中雨"
        assert weather.wind_level == 6
        assert weather.temperature_c == 5.0


async def test_amap_error_translation_and_quota_circuit_break() -> None:
    def qps_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=json.dumps(
                {"status": "0", "infocode": "10021", "info": "CUQPS_HAS_EXCEEDED_THE_LIMIT"}
            ),
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(qps_handler)) as client:
        provider = AmapProvider(
            "fake_key",
            client=client,
            limiter=AsyncTokenBucket(rate_per_sec=100, capacity=100),
        )
        with pytest.raises(ExternalProviderError) as exc:
            await provider.estimate_route(
                Coord(lng=116.35, lat=39.90),
                Coord(lng=116.40, lat=39.91),
                "010",
                TravelMode.DRIVING,
                datetime(2026, 12, 25, 18, 10, tzinfo=CST),
            )
        assert "并发受限" in exc.value.message

        quota = QuotaTracker(poi_monthly_limit=10)
        for _ in range(10):
            quota.record_call("poi")
        cb_provider = AmapProvider("fake_key", client=client, quota=quota)
        assert await cb_provider.search_restaurants("beijing", Coord(lng=116.4, lat=39.9)) == []


def test_select_search_centers() -> None:
    hubs = CityHubRegistry().get_hot_areas("beijing")
    centers = select_search_centers(
        [Coord(lng=116.31, lat=39.98), Coord(lng=116.46, lat=39.91)],
        hubs,
        max_centers=3,
    )
    assert 1 <= len(centers) <= 3


async def test_amap_transit_short_distance_falls_back_to_walking() -> None:
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.models import Base
    from app.providers.cache import LayeredCacheStore, route_cache_key

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    cache = LayeredCacheStore(async_sessionmaker(engine, expire_on_commit=False))

    paths_called: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths_called.append(request.url.path)
        if request.url.path == "/v5/direction/transit/integrated":
            # Simulate AMap returning empty transits when origin/destination are close or awkward.
            return httpx.Response(200, json={"status": "1", "route": {"transits": []}})
        if request.url.path == "/v5/direction/walking":
            return httpx.Response(
                200,
                json={
                    "status": "1",
                    "route": {
                        "paths": [
                            {
                                "distance": "320",
                                "cost": {"duration": "260"},
                            }
                        ]
                    },
                },
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = AmapProvider(
            "fake_key",
            cache=cache,
            client=client,
            limiter=AsyncTokenBucket(rate_per_sec=100, capacity=100),
        )
        depart = datetime(2026, 12, 25, 18, 10, tzinfo=CST)

        # Case 1: < 0.8 km transit skips transit endpoint and goes straight to walking.
        r_near = await provider.estimate_route(
            Coord(lng=121.4751, lat=31.2328),
            Coord(lng=121.4760, lat=31.2335),
            "021",
            TravelMode.TRANSIT,
            depart,
            dest_id="SH_NEAR",
        )
        assert r_near.duration_min == 5
        assert r_near.walk_distance_m == 320
        assert r_near.summary == "步行直达"
        assert paths_called == ["/v5/direction/walking"]

        # Case 2: ~1.5 km transit returns empty transits -> falls back to walking.
        paths_called.clear()
        r_mid = await provider.estimate_route(
            Coord(lng=121.4751, lat=31.2328),
            Coord(lng=121.4900, lat=31.2328),
            "021",
            TravelMode.TRANSIT,
            depart,
            dest_id="SH_MID",
        )
        assert r_mid.duration_min == 5
        assert r_mid.summary == "步行直达"
        assert paths_called == ["/v5/direction/transit/integrated", "/v5/direction/walking"]

        # Case 3: > 3 km empty transit returns duration_min=None and must NOT be cached.
        far_origin = Coord(lng=121.4000, lat=31.2000)
        far_dest = Coord(lng=121.5000, lat=31.2500)
        r_far = await provider.estimate_route(
            far_origin, far_dest, "021", TravelMode.TRANSIT, depart, dest_id="SH_FAR"
        )
        assert r_far.duration_min is None
        far_key = route_cache_key(
            far_origin.lng, far_origin.lat, "SH_FAR", TravelMode.TRANSIT, depart
        )
        assert await cache.get("route", far_key) is None

    await engine.dispose()
