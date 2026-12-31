"""Replay quarantined snapshots with the CURRENT parser.

* Every URL that served the snapshot's bytes is re-run (identical bytes under two URLs both count).
* Rows are marked fixed only AFTER the redo, and only if the redo did not re-add them, so a crash
  in between never silently clears the queue.
* Drift-withheld rows are replayed only on request (`include_drift`): re-projecting them with the
  same broken selectors would just put the bad data back.

Replay recovers from parser and normaliser changes. It cannot recover from decode changes: the
snapshot already holds decoded text, so a decode fix needs a re-fetch.
"""

from __future__ import annotations

from dataclasses import dataclass

from psycopg_pool import AsyncConnectionPool

from atlas_engine.adapters.base import Adapter, ParsedSnapshot
from atlas_engine.config import SourceConfig
from atlas_engine.formats.projector import Projector
from atlas_engine.quarantine import Quarantine
from atlas_engine.records import RecordStore
from atlas_engine.snapshots import SnapshotStore

REPLAY_STAGES = ("parse", "store", "project")


@dataclass(frozen=True)
class ReplaySummary:
    snapshots: int
    skipped: int
    still_open: int


async def _snapshot_metas(pool: AsyncConnectionPool, source_id: str, sha: str):
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT DISTINCT ON (url) url, status, content_type, decode->>'sniffed_kind', fetched_at "
            "FROM snapshot WHERE source_id = %s AND sha256 = %s AND NOT evidence_only "
            "ORDER BY url, id DESC",
            (source_id, sha),
        )
        return await cur.fetchall()


async def _fail(quarantine: Quarantine, src, url, sha, stage, exc) -> None:
    await quarantine.add(
        source_id=src.id,
        url=url,
        snapshot_sha256=sha,
        stage=stage,
        error_code=type(exc).__name__,
        detail=str(exc),
    )


async def _redo(records, quarantine, projector, adapter, src, sha, body, meta) -> None:
    url, status, content_type, kind, fetched_at = meta
    parsed = ParsedSnapshot(
        src.id, url, status, body, content_type or "", sha, fetched_at, kind or ""
    )
    try:
        found = list(adapter.parse(parsed, src))
    except Exception as exc:  # noqa: BLE001 - adapters are untrusted
        await _fail(quarantine, src, url, sha, "parse", exc)
        return
    try:
        await records.save(found)
    except Exception as exc:  # noqa: BLE001 - keep the snapshot quarantined for another attempt
        await _fail(quarantine, src, url, sha, "store", exc)
        return
    if projector is not None and src.field_map:
        try:
            await projector.project_snapshot(src, sha, adapter.version, run_id=None, url=url)
        except Exception as exc:  # noqa: BLE001 - projection failures are quarantined, not raised
            await _fail(quarantine, src, url, sha, "project", exc)


async def replay_quarantine(
    pool: AsyncConnectionPool,
    snapshots: SnapshotStore,
    records: RecordStore,
    quarantine: Quarantine,
    projector: Projector | None,
    adapter: Adapter,
    src: SourceConfig,
    *,
    include_drift: bool = False,
) -> ReplaySummary:
    stages = (*REPLAY_STAGES, "drift") if include_drift else REPLAY_STAGES
    processed = skipped = 0
    for sha in await quarantine.open_snapshots(src.id, stages):
        metas = await _snapshot_metas(pool, src.id, sha)
        try:
            body = await snapshots.read(sha) if metas else b""
        except Exception:  # noqa: BLE001 - an unreadable snapshot is skipped, its rows stay open
            metas = []
        if not metas:
            skipped += 1
            continue
        before = await quarantine.open_rows(sha, stages)
        for meta in metas:
            await _redo(records, quarantine, projector, adapter, src, sha, body, meta)
        await quarantine.fix_unchanged(before)
        processed += 1
    return ReplaySummary(processed, skipped, await quarantine.count_open(src.id))
