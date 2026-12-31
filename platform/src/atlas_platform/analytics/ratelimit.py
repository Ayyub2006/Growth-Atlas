"""A per-client sliding-window limiter for the collector (in-process, bounded)."""

import time
from collections import defaultdict, deque


class RateLimiter:
    # ponytail: per-process memory, so N workers allow N x limit. Fine for the single uvicorn worker
    # in docker-compose.yml; move the counter into Postgres or Caddy's rate_limit before scaling out.
    MAX_KEYS = 50_000

    def __init__(self, limit: int, window_s: float = 60.0):
        self.limit = limit
        self.window_s = window_s
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def reset(self) -> None:
        self._hits.clear()

    def allow(self, key: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        if len(self._hits) > self.MAX_KEYS:
            self._hits.clear()  # a flood of distinct clients must not grow memory without bound
        hits = self._hits[key]
        while hits and now - hits[0] > self.window_s:
            hits.popleft()
        if len(hits) >= self.limit:
            return False
        hits.append(now)
        return True
