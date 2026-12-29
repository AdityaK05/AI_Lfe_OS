import math
import time
from collections import deque


class SlidingWindowLimiter:
    """In-process only: limits are per worker process."""

    SWEEP_THRESHOLD = 10_000

    def __init__(self, window_seconds: int, limits: dict[str, int]):
        self.window = window_seconds
        self.limits = limits
        self._hits: dict[tuple[str, str], deque[float]] = {}

    def check(self, bucket: str, identity: str) -> int | None:
        """Record a hit; return the Retry-After seconds when over the limit."""
        now = time.monotonic()
        if len(self._hits) > self.SWEEP_THRESHOLD:
            self._sweep(now)
        hits = self._hits.setdefault((bucket, identity), deque())
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        if len(hits) >= self.limits[bucket]:
            return max(1, math.ceil(hits[0] + self.window - now))
        hits.append(now)
        return None

    def _sweep(self, now: float) -> None:
        stale = [key for key, hits in self._hits.items() if not hits or hits[-1] <= now - self.window]
        for key in stale:
            del self._hits[key]
