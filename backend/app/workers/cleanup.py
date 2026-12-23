from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.logging import get_logger
from app.models.cache import PoiCache, RouteCache, WeatherCache
from app.models.gathering import Gathering
from app.models.participant import Participant

logger = get_logger(__name__)


async def run_daily_cleanup(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    now: datetime | None = None,
    retention_days: int = 30,
) -> dict[str, int]:
    """Scrub private fields from gatherings ended >= 30 days ago and drop expired cache rows."""
    current = now or datetime.now(UTC)
    cutoff = current - timedelta(days=retention_days)
    cleaned_gatherings = 0
    cleaned_participants = 0
    expired_cache_rows = 0

    async with session_factory() as session:
        old_gids = list(
            (
                await session.execute(
                    select(Gathering.id).where(
                        Gathering.target_time <= cutoff,
                        Gathering.privacy_cleaned_at.is_(None),
                    )
                )
            ).scalars()
        )
        if old_gids:
            part_res = await session.execute(
                update(Participant)
                .where(Participant.gathering_id.in_(old_gids))
                .values(
                    origin_encrypted=None,
                    budget_max_encrypted=None,
                    private_note_encrypted=None,
                )
            )
            cleaned_participants = int(part_res.rowcount or 0)
            await session.execute(
                update(Gathering)
                .where(Gathering.id.in_(old_gids))
                .values(privacy_cleaned_at=current)
            )
            cleaned_gatherings = len(old_gids)

        for model in (PoiCache, RouteCache, WeatherCache):
            del_res = await session.execute(delete(model).where(model.expires_at <= current))
            expired_cache_rows += int(del_res.rowcount or 0)

        await session.commit()

    stats = {
        "cleaned_gatherings": cleaned_gatherings,
        "cleaned_participants": cleaned_participants,
        "expired_cache_rows": expired_cache_rows,
    }
    logger.info("daily_cleanup_completed", extra=stats)
    return stats
