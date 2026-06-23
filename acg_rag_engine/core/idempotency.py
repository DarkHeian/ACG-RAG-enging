"""Short-lived in-memory request de-duplication without retaining user history."""

import asyncio
from collections.abc import Awaitable, Callable
import time
from typing import TypeVar


T = TypeVar("T")


class RequestDeduplicator:
    def __init__(self, ttl_seconds: float = 60.0) -> None:
        self.ttl_seconds = ttl_seconds
        self._completed: dict[str, tuple[float, object]] = {}
        self._in_flight: dict[str, asyncio.Future[object]] = {}
        self._lock = asyncio.Lock()

    async def run(self, request_id: str, operation: Callable[[], Awaitable[T]]) -> T:
        now = time.monotonic()
        async with self._lock:
            self._completed = {key: value for key, value in self._completed.items() if value[0] > now}
            cached = self._completed.get(request_id)
            if cached:
                return cached[1]  # type: ignore[return-value]
            pending = self._in_flight.get(request_id)
            if pending is None:
                pending = asyncio.get_running_loop().create_future()
                self._in_flight[request_id] = pending
                owner = True
            else:
                owner = False
        if not owner:
            return await pending  # type: ignore[return-value]
        try:
            result = await operation()
            pending.set_result(result)
            async with self._lock:
                self._completed[request_id] = (time.monotonic() + self.ttl_seconds, result)
            return result
        except Exception as error:
            pending.set_exception(error)
            pending.exception()
            raise
        finally:
            async with self._lock:
                self._in_flight.pop(request_id, None)
