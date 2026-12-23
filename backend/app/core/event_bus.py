import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(slots=True, frozen=True)
class BusEvent:
    event_type: str
    payload: dict[str, Any]
    revision: int | None = None


class EventBus(Protocol):
    async def publish(self, topic: str, event: BusEvent) -> None: ...

    def subscribe(self, topic: str) -> AsyncIterator[asyncio.Queue[BusEvent]]: ...


class InMemoryEventBus:
    """Single-process async pub/sub bus powering SSE updates per gathering."""

    def __init__(self, max_queue_size: int = 100) -> None:
        self._max_queue_size = max_queue_size
        self._subscribers: dict[str, set[asyncio.Queue[BusEvent]]] = {}
        self._lock = asyncio.Lock()

    async def publish(self, topic: str, event: BusEvent) -> None:
        async with self._lock:
            queues = list(self._subscribers.get(topic, ()))
        for queue in queues:
            if queue.full():
                with suppress(asyncio.QueueEmpty):
                    queue.get_nowait()
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                continue

    @asynccontextmanager
    async def subscribe(self, topic: str) -> AsyncIterator[asyncio.Queue[BusEvent]]:
        queue: asyncio.Queue[BusEvent] = asyncio.Queue(maxsize=self._max_queue_size)
        async with self._lock:
            self._subscribers.setdefault(topic, set()).add(queue)
        try:
            yield queue
        finally:
            async with self._lock:
                group = self._subscribers.get(topic)
                if group is not None:
                    group.discard(queue)
                    if not group:
                        del self._subscribers[topic]

    async def subscriber_count(self, topic: str) -> int:
        async with self._lock:
            return len(self._subscribers.get(topic, ()))
