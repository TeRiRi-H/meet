import sqlite3
from pathlib import Path

from alembic.config import Config

from alembic import command
from app.models import Base

EXPECTED_TABLES = {
    "memory_profiles",
    "gatherings",
    "participants",
    "candidate_restaurants",
    "route_estimates",
    "decision_snapshots",
    "votes",
    "poi_cache",
    "route_cache",
    "weather_cache",
    "analytics_events",
}


def test_models_metadata_contains_all_11_tables() -> None:
    assert set(Base.metadata.tables.keys()) == EXPECTED_TABLES
    votes_table = Base.metadata.tables["votes"]
    constraint_names = {c.name for c in votes_table.constraints}
    assert "uq_votes_snapshot_member_option" in constraint_names


def test_alembic_upgrade_downgrade_roundtrip(tmp_path: Path) -> None:
    db_path = tmp_path / "alembic_test.sqlite"
    backend_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{db_path.as_posix()}")

    command.upgrade(cfg, "head")
    with sqlite3.connect(db_path) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name != 'alembic_version'"
            ).fetchall()
        }
    assert tables == EXPECTED_TABLES

    command.downgrade(cfg, "base")
    with sqlite3.connect(db_path) as conn:
        remaining = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name != 'alembic_version'"
        ).fetchall()
    assert remaining == []

    command.upgrade(cfg, "head")
