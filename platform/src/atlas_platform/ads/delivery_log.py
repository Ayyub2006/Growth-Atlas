"""Batched delivery-reason counters: cheap on the request path, flushed in one call."""

import json
import threading
import time
from collections import Counter

import psycopg

from atlas_platform.ads.conn import writable

FLUSH_EVERY_S = 60
FLUSH_AT_KEYS = 200
MAX_KEYS = 5000  # bound memory if the database stays down; the oldest counts are simply lost


class DeliveryLog:
    def __init__(self) -> None:
        self._counts: Counter = Counter()
        self._lock = threading.Lock()
        self._last_flush = time.monotonic()

    def add(self, day, page: str, slot: str, placement_id: int, reason: str, n: int = 1) -> None:
        with self._lock:
            if (
                len(self._counts) < MAX_KEYS
                or (day, page, slot, placement_id, reason) in self._counts
            ):
                self._counts[(day, page, slot, placement_id, reason)] += n

    def due(self) -> bool:
        with self._lock:
            if not self._counts:
                return False
            return (
                len(self._counts) >= FLUSH_AT_KEYS
                or time.monotonic() - self._last_flush >= FLUSH_EVERY_S
            )

    def drain(self) -> list[dict]:
        with self._lock:
            items, self._counts = self._counts, Counter()
            self._last_flush = time.monotonic()
        return [
            {"day": str(d), "page_path": p, "slot": s, "placement_id": pid, "reason": r, "n": n}
            for (d, p, s, pid, r), n in items.items()
        ]

    def restore(self, rows: list[dict]) -> None:
        for r in rows:
            self.add(r["day"], r["page_path"], r["slot"], r["placement_id"], r["reason"], r["n"])


def flush(conn: psycopg.Connection, log: DeliveryLog) -> int:
    rows = log.drain()
    if not rows:
        return 0
    try:
        with writable(conn):
            conn.execute("SELECT ads.flush_delivery(%s::jsonb)", (json.dumps(rows),))
    except Exception:
        log.restore(rows)
        raise
    return len(rows)


class MinuteDedupe:
    """First-sight test for (session, placement, minute). Keeps the current and previous minute
    only, so memory is bounded by one minute of beacons; a restart forgets (at worst one extra
    measurable count per live session). # ponytail: in-process, so with N API workers a replay
    that lands on a different worker counts once per worker; move to the database if the API ever
    runs more than one worker."""

    KEEP_MINUTES = 2

    def __init__(self) -> None:
        self._seen: dict[int, set] = {}
        self._lock = threading.Lock()

    def first_time(self, session: str, placement_id: int, epoch: int) -> bool:
        minute = epoch // 60
        with self._lock:
            for old in [m for m in self._seen if m <= minute - self.KEEP_MINUTES]:
                del self._seen[old]
            bucket = self._seen.setdefault(minute, set())
            key = (session, placement_id)
            if key in bucket:
                return False
            bucket.add(key)
            return True


class BurstLimiter:
    """At most `limit` ad decisions per key per minute (a key is an IP or a session id): beyond
    that the caller gets house ads. Keeps the current and previous minute only. # ponytail:
    in-process and per worker; a distributed attacker or several workers multiply the limit.
    Ceiling: fine for the pilot's single API worker; move to the edge (Caddy/WAF) rate limit when
    traffic needs more than one worker."""

    MAX_KEYS = 50_000

    def __init__(self, limit: int = 30) -> None:
        self.limit = limit
        self._counts: dict[int, dict[str, int]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, epoch: int) -> bool:
        minute = epoch // 60
        with self._lock:
            for old in [m for m in self._counts if m < minute]:
                del self._counts[old]
            bucket = self._counts.setdefault(minute, {})
            if len(bucket) >= self.MAX_KEYS and key not in bucket:
                bucket.clear()  # bounded memory beats exact counting under a key flood
            bucket[key] = bucket.get(key, 0) + 1
            return bucket[key] <= self.limit
