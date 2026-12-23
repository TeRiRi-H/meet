import asyncio
import time
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.engine.types import TravelMode
from app.models import Base
from app.providers.cache import (
    LayeredCacheStore,
    poi_cache_key,
    route_cache_key,
    weather_cache_key,
)
from app.providers.limiter import AsyncTokenBucket, QuotaTracker, SingleflightGroup


async def test_singleflight_deduplicates_concurrent_misses() -> None:
    group = SingleflightGroup()
    calls = 0

    async def expensive() -> dict[str, int]:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.05)
        return {"value": 42}

    results = await asyncio.gather(*(group.do("k1", expensive) for _ in range(10)))
    assert calls == 1
    assert all(item == {"value": 42} for item in results)


async def test_token_bucket_throttles_qps() -> None:
    bucket = AsyncTokenBucket(rate_per_sec=10.0, capacity=1.0)
    start = time.monotonic()
    for _ in range(3):
        await bucket.acquire()
    elapsed = time.monotonic() - start
    # First token immediate, next two require ~0.2s total at 10 req/s.
    assert elapsed >= 0.16


def test_quota_tracker_warning_and_circuit_break() -> None:
    tracker = QuotaTracker(poi_monthly_limit=10)
    for _ in range(7):
        tracker.record_call("poi")
    assert not tracker.is_warning("poi")
    tracker.record_call("poi")
    assert tracker.is_warning("poi")
    assert not tracker.is_circuit_open("poi")
    tracker.record_call("poi")
    tracker.record_call("poi")
    assert tracker.is_circuit_open("poi")


async def test_layered_cache_persists_and_expires() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    store = LayeredCacheStore(factory)
    p_key = poi_cache_key("beijing", 116.46, 39.91, "家常菜")
    r_key = route_cache_key(
        116.46, 39.91, "dest1", TravelMode.TRANSIT, datetime(2026, 12, 25, 18, 12, tzinfo=UTC)
    )
    w_key = weather_cache_key("110000", "2026-12-25")

    await store.set("poi", p_key, {"items": [1]}, 60, city="beijing", geohash_5="wx4g")
    await store.set("route", r_key, {"duration_min": 24}, 60)
    await store.set("weather", w_key, {"condition_text": "晴"}, 0)

    # Read from a fresh cache instance to verify DB persistence fallback.
    cold_store = LayeredCacheStore(factory)
    assert await cold_store.get("poi", p_key) == {"items": [1]}
    assert await cold_store.get("route", r_key) == {"duration_min": 24}
    assert await cold_store.get("weather", w_key) is None
    await engine.dispose()
