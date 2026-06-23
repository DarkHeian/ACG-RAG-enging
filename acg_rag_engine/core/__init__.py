"""Shared primitives (exceptions, logging, dependencies) live here."""

from .rate_limit import RateLimitExceeded, SlidingWindowRateLimiter

__all__ = ["RateLimitExceeded", "SlidingWindowRateLimiter"]
