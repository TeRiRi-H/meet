import asyncio
import time
from collections import deque
from typing import Protocol


class RateLimiter(Protocol):
    async def allow(self, key: str, max_requests: int, window_seconds: float) -> bool: ...


class InMemorySlidingWindowRateLimiter:
    """Single-process sliding window limiter backed by monotonic timestamps."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = {}
        self._lock = asyncio.Lock()

    async def allow(self, key: str, max_requests: int, window_seconds: float) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        async with self._lock:
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                return False
            bucket.append(now)
            return True

    async def reset(self) -> None:
        async with self._lock:
            self._buckets.clear()
