from collections import Counter
from datetime import UTC, datetime, timedelta
from statistics import median
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analytics import AnalyticsEvent
from app.providers.factory import ProviderBundle


def _safe_ratio(numerator: int, denominator: int) -> float:
    return round(numerator / denominator, 4) if denominator > 0 else 0.0


async def compute_metrics(
    session: AsyncSession,
    providers: ProviderBundle,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Compute product validation funnel strictly excluding demo events."""
    current = now or datetime.now(UTC)
    real_events = list(
        (
            await session.execute(
                select(AnalyticsEvent)
                .where(AnalyticsEvent.is_demo.is_(False))
                .order_by(AnalyticsEvent.created_at.asc())
            )
        ).scalars()
    )
    demo_excluded = int(
        (
            await session.execute(
                select(func.count(AnalyticsEvent.id)).where(AnalyticsEvent.is_demo.is_(True))
            )
        ).scalar_one()
    )

    counts = Counter(ev.event_name for ev in real_events)
    created_at_by_gid: dict[str, datetime] = {}
    first_proposal_secs: list[float] = []
    withdraw_reasons: Counter[str] = Counter()
    host_dates_30d: dict[str, list[datetime]] = {}
    cutoff_30d = current - timedelta(days=30)

    for ev in real_events:
        ts = ev.created_at if ev.created_at.tzinfo else ev.created_at.replace(tzinfo=UTC)
        gid = str(ev.gathering_id) if ev.gathering_id else None
        if ev.event_name == "gathering_created":
            if gid and gid not in created_at_by_gid:
                created_at_by_gid[gid] = ts
            if ev.host_key and ts >= cutoff_30d:
                host_dates_30d.setdefault(ev.host_key, []).append(ts)
        elif ev.event_name == "proposal_generated" and gid in created_at_by_gid:
            delta = (ts - created_at_by_gid[gid]).total_seconds()
            if delta >= 0:
                first_proposal_secs.append(delta)
            created_at_by_gid.pop(gid, None)
        elif ev.event_name == "participant_withdrawn":
            reason = str((ev.event_metadata or {}).get("reason") or "unspecified")
            withdraw_reasons[reason] += 1

    total_hosts_30d = len(host_dates_30d)
    returning_hosts_30d = sum(1 for visits in host_dates_30d.values() if len(visits) >= 2)
    generated = counts["proposal_generated"]
    confirmed = counts["proposal_confirmed"]
    copied = counts["group_message_copied"]
    changed = counts["constraints_changed"]
    resolved = counts["recompute_resolved"]
    opened = counts["invite_opened"]
    submitted = counts["participant_submitted"]

    return {
        "real_gatherings_created": counts["gathering_created"],
        "proposals_generated": generated,
        "median_seconds_to_first_proposal": (
            round(float(median(first_proposal_secs)), 2) if first_proposal_secs else None
        ),
        "confirmation_rate": _safe_ratio(confirmed, generated),
        "group_message_copy_rate": _safe_ratio(copied, generated),
        "proposals_confirmed": confirmed,
        "group_messages_copied": copied,
        "recompute_success_rate": _safe_ratio(resolved, changed),
        "invite_open_to_submit_rate": _safe_ratio(submitted, opened),
        "withdraw_reasons": dict(withdraw_reasons),
        "host_retention_30d_rate": _safe_ratio(returning_hosts_30d, total_hosts_30d),
        "hosts_active_30d": total_hosts_30d,
        "hosts_returning_30d": returning_hosts_30d,
        "provider_quota": providers.quota.snapshot(),
        "demo_events_excluded": demo_excluded,
    }
