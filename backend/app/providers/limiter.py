import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TypeVar

T = TypeVar("T")


class AsyncTokenBucket:
    """In-process async token bucket capping upstream QPS (default 2.5 < AMap's 3 QPS)."""

    def __init__(self, rate_per_sec: float = 2.5, capacity: float = 2.5) -> None:
        if rate_per_sec <= 0 or capacity <= 0:
            raise ValueError("rate_per_sec and capacity must be positive")
        self.rate_per_sec = rate_per_sec
        self.capacity = capacity
        self._tokens = capacity
        self._updated_at = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self, tokens: float = 1.0) -> None:
        while True:
            async with self._lock:
                now = time.monotonic()
                elapsed = now - self._updated_at
                self._tokens = min(self.capacity, self._tokens + elapsed * self.rate_per_sec)
                self._updated_at = now
                if self._tokens >= tokens:
                    self._tokens -= tokens
                    return
                wait_seconds = (tokens - self._tokens) / self.rate_per_sec
            await asyncio.sleep(wait_seconds)


class SingleflightGroup:
    """Deduplicates concurrent upstream misses for identical cache keys."""

    def __init__(self) -> None:
        self._inflight: dict[str, asyncio.Future[object]] = {}
        self._lock = asyncio.Lock()

    async def do(self, key: str, fn: Callable[[], Awaitable[T]]) -> T:
        async with self._lock:
            existing = self._inflight.get(key)
            if existing is not None:
                is_leader = False
                future = existing
            else:
                loop = asyncio.get_running_loop()
                future = loop.create_future()
                self._inflight[key] = future
                is_leader = True

        if not is_leader:
            return await future  # type: ignore[return-value]

        try:
            result = await fn()
            future.set_result(result)
            return result
        except BaseException as exc:
            future.set_exception(exc)
            # Mark exception retrieved when no follower awaited this future.
            if not future.cancelled():
                future.exception()
            raise
        finally:
            async with self._lock:
                self._inflight.pop(key, None)


@dataclass
class QuotaTracker:
    """Tracks daily/monthly upstream calls with warning (80%) and circuit break (98%)."""

    poi_monthly_limit: int = 5000
    route_daily_limit: int = 5000
    weather_daily_limit: int = 300000
    warning_ratio: float = 0.80
    circuit_break_ratio: float = 0.98
    _poi_month: str = field(default_factory=lambda: datetime.now(UTC).strftime("%Y-%m"))
    _poi_count: int = 0
    _route_day: str = field(default_factory=lambda: datetime.now(UTC).strftime("%Y-%m-%d"))
    _route_count: int = 0
    _weather_day: str = field(default_factory=lambda: datetime.now(UTC).strftime("%Y-%m-%d"))
    _weather_count: int = 0
    _cache_hits: int = 0

    def _roll_windows(self) -> None:
        now = datetime.now(UTC)
        month = now.strftime("%Y-%m")
        day = now.strftime("%Y-%m-%d")
        if month != self._poi_month:
            self._poi_month = month
            self._poi_count = 0
        if day != self._route_day:
            self._route_day = day
            self._route_count = 0
        if day != self._weather_day:
            self._weather_day = day
            self._weather_count = 0

    def record_call(self, kind: str) -> None:
        self._roll_windows()
        if kind == "poi":
            self._poi_count += 1
        elif kind == "route":
            self._route_count += 1
        elif kind == "weather":
            self._weather_count += 1

    def record_cache_hit(self) -> None:
        self._cache_hits += 1

    def usage_ratio(self, kind: str) -> float:
        self._roll_windows()
        if kind == "poi":
            return self._poi_count / self.poi_monthly_limit
        if kind == "route":
            return self._route_count / self.route_daily_limit
        if kind == "weather":
            return self._weather_count / self.weather_daily_limit
        return 0.0

    def is_warning(self, kind: str) -> bool:
        return self.usage_ratio(kind) >= self.warning_ratio

    def is_circuit_open(self, kind: str) -> bool:
        return self.usage_ratio(kind) >= self.circuit_break_ratio

    def snapshot(self) -> dict[str, object]:
        self._roll_windows()
        return {
            "poi_month": self._poi_month,
            "poi_used": self._poi_count,
            "poi_limit": self.poi_monthly_limit,
            "poi_ratio": round(self.usage_ratio("poi"), 4),
            "poi_warning": self.is_warning("poi"),
            "poi_circuit_open": self.is_circuit_open("poi"),
            "route_day": self._route_day,
            "route_used": self._route_count,
            "route_limit": self.route_daily_limit,
            "weather_day": self._weather_day,
            "weather_used": self._weather_count,
            "cache_hits": self._cache_hits,
        }
