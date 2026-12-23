from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select

from app.core.config import Settings
from app.main import create_app
from app.models import Base, Gathering, MemoryProfile, Participant, PoiCache
from app.workers.cleanup import run_daily_cleanup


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


async def test_memory_opt_in_recovery_and_delete() -> None:
    app = await _make_test_app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # Opt-out does not persist anything.
            r0 = await client.put(
                "/api/v1/memory/profile",
                json={"memory_opt_in": False, "preferences": {"default_city": "beijing"}},
            )
            assert r0.status_code == 200
            assert r0.json()["memory_opt_in"] is False
            async with app.state.session_factory() as session:
                assert list((await session.execute(select(MemoryProfile))).scalars()) == []

            # Opt-in encrypts preferences & creates recovery code.
            r1 = await client.put(
                "/api/v1/memory/profile",
                json={
                    "memory_opt_in": True,
                    "generate_recovery_code": True,
                    "preferences": {
                        "default_city": "beijing",
                        "default_origin_label": "国贸站",
                        "default_budget_max": 90,
                        "dietary_tags": ["不吃辣"],
                    },
                },
            )
            assert r1.status_code == 200
            body = r1.json()
            token = body["memory_token"]
            rec_code = body["recovery_code"]
            assert rec_code

            async with app.state.session_factory() as session:
                row = (await session.execute(select(MemoryProfile))).scalar_one()
                assert row.preferences_encrypted and "国贸站" not in row.preferences_encrypted
                assert row.recovery_code_hash and rec_code not in row.recovery_code_hash

            # Recover rotates token.
            r2 = await client.post("/api/v1/memory/recover", json={"recovery_code": rec_code})
            assert r2.status_code == 200
            new_token = r2.json()["memory_token"]
            assert new_token != token
            assert r2.json()["preferences"]["default_origin_label"] == "国贸站"

            # Old token no longer works.
            r_old = await client.get("/api/v1/memory/profile", headers={"X-Memory-Token": token})
            assert r_old.json()["memory_opt_in"] is False

            # Delete permanently wipes record.
            r_del = await client.delete(
                "/api/v1/memory/profile", headers={"X-Memory-Token": new_token}
            )
            assert r_del.status_code == 200
            assert r_del.json()["deleted"] is True
            async with app.state.session_factory() as session:
                assert list((await session.execute(select(MemoryProfile))).scalars()) == []


async def test_daily_cleanup_scrubs_30d_gatherings_and_expired_cache() -> None:
    app = await _make_test_app()
    now = datetime(2026, 12, 23, 3, 0, tzinfo=UTC)
    async with app.state.session_factory() as session:
        old_g = Gathering(
            share_code="OLD00001",
            host_secret_hash="a" * 64,
            mode="solo",
            city="beijing",
            target_time=now - timedelta(days=35),
        )
        fresh_g = Gathering(
            share_code="NEW00001",
            host_secret_hash="b" * 64,
            mode="solo",
            city="beijing",
            target_time=now - timedelta(days=10),
        )
        mem = MemoryProfile(
            memory_token_hash="c" * 64,
            memory_opt_in=True,
            preferences_encrypted="encrypted-blob",
        )
        session.add_all([old_g, fresh_g, mem])
        await session.flush()
        session.add_all(
            [
                Participant(
                    gathering_id=old_g.id,
                    display_name="旧成员",
                    origin_encrypted="enc-origin",
                    budget_max_encrypted="enc-budget",
                    private_note_encrypted="enc-note",
                    earliest_departure_at=now - timedelta(days=35),
                ),
                Participant(
                    gathering_id=fresh_g.id,
                    display_name="新成员",
                    origin_encrypted="keep-origin",
                    budget_max_encrypted="keep-budget",
                    private_note_encrypted="keep-note",
                    earliest_departure_at=now - timedelta(days=10),
                ),
                PoiCache(
                    cache_key="expired",
                    city="beijing",
                    payload={},
                    expires_at=now - timedelta(hours=1),
                ),
                PoiCache(
                    cache_key="alive",
                    city="beijing",
                    payload={},
                    expires_at=now + timedelta(days=3),
                ),
            ]
        )
        await session.commit()

    stats = await run_daily_cleanup(app.state.session_factory, now=now)
    assert stats == {
        "cleaned_gatherings": 1,
        "cleaned_participants": 1,
        "expired_cache_rows": 1,
    }
    async with app.state.session_factory() as session:
        old_p = (
            await session.execute(select(Participant).where(Participant.display_name == "旧成员"))
        ).scalar_one()
        fresh_p = (
            await session.execute(select(Participant).where(Participant.display_name == "新成员"))
        ).scalar_one()
        assert old_p.origin_encrypted is None
        assert old_p.budget_max_encrypted is None
        assert old_p.private_note_encrypted is None
        assert fresh_p.origin_encrypted == "keep-origin"
        assert (await session.execute(select(MemoryProfile))).scalar_one().preferences_encrypted
        cache_keys = {c.cache_key for c in (await session.execute(select(PoiCache))).scalars()}
        assert cache_keys == {"alive"}
    await app.state.db_engine.dispose()
