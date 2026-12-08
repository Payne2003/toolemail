"""Async per-host and global rate limiter for polite, compliant HTTP crawling."""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict


class AsyncRateLimiter:
    """Enforces minimum interval between requests per host (and globally)."""

    def __init__(self, requests_per_second: float = 1.5) -> None:
        self.set_rate(requests_per_second)
        self._last_per_host: dict[str, float] = defaultdict(float)
        self._locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    def set_rate(self, requests_per_second: float) -> None:
        rps = max(0.1, float(requests_per_second))
        self._min_interval = 1.0 / rps

    async def acquire(self, host: str = "__global__") -> None:
        lock = self._locks[host]
        async with lock:
            now = time.monotonic()
            elapsed = now - self._last_per_host[host]
            wait = self._min_interval - elapsed
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_per_host[host] = time.monotonic()
