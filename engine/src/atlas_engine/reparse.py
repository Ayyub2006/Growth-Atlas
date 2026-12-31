"""Re-run an adapter over stored snapshots (the backfill path after a parser change)."""

from __future__ import annotations

from datetime import datetime

from psycopg_pool import AsyncConnectionPool

from atlas_engine.adapters.base import Adapter, ParsedSnapshot
from atlas_engine.config import SourceConfig
from atlas_engine.records import RecordStore
from atlas_engine.snapshots import SnapshotStore


async def reparse(
    pool: AsyncConnectionPool,
    snapshots: SnapshotStore,
    records: RecordStore,
    adapter: Adapter,
    src: SourceConfig,
    since: datetime | None = None,
) -> int:
    """Returns the number of NEW records saved. Evidence-only (probe) snapshots are never parsed."""
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT sha256, url, status, fetched_at, content_type, decode->>'sniffed_kind' FROM snapshot "
            "WHERE source_id = %s AND NOT evidence_only AND status = 200 "
            "AND (%s::timestamptz IS NULL OR fetched_at >= %s) ORDER BY fetched_at, id",
            (src.id, since, since),
        )
        rows = await cur.fetchall()
    saved = 0
    for sha, url, status, fetched_at, content_type, kind in rows:
        body = await snapshots.read(sha)
        parsed = ParsedSnapshot(
            src.id, url, status, body, content_type or "", sha, fetched_at, kind or ""
        )
        saved += await records.save(list(adapter.parse(parsed, src)))
    return saved
