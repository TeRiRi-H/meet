import httpx
from sqlalchemy import select

from app.core.config import Settings
from app.main import create_app
from app.models import AnalyticsEvent, Base, Participant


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


async def test_demo_dinner_4_steps_zero_external_calls() -> None:
    app = await _make_test_app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            r1 = await client.get("/api/v1/demo/dinner")
            assert r1.status_code == 200
            d1 = r1.json()
            assert d1["is_demo"] is True
            assert d1["decision"]["recommended"]["name"] == "巷里小馆"

            r2 = await client.post("/api/v1/demo/dinner/step", json={"azhe_delayed": True})
            assert r2.status_code == 200
            assert r2.json()["decision"]["recommended"]["name"] == "松风小厨"

            r3 = await client.post(
                "/api/v1/demo/dinner/step",
                json={
                    "azhe_delayed": True,
                    "xiaoman_budget_cap": True,
                    "selected_option_key": "keep_budget",
                },
            )
            assert r3.status_code == 200
            d3 = r3.json()
            assert d3["decision"]["outcome_type"] == "conflict"
            assert "19:05 见，大家看行吗？" in d3["group_message"]
    assert app.state.providers.quota.snapshot()["poi_used"] == 0


async def test_city_hubs_and_v1_gathering_full_flow() -> None:
    app = await _make_test_app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            hubs = await client.get("/api/v1/cities/beijing/hubs", params={"q": "国贸"})
            assert hubs.status_code == 200
            assert hubs.json()["source"] == "static_local"
            assert hubs.json()["hubs"][0]["name"] == "国贸站"

            create_resp = await client.post(
                "/api/v1/gatherings",
                json={
                    "title": "周五同事局",
                    "mode": "solo",
                    "city": "beijing",
                    "target_time": "2026-12-25T19:00:00+08:00",
                    "cuisine_keywords": ["家常菜"],
                    "participants": [
                        {
                            "display_name": "我",
                            "role": "host",
                            "origin": {"label": "国贸站", "lng": 116.4618, "lat": 39.9088},
                            "earliest_departure_at": "2026-12-25T18:10:00+08:00",
                        },
                        {
                            "display_name": "小满",
                            "origin": {"label": "望京站", "lng": 116.4694, "lat": 39.9985},
                            "earliest_departure_at": "2026-12-25T18:15:00+08:00",
                            "budget_max": 95,
                            "budget_level": "must",
                            "private_note": "这周省一点",
                        },
                    ],
                },
            )
            assert create_resp.status_code == 200
            created = create_resp.json()
            gid = created["id"]
            share_code = created["share_code"]
            host_secret = created["host_secret"]
            assert created["revision"] == 1
            assert created["decision"]["ranked_options"]

            # Verify sensitive fields are encrypted at rest in database.
            async with app.state.session_factory() as session:
                xiaoman = (
                    await session.execute(
                        select(Participant).where(Participant.display_name == "小满")
                    )
                ).scalar_one()
                assert xiaoman.origin_encrypted and "望京" not in xiaoman.origin_encrypted
                assert xiaoman.budget_max_encrypted and "95" not in xiaoman.budget_max_encrypted
                assert (
                    xiaoman.private_note_encrypted
                    and "省一点" not in xiaoman.private_note_encrypted
                )

            # Switch strategy with valid revision -> revision 2.
            rec_resp = await client.post(
                f"/api/v1/gatherings/{gid}/recompute",
                headers={"X-Host-Secret": host_secret},
                json={"expected_revision": 1, "strategy": "min_total"},
            )
            assert rec_resp.status_code == 200
            assert rec_resp.json()["revision"] == 2
            assert rec_resp.json()["strategy"] == "min_total"

            # Stale expected_revision triggers 409 Conflict.
            conflict_resp = await client.post(
                f"/api/v1/gatherings/{gid}/recompute",
                headers={"X-Host-Secret": host_secret},
                json={"expected_revision": 1, "strategy": "minimax"},
            )
            assert conflict_resp.status_code == 409

            # Manual restaurant addition with host_provided fields.
            add_resp = await client.post(
                f"/api/v1/gatherings/{gid}/restaurants",
                headers={"X-Host-Secret": host_secret},
                json={
                    "expected_revision": 2,
                    "name": "朋友推荐小馆",
                    "near_station": "三里屯",
                    "coord_lng": 116.456,
                    "coord_lat": 39.934,
                    "avg_cost_est": 78,
                    "open_hours_raw": "11:00-22:00",
                },
            )
            assert add_resp.status_code == 200
            assert add_resp.json()["revision"] == 3
            options = add_resp.json()["decision"]["ranked_options"]
            target_rest = next(item for item in options if item["name"] == "朋友推荐小馆")
            assert target_rest["source"] == "host_provided"

            # Without LLM_API_KEY configured, chat falls back gracefully.
            chat_resp = await client.post(
                f"/api/v1/gatherings/{gid}/chat",
                headers={"X-Host-Secret": host_secret},
                json={"message": "小满晚十分钟走"},
            )
            assert chat_resp.status_code == 200
            assert chat_resp.json()["fallback_to_form"] is True
            assert chat_resp.json()["used_llm"] is False

            # Confirm proposal and track copy-message separately.
            confirm_resp = await client.post(
                f"/api/v1/gatherings/{gid}/confirm",
                headers={"X-Host-Secret": host_secret},
                json={"restaurant_id": target_rest["restaurant_id"]},
            )
            assert confirm_resp.status_code == 200
            assert "大家看行吗" in confirm_resp.json()["group_message"]

            copy_resp = await client.post(f"/api/v1/gatherings/{gid}/copy-message")
            assert copy_resp.status_code == 200

            ics_resp = await client.get(f"/api/v1/g/{share_code}/calendar.ics")
            assert ics_resp.status_code == 200
            assert "BEGIN:VCALENDAR" in ics_resp.text
            assert "望京" not in ics_resp.text
            assert "95" not in ics_resp.text

            async with app.state.session_factory() as session:
                events = [
                    row.event_name
                    for row in (await session.execute(select(AnalyticsEvent))).scalars()
                ]
            assert "proposal_confirmed" in events
            assert "group_message_copied" in events
