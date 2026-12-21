"""In-memory abuse limits. SINGLE-INSTANCE ONLY: state lives in this process, so with two instances each has its own counters
(the effective limit doubles) and a restart or a free-tier sleep resets them. For more than one instance use a shared store (e.g. Redis)."""
from __future__ import annotations

import math
from collections import deque
from collections.abc import Callable

WINDOW_SECONDS = 60.0


class RateLimiter:
    """Sliding window: at most `limit` requests per key (an IP) in any 60 seconds. Memory is bounded by `max_keys`."""

    def __init__(self, limit: int, clock: Callable[[], float], max_keys: int = 10_000) -> None:
        self.limit, self.clock, self.max_keys = limit, clock, max_keys
        self._hits: dict[str, deque[float]] = {}

    def check(self, key: str) -> int:
        """0 = allowed (and counted). Otherwise the number of seconds to wait."""
        now = self.clock()
        q = self._hits.get(key)
        if q is None:
            if len(self._hits) >= self.max_keys:
                self._evict(now)
            q = self._hits[key] = deque()
        while q and q[0] <= now - WINDOW_SECONDS:
            q.popleft()
        if len(q) >= self.limit:
            return max(1, math.ceil(q[0] + WINDOW_SECONDS - now))
        q.append(now)
        return 0

    def _evict(self, now: float) -> None:
        for k in [k for k, q in self._hits.items() if not q or q[-1] <= now - WINDOW_SECONDS]:
            del self._hits[k]
        while len(self._hits) >= self.max_keys:          # still full: forget the oldest key
            del self._hits[next(iter(self._hits))]


class DailyCap:
    """At most `limit` admitted requests per UTC day, for everyone together."""

    def __init__(self, limit: int, clock: Callable[[], float]) -> None:
        self.limit, self.clock = limit, clock
        self._day, self._n = -1, 0

    def allow(self) -> bool:
        day = int(self.clock() // 86_400)
        if day != self._day:
            self._day, self._n = day, 0
        if self._n >= self.limit:
            return False
        self._n += 1
        return True
