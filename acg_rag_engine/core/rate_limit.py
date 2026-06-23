"""A small in-memory sliding-window limiter for engine-facing query endpoints."""

import asyncio
from collections import defaultdict, deque
from collections.abc import Callable
import time


class RateLimitExceeded(Exception):
    def __init__(self, retry_after_seconds: int) -> None:
        self.retry_after_seconds = retry_after_seconds
        super().__init__(f"Rate limit exceeded; retry in {retry_after_seconds} seconds.")


class SlidingWindowRateLimiter:
    """Per-caller limiter; replace with a shared backend when running multiple processes."""

    def __init__(
        self,
        limit: int,
        window_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._clock = clock
        self._requests: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def check(self, caller_id: str) -> None:
        """Record an allowed call, or raise without recording a rejected request."""
        now = self._clock()
        async with self._lock:
            calls = self._requests[caller_id]
            while calls and now - calls[0] >= self.window_seconds:
                calls.popleft()
            if len(calls) >= self.limit:
                remaining = self.window_seconds - (now - calls[0])
                raise RateLimitExceeded(max(1, int(remaining) + 1))
            calls.append(now)
