import httpx

from app.core.config import Settings
from app.core.event_bus import BusEvent
from app.main import create_app
from app.models import Base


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


async def test_optimistic_lock_votes_and_stale_marking() -> None:
    app = await _make_test_app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            created = (
                await client.post(
                    "/api/v1/gatherings",
                    json={
                        "title": "并发测试局",
                        "mode": "collab",
                        "city": "shanghai",
                        "target_time": "2026-12-25T19:00:00+08:00",
                        "participants": [
                            {
                                "display_name": "我",
                                "role": "host",
                                "origin": {"label": "人民广场站", "lng": 121.4751, "lat": 31.2328},
                                "earliest_departure_at": "2026-12-25T18:10:00+08:00",
                            }
                        ],
                    },
                )
            ).json()
            gid = created["id"]
            share_code = created["share_code"]
            host_secret = created["host_secret"]
            inv = (
                await client.post(
                    f"/api/v1/gatherings/{gid}/invite/toggle",
                    headers={"X-Host-Secret": host_secret},
                    json={"action": "enable"},
                )
            ).json()
            invite_token = inv["invite_token"]

            # Join with revision=1 succeeds -> revision becomes 2.
            j1 = await client.post(
                f"/api/v1/g/{share_code}/participants",
                json={
                    "invite_token": invite_token,
                    "expected_revision": 1,
                    "display_name": "小满",
                    "origin_label": "静安寺站",
                    "origin_lng": 121.4455,
                    "origin_lat": 31.2238,
                    "earliest_departure_at": "2026-12-25T18:15:00+08:00",
                },
            )
            assert j1.status_code == 200
            assert j1.json()["revision"] == 2
            xm_token = j1.json()["participant_token"]

            # Stale concurrent join with expected_revision=1 must fail with 409.
            j_stale = await client.post(
                f"/api/v1/g/{share_code}/participants",
                json={
                    "invite_token": invite_token,
                    "expected_revision": 1,
                    "display_name": "阿哲",
                    "origin_label": "徐家汇站",
                    "origin_lng": 121.4368,
                    "origin_lat": 31.1953,
                    "earliest_departure_at": "2026-12-25T18:10:00+08:00",
                },
            )
            assert j_stale.status_code == 409

            # Vote on revision=2 succeeds.
            v1 = await client.post(
                f"/api/v1/g/{share_code}/votes",
                headers={"X-Participant-Token": xm_token},
                json={"expected_revision": 2, "option_key": "top_1", "stance": "approve"},
            )
            assert v1.status_code == 200
            assert v1.json()["votes_summary"][0]["approve"] == 1
            assert v1.json()["votes_summary"][0]["is_stale"] is False

            # Update vote stance idempotently overwrites rather than duplicating.
            v2 = await client.post(
                f"/api/v1/g/{share_code}/votes",
                headers={"X-Participant-Token": xm_token},
                json={"expected_revision": 2, "option_key": "top_1", "stance": "reject"},
            )
            assert v2.status_code == 200
            assert v2.json()["votes_summary"][0]["approve"] == 0
            assert v2.json()["votes_summary"][0]["reject"] == 1

            # Verify EventBus broadcasts redacted event payload.
            async with app.state.event_bus.subscribe(gid) as queue:
                await app.state.event_bus.publish(
                    gid,
                    BusEvent(
                        event_type="snapshot_updated",
                        payload={"revision": 3, "is_stale": False, "outcome_type": "recommended"},
                        revision=3,
                    ),
                )
                ev = await queue.get()
                assert ev.event_type == "snapshot_updated"
                assert ev.payload["revision"] == 3

            # Unauthorized SSE request (fresh client without cookies) returns 403.
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as anon:
                unauth = await anon.get(f"/api/v1/gatherings/{gid}/events")
                assert unauth.status_code == 403
