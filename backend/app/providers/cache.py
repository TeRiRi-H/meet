import asyncio
import hashlib
import time
from collections import OrderedDict
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.logging import get_logger
from app.engine.types import TravelMode
from app.models.cache import PoiCache, RouteCache, WeatherCache

logger = get_logger(__name__)

POI_CACHE_TTL_SECONDS = 7 * 24 * 3600
ROUTE_CACHE_TTL_SECONDS = 24 * 3600
WEATHER_CACHE_TTL_SECONDS = 30 * 60


def grid_bucket(lng: float, lat: float, precision: int = 2) -> str:
    """Coarse ~1km coordinate bucket used as geohash-like cache key suffix."""
    return f"{round(lng, precision):.{precision}f}_{round(lat, precision):.{precision}f}"


def poi_cache_key(city: str, lng: float, lat: float, keyword: str | None) -> str:
    norm_city = city.strip().lower()
    norm_kw = (keyword or "all").strip().lower()
    raw = f"{norm_city}:{grid_bucket(lng, lat, 2)}:{norm_kw}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    return f"poi:{norm_city}:{digest}"


def route_cache_key(
    origin_lng: float,
    origin_lat: float,
    dest_id: str,
    mode: TravelMode,
    depart_at: datetime,
) -> str:
    day_type = "weekend" if depart_at.weekday() >= 5 else "weekday"
    bucket_30m = f"{depart_at.hour:02d}{'00' if depart_at.minute < 30 else '30'}"
    raw = (
        f"{grid_bucket(origin_lng, origin_lat, 3)}->{dest_id}:{mode.value}:{day_type}:{bucket_30m}"
    )
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
    return f"route:{mode.value}:{digest}"


def weather_cache_key(adcode: str, target_date: str) -> str:
    return f"weather:{adcode.strip()}:{target_date.strip()}"


_MODEL_BY_NAMESPACE: dict[str, type[PoiCache] | type[RouteCache] | type[WeatherCache]] = {
    "poi": PoiCache,
    "route": RouteCache,
    "weather": WeatherCache,
}


class LayeredCacheStore:
    """Two-tier cache: bounded in-process LRU + PostgreSQL persistent cache tables."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
        max_memory_items: int = 512,
    ) -> None:
        self._session_factory = session_factory
        self._max_memory_items = max_memory_items
        self._memory: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()
        self._lock = asyncio.Lock()

    async def get(self, namespace: str, key: str) -> dict[str, Any] | None:
        mem_key = f"{namespace}:{key}"
        now_mono = time.monotonic()
        async with self._lock:
            hit = self._memory.get(mem_key)
            if hit is not None:
                expires_mono, payload = hit
                if expires_mono > now_mono:
                    self._memory.move_to_end(mem_key)
                    return payload
                del self._memory[mem_key]

        if self._session_factory is None:
            return None
        model = _MODEL_BY_NAMESPACE.get(namespace)
        if model is None:
            return None
        now_utc = datetime.now(UTC)
        async with self._session_factory() as session:
            stmt = select(model).where(model.cache_key == key)
            row = (await session.execute(stmt)).scalar_one_or_none()
            if row is None:
                return None
            expires_at = row.expires_at
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=UTC)
            if expires_at <= now_utc:
                return None
            remaining = max(1.0, (expires_at - now_utc).total_seconds())
            payload = dict(row.payload)

        await self._set_memory(mem_key, payload, remaining)
        return payload

    async def set(
        self,
        namespace: str,
        key: str,
        payload: dict[str, Any],
        ttl_seconds: int,
        *,
        city: str = "",
        geohash_5: str = "",
    ) -> None:
        mem_key = f"{namespace}:{key}"
        await self._set_memory(mem_key, payload, float(ttl_seconds))

        if self._session_factory is None:
            return
        model = _MODEL_BY_NAMESPACE.get(namespace)
        if model is None:
            return
        now_utc = datetime.now(UTC)
        expires_at = now_utc + timedelta(seconds=ttl_seconds)
        try:
            async with self._session_factory() as session:
                existing = (
                    await session.execute(select(model).where(model.cache_key == key))
                ).scalar_one_or_none()
                if existing is not None:
                    existing.payload = payload
                    existing.expires_at = expires_at
                    existing.created_at = now_utc
                elif model is PoiCache:
                    session.add(
                        PoiCache(
                            cache_key=key,
                            city=city,
                            geohash_5=geohash_5,
                            payload=payload,
                            created_at=now_utc,
                            expires_at=expires_at,
                        )
                    )
                else:
                    session.add(
                        model(
                            cache_key=key,
                            payload=payload,
                            created_at=now_utc,
                            expires_at=expires_at,
                        )
                    )
                await session.commit()
        except OperationalError as exc:
            logger.warning(
                "cache_db_write_skipped",
                extra={"namespace": namespace, "error": type(exc).__name__},
            )

    async def _set_memory(
        self,
        mem_key: str,
        payload: dict[str, Any],
        ttl_seconds: float,
    ) -> None:
        async with self._lock:
            self._memory[mem_key] = (time.monotonic() + ttl_seconds, payload)
            self._memory.move_to_end(mem_key)
            while len(self._memory) > self._max_memory_items:
                self._memory.popitem(last=False)
