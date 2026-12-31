"""Persistent crawl queue on Postgres. Leasing uses FOR UPDATE SKIP LOCKED."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from psycopg_pool import AsyncConnectionPool

from atlas_engine.redact import redact_contacts
from atlas_engine.urls import canonicalize, url_fingerprint

MAX_ATTEMPTS = 5
STATES = ("pending", "leased", "done", "failed", "dead")


class ContactInUrl(ValueError):
    """A URL that carries contact details is never queued: it cannot be redacted and still fetched."""


@dataclass(frozen=True)
class QueueItem:
    id: int
    source_id: str
    url: str
    fingerprint: str
    priority: int
    depth: int
    attempts: int


def _utc_now() -> datetime:
    return datetime.now(UTC)


_LEASE = """
WITH picked AS (
    SELECT id FROM queue
    WHERE source_id = %s AND state = 'pending' AND not_before <= %s
    ORDER BY priority DESC, id
    FOR UPDATE SKIP LOCKED
    LIMIT %s
)
UPDATE queue q
SET state = 'leased', attempts = q.attempts + 1, lease_expires_at = %s,
    leased_by = %s, updated_at = %s
FROM picked WHERE q.id = picked.id
RETURNING q.id, q.source_id, q.url, q.fingerprint, q.priority, q.depth, q.attempts
"""


class Frontier:
    def __init__(self, pool: AsyncConnectionPool, *, clock: Callable[[], datetime] = _utc_now):
        self._pool = pool
        self._clock = clock

    async def add(
        self,
        source_id: str,
        url: str,
        *,
        priority: int = 0,
        depth: int = 0,
        not_before: datetime | None = None,
    ) -> bool:
        now = self._clock()
        canonical = canonicalize(url)
        if redact_contacts(canonical)[1]:
            raise ContactInUrl("url contains contact details")
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "INSERT INTO queue (source_id, url, fingerprint, priority, depth, not_before, "
                "created_at, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (source_id, fingerprint) DO NOTHING RETURNING id",
                (
                    source_id,
                    canonical,
                    url_fingerprint(canonical),
                    priority,
                    depth,
                    not_before or now,
                    now,
                    now,
                ),
            )
            return await cur.fetchone() is not None

    async def lease(
        self, source_id: str, n: int, lease_seconds: float = 120, *, worker_id: str
    ) -> list[QueueItem]:
        now = self._clock()
        expires = now + timedelta(seconds=lease_seconds)
        async with self._pool.connection() as conn:
            cur = await conn.execute(_LEASE, (source_id, now, n, expires, worker_id, now))
            rows = await cur.fetchall()
        items = [QueueItem(*row) for row in rows]
        return sorted(items, key=lambda i: (-i.priority, i.id))

    async def extend(self, item_id: int, seconds: float) -> None:
        now = self._clock()
        async with self._pool.connection() as conn:
            await conn.execute(
                "UPDATE queue SET lease_expires_at = %s, updated_at = %s "
                "WHERE id = %s AND state = 'leased'",
                (now + timedelta(seconds=seconds), now, item_id),
            )

    async def complete(self, item_id: int, *, revisit_after: timedelta | None = None) -> None:
        now = self._clock()
        async with self._pool.connection() as conn:
            if revisit_after is None:
                await conn.execute(
                    "UPDATE queue SET state = 'done', lease_expires_at = NULL, updated_at = %s "
                    "WHERE id = %s",
                    (now, item_id),
                )
            else:
                await conn.execute(
                    "UPDATE queue SET state = 'pending', attempts = 0, not_before = %s, "
                    "lease_expires_at = NULL, updated_at = %s WHERE id = %s",
                    (now + revisit_after, now, item_id),
                )

    async def fail(self, item_id: int, *, retry_in: float | None, reason: str) -> None:
        now = self._clock()
        retry_at = now + timedelta(seconds=retry_in or 0)
        async with self._pool.connection() as conn:
            await conn.execute(
                "UPDATE queue SET last_error = %s, lease_expires_at = NULL, updated_at = %s, "
                "state = CASE WHEN %s OR attempts >= %s THEN 'dead' ELSE 'pending' END, "
                "not_before = %s WHERE id = %s",
                (
                    redact_contacts(reason)[0][:200],
                    now,
                    retry_in is None,
                    MAX_ATTEMPTS,
                    retry_at,
                    item_id,
                ),
            )

    async def release(self, item_id: int, *, retry_in: float) -> None:
        """Return a leased item untouched (a stop, not a failure): the attempt is not counted."""
        now = self._clock()
        async with self._pool.connection() as conn:
            await conn.execute(
                "UPDATE queue SET state = 'pending', attempts = GREATEST(attempts - 1, 0), "
                "not_before = %s, lease_expires_at = NULL, updated_at = %s "
                "WHERE id = %s AND state = 'leased'",
                (now + timedelta(seconds=retry_in), now, item_id),
            )

    async def reclaim_expired(self) -> int:
        now = self._clock()
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "UPDATE queue SET state = CASE WHEN attempts >= %s THEN 'dead' ELSE 'pending' END, "
                "lease_expires_at = NULL, updated_at = %s "
                "WHERE state = 'leased' AND lease_expires_at < %s",
                (MAX_ATTEMPTS, now, now),
            )
            return cur.rowcount

    async def counts(self, source_id: str) -> dict[str, int]:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT state, count(*) FROM queue WHERE source_id = %s GROUP BY state",
                (source_id,),
            )
            found = dict(await cur.fetchall())
        return {state: int(found.get(state, 0)) for state in STATES}
