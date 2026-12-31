"""Quarantine: anything the engine could not turn into data is kept with a reason, never dropped."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime

from psycopg_pool import AsyncConnectionPool

from atlas_engine.redact import redact_contacts
from atlas_engine.urls import url_fingerprint

MAX_TEXT = 500


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _clean(text: str) -> str:
    """Redact first, then truncate, so a contact can never survive as a fragment."""
    return redact_contacts(text)[0][:MAX_TEXT]


def _fingerprint(url: str) -> str:
    try:
        return url_fingerprint(url)
    except ValueError:
        return hashlib.sha256(url.encode("utf-8", errors="replace")).hexdigest()


class Quarantine:
    def __init__(self, pool: AsyncConnectionPool, *, clock: Callable[[], datetime] = _utc_now):
        self._pool = pool
        self._clock = clock

    async def add(
        self,
        *,
        source_id: str,
        url: str,
        snapshot_sha256: str | None,
        stage: str,
        error_code: str,
        detail: str = "",
        raw_excerpt: str = "",
        ordinal: int = 0,
        parser_version: str = "",
    ) -> None:
        now = self._clock()
        async with self._pool.connection() as conn:
            await conn.execute(
                "INSERT INTO quarantine (source_id, url, url_fp, snapshot_sha256, ordinal, stage, "
                "error_code, detail, raw_excerpt, parser_version, first_seen, last_seen) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (url_fp, (coalesce(snapshot_sha256, '')), ordinal, stage) DO UPDATE "
                "SET attempts = quarantine.attempts + 1, last_seen = EXCLUDED.last_seen, "
                "error_code = EXCLUDED.error_code, detail = EXCLUDED.detail, status = 'open'",
                (
                    source_id,
                    _clean(url),
                    _fingerprint(url),
                    snapshot_sha256,
                    ordinal,
                    stage,
                    error_code[:100],
                    _clean(detail),
                    _clean(raw_excerpt),
                    parser_version,
                    now,
                    now,
                ),
            )

    async def resolve(self, *, snapshot_sha256: str, stage: str, ordinal: int = 0) -> int:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "UPDATE quarantine SET status = 'fixed', last_seen = %s "
                "WHERE snapshot_sha256 = %s AND stage = %s AND ordinal = %s AND status = 'open'",
                (self._clock(), snapshot_sha256, stage, ordinal),
            )
            return cur.rowcount

    async def resolve_snapshot(self, snapshot_sha256: str, stages: tuple[str, ...]) -> int:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "UPDATE quarantine SET status = 'fixed', last_seen = %s "
                "WHERE snapshot_sha256 = %s AND stage = ANY(%s) AND status = 'open'",
                (self._clock(), snapshot_sha256, list(stages)),
            )
            return cur.rowcount

    async def open_rows(self, snapshot_sha256: str, stages: tuple[str, ...]) -> dict[int, int]:
        """Open rows for a snapshot as {row id: attempts}, so a replay can tell which ones it re-added."""
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT id, attempts FROM quarantine WHERE snapshot_sha256 = %s AND stage = ANY(%s) "
                "AND status = 'open'",
                (snapshot_sha256, list(stages)),
            )
            return {row_id: attempts for row_id, attempts in await cur.fetchall()}

    async def fix_unchanged(self, rows: dict[int, int]) -> int:
        """Mark rows fixed unless they were re-added (attempts changed) while being replayed."""
        fixed = 0
        async with self._pool.connection() as conn:
            for row_id, attempts in rows.items():
                cur = await conn.execute(
                    "UPDATE quarantine SET status = 'fixed', last_seen = %s "
                    "WHERE id = %s AND attempts = %s AND status = 'open'",
                    (self._clock(), row_id, attempts),
                )
                fixed += cur.rowcount
        return fixed

    async def open_snapshots(self, source_id: str, stages: tuple[str, ...]) -> list[str]:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT DISTINCT snapshot_sha256 FROM quarantine WHERE source_id = %s AND status = 'open' "
                "AND stage = ANY(%s) AND snapshot_sha256 IS NOT NULL ORDER BY snapshot_sha256",
                (source_id, list(stages)),
            )
            return [row[0] for row in await cur.fetchall()]

    async def summary(self, source_id: str | None = None) -> list[tuple[str, str, str, int]]:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT source_id, stage, error_code, count(*) FROM quarantine WHERE status = 'open' "
                "AND (%s::text IS NULL OR source_id = %s) GROUP BY 1, 2, 3 ORDER BY 1, 2, 3",
                (source_id, source_id),
            )
            return [(s, st, e, int(n)) for s, st, e, n in await cur.fetchall()]

    async def count_open(self, source_id: str) -> int:
        async with self._pool.connection() as conn:
            row = await (
                await conn.execute(
                    "SELECT count(*) FROM quarantine WHERE source_id = %s AND status = 'open'",
                    (source_id,),
                )
            ).fetchone()
        return row[0]
