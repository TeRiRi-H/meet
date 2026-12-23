from datetime import UTC, datetime, timedelta

import httpx

from app.core.config import Settings
from app.main import create_app
from app.models import AnalyticsEvent, Base


async def test_admin_metrics_auth_excludes_demo_and_splits_confirm_vs_copy() -> None:
    cfg = Settings(
        app_env="test",
        admin_token="secret-admin-999",
        database_url="sqlite+aiosqlite:///:memory:",
        enable_cleanup_scheduler=False,
    )
    app = create_app(cfg)
    async with app.state.db_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    base = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
    async with app.state.session_factory() as session:
        session.add_all(
            [
                # Real events
                AnalyticsEvent(
                    host_key="host_a",
                    event_name="gathering_created",
                    is_demo=False,
                    created_at=base,
                ),
                AnalyticsEvent(
                    host_key="host_a",
                    event_name="gathering_created",
                    is_demo=False,
                    created_at=base + timedelta(days=2),
                ),
                AnalyticsEvent(
                    host_key="host_b",
                    event_name="gathering_created",
                    is_demo=False,
                    created_at=base + timedelta(days=1),
                ),
                AnalyticsEvent(event_name="proposal_generated", is_demo=False, created_at=base),
                AnalyticsEvent(event_name="proposal_generated", is_demo=False, created_at=base),
                AnalyticsEvent(event_name="proposal_confirmed", is_demo=False, created_at=base),
                AnalyticsEvent(event_name="group_message_copied", is_demo=False, created_at=base),
                AnalyticsEvent(event_name="group_message_copied", is_demo=False, created_at=base),
                AnalyticsEvent(event_name="invite_opened", is_demo=False, created_at=base),
                AnalyticsEvent(event_name="participant_submitted", is_demo=False, created_at=base),
                AnalyticsEvent(
                    event_name="participant_withdrawn",
                    is_demo=False,
                    event_metadata={"reason": "加班"},
                    created_at=base,
                ),
                # Demo events must be strictly excluded!
                AnalyticsEvent(
                    host_key="demo_host",
                    event_name="gathering_created",
                    is_demo=True,
                    created_at=base,
                ),
                AnalyticsEvent(event_name="proposal_confirmed", is_demo=True, created_at=base),
            ]
        )
        await session.commit()

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            unauth = await client.get("/api/v1/admin/metrics")
            assert unauth.status_code == 401
            wrong = await client.get(
                "/api/v1/admin/metrics", headers={"Authorization": "Bearer wrong"}
            )
            assert wrong.status_code == 401
            ok = await client.get(
                "/api/v1/admin/metrics", headers={"Authorization": "Bearer secret-admin-999"}
            )
            assert ok.status_code == 200
            m = ok.json()
            assert m["real_gatherings_created"] == 3
            assert m["demo_events_excluded"] == 2
            assert m["confirmation_rate"] == 0.5
            assert m["group_message_copy_rate"] == 1.0
            assert m["invite_open_to_submit_rate"] == 1.0
            assert m["withdraw_reasons"] == {"加班": 1}
            assert m["host_retention_30d_rate"] == 0.5
