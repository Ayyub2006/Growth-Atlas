"""Backfill the typed `project` table from stored GujRERA snapshots (latest snapshot per project)."""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

from atlas_engine.formats.jsonlike import parse_json
from atlas_engine.formats.project_gujrera import ProjectContext, project_from_detail
from atlas_engine.formats.project_store import upsert_project
from atlas_engine.snapshots import SnapshotStore

SEARCH_COLUMNS = ("reg_no", "district", "taluka", "dist_code", "pin_code")
_LATEST = """
    SELECT DISTINCT ON (url) sha256, fetched_at FROM snapshot
    WHERE source_id = 'gujrera' AND status = 200 AND NOT evidence_only
    ORDER BY url, fetched_at DESC
"""


def load_search_csv(path: Path) -> dict[str, dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return {
            r["entity_id"]: {c: r.get(c, "") for c in SEARCH_COLUMNS} for r in csv.DictReader(fh)
        }


def summarise(rows: list[dict]) -> dict:
    flags = Counter(f for row in rows for f in row["flags"])
    return {
        "projects": len(rows),
        "needs_review": sum(1 for row in rows if row["needs_review"]),
        "flags": dict(flags.most_common()),
    }


async def project_gujrera(
    pool, snapshot_dir: Path, ctx: ProjectContext, search: dict[str, dict]
) -> dict:
    store = SnapshotStore(pool, snapshot_dir)
    async with pool.connection() as conn:
        cur = await conn.execute(_LATEST)
        latest = await cur.fetchall()
    rows: list[dict] = []
    written = skipped = failed = 0
    for sha, fetched_at in latest:
        parsed = parse_json((await store.read(sha)).decode("utf-8", errors="replace"))
        data = parsed.value.get("data") if isinstance(parsed.value, dict) else None
        if not isinstance(data, dict):
            skipped += 1
            continue
        detail = data.get("projectDetail") or {}
        try:
            row = project_from_detail(
                data,
                snapshot_sha256=sha,
                observed_at=fetched_at,
                ctx=ctx,
                search=search.get(str(detail.get("prjRegId"))),
                repaired=parsed.method == "repair",
            )
        except Exception:  # noqa: BLE001 - one bad snapshot must not abort the backfill
            failed += 1
            continue
        if row is None:
            skipped += 1
            continue
        rows.append(row)
        async with pool.connection() as conn:
            written += await upsert_project(conn, row)
    return {**summarise(rows), "written": written, "skipped": skipped, "failed": failed}
