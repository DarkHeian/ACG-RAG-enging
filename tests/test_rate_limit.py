import asyncio

import pytest

from acg_rag_engine.core import RateLimitExceeded, SlidingWindowRateLimiter


def test_limiter_isolated_by_caller_and_expires_requests() -> None:
    now = [100.0]
    limiter = SlidingWindowRateLimiter(limit=2, window_seconds=60, clock=lambda: now[0])

    async def run() -> None:
        await limiter.check("qqbot")
        await limiter.check("qqbot")
        await limiter.check("web-api")

        with pytest.raises(RateLimitExceeded):
            await limiter.check("qqbot")

        now[0] += 60
        await limiter.check("qqbot")

    asyncio.run(run())
