import json

import httpx
from sqlalchemy import select

from app.core.config import Settings
from app.main import create_app
from app.models import Base, Participant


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


async def test_collab_privacy_projection_and_invite_controls() -> None:
    app = await _make_test_app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            created = (
                await client.post(
                    "/api/v1/gatherings",
                    json={
                        "title": "周五朋友聚餐",
                        "mode": "collab",
                        "city": "beijing",
                        "target_time": "2026-12-25T19:00:00+08:00",
                        "cuisine_keywords": ["家常菜"],
                        "participants": [
                            {
                                "display_name": "我",
                                "role": "host",
                                "origin": {"label": "通州北苑站", "lng": 116.647, "lat": 39.903},
                                "earliest_departure_at": "2026-12-25T18:10:00+08:00",
                                "budget_max": 150,
                                "budget_level": "any",
                                "private_note": "发起人私密备注XYZ",
                            }
                        ],
                    },
                )
            ).json()
            gid = created["id"]
            share_code = created["share_code"]
            host_secret = created["host_secret"]

            # Enable invite link
            inv = (
                await client.post(
                    f"/api/v1/gatherings/{gid}/invite/toggle",
                    headers={"X-Host-Secret": host_secret},
                    json={"action": "enable"},
                )
            ).json()
            assert inv["invite_enabled"] is True
            invite_token = inv["invite_token"]

            # Public summary exposes ZERO member names, origins, budgets, or notes.
            pub_resp = await client.get(
                f"/api/v1/g/{share_code}/public", params={"t": invite_token}
            )
            assert pub_resp.status_code == 200
            pub_text = pub_resp.text
            assert "通州北苑站" not in pub_text
            assert "发起人私密备注XYZ" not in pub_text
            assert "116.647" not in pub_text
            assert "display_name" not in pub_text

            # Xiaoman & Azhe join without registration.
            xm_resp = await client.post(
                f"/api/v1/g/{share_code}/participants",
                json={
                    "invite_token": invite_token,
                    "display_name": "小满",
                    "origin_label": "望京站",
                    "origin_lng": 116.4694,
                    "origin_lat": 39.9985,
                    "earliest_departure_at": "2026-12-25T18:15:00+08:00",
                    "budget_max": 80,
                    "budget_level": "must",
                    "private_note": "房租刚交想省点",
                },
            )
            assert xm_resp.status_code == 200
            xm_token = xm_resp.json()["participant_token"]

            az_resp = await client.post(
                f"/api/v1/g/{share_code}/participants",
                json={
                    "invite_token": invite_token,
                    "display_name": "阿哲",
                    "origin_label": "西二旗站",
                    "origin_lng": 116.3063,
                    "origin_lat": 40.0528,
                    "earliest_departure_at": "2026-12-25T18:10:00+08:00",
                    "budget_max": 120,
                    "budget_level": "prefer",
                    "private_note": "加班狗秘密备注",
                },
            )
            assert az_resp.status_code == 200

            # Audit Xiaoman's view using an isolated client so host cookie isn't attached.
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as xm_client:
                xm_view = (
                    await xm_client.get(
                        f"/api/v1/gatherings/{share_code}",
                        headers={"X-Participant-Token": xm_token},
                    )
                ).json()
            xm_text = json.dumps(xm_view, ensure_ascii=False)
            assert "通州北苑站" not in xm_text
            assert "西二旗站" not in xm_text
            assert "发起人私密备注XYZ" not in xm_text
            assert "加班狗秘密备注" not in xm_text
            assert "116.3063" not in xm_text
            assert "116.647" not in xm_text
            assert xm_view["my_profile"]["origin_label"] == "望京站"
            assert xm_view["my_profile"]["budget_max"] == 80
            summary_names = {m["display_name"] for m in xm_view["participants_summary"]}
            assert summary_names == {"我", "小满", "阿哲"}
            assert all(m["duration_min"] is not None for m in xm_view["participants_summary"])

            # Audit Host's view in collab mode: ALSO must hide others' origins/budgets/notes.
            host_view = (
                await client.get(
                    f"/api/v1/gatherings/{gid}",
                    headers={"X-Host-Secret": host_secret},
                )
            ).json()
            host_text = json.dumps(host_view, ensure_ascii=False)
            assert "望京站" not in host_text
            assert "西二旗站" not in host_text
            assert "房租刚交想省点" not in host_text
            assert "加班狗秘密备注" not in host_text

            # Disable invite -> old link returns 403 for anonymous visitor.
            await client.post(
                f"/api/v1/gatherings/{gid}/invite/toggle",
                headers={"X-Host-Secret": host_secret},
                json={"action": "disable"},
            )
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as anon:
                blocked = await anon.get(
                    f"/api/v1/g/{share_code}/public", params={"t": invite_token}
                )
                assert blocked.status_code == 403

            # Self-delete removes participant row from DB and bumps revision.
            del_resp = await client.delete(
                f"/api/v1/g/{share_code}/me",
                headers={"X-Participant-Token": xm_token},
            )
            assert del_resp.status_code == 200
            async with app.state.session_factory() as session:
                remaining = [
                    p.display_name for p in (await session.execute(select(Participant))).scalars()
                ]
            assert "小满" not in remaining
            assert set(remaining) == {"我", "阿哲"}
