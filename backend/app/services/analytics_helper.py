import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analytics import AnalyticsEvent


async def record_event(
    session: AsyncSession,
    event_name: str,
    *,
    is_demo: bool = False,
    gathering_id: uuid.UUID | None = None,
    host_key: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    session.add(
        AnalyticsEvent(
            gathering_id=gathering_id,
            host_key=host_key,
            event_name=event_name,
            is_demo=is_demo,
            event_metadata=metadata or {},
        )
    )
