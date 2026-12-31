"""Daily non-personal GujRERA export. Allow-list only: professional lists and addresses never pass."""

from __future__ import annotations

import csv
from collections.abc import Iterable, Iterator
from datetime import date
from pathlib import Path

from atlas_engine.redact import redact_contacts

PROJECT_KEYS = (
    "prjRegId",
    "projectStatus",
    "startDate",
    "completionDate",
    "noOfMonthDelayed",
    "reasonForDelayed",
    "estimatedCost",
    "totalProjectCost",
    "garageSoldout",
    "projectType",
    "distName",
    "subDistName",
    "pinCode",
    "latitude",
    "longitude",
)
INVENTORY_KEYS = (
    "typeOfInventory",
    "noOfInventory",
    "noOfInventoryBooked",
    "noOfInventoryCompleted",
    "carpetArea",
)
COLUMNS = ("row_type", *PROJECT_KEYS, *INVENTORY_KEYS)


FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def _cell(value) -> str:
    """Blank stays blank; free text that could start a spreadsheet formula gets a leading quote."""
    if value is None:
        return ""
    text = redact_contacts(value)[0] if isinstance(value, str) else str(value)
    if text.startswith(FORMULA_STARTS) and isinstance(value, str):
        return "'" + text
    return text


def project_rows(data: dict) -> Iterator[tuple[str, ...]]:
    detail = data.get("projectDetail")
    if not detail:
        return
    project = [_cell(detail.get(k)) for k in PROJECT_KEYS]
    yield ("project", *project, *([""] * len(INVENTORY_KEYS)))
    blank_project = [""] * len(PROJECT_KEYS)
    blank_project[0] = project[0]
    for dev in data.get("dev") or []:
        for item in dev.get("internalDev") or []:
            yield (
                "inventory",
                *blank_project,
                *[_cell(item.get(k)) for k in INVENTORY_KEYS],
            )


def write_daily_csv(docs: Iterable[dict], path: Path) -> int:
    rows = 0
    with open(path, "w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(COLUMNS)
        for data in docs:
            for row in project_rows(data):
                writer.writerow(row)
                rows += 1
    return rows


_DAY_SNAPSHOTS = """
    SELECT DISTINCT ON (url) sha256 FROM snapshot
    WHERE source_id = 'gujrera' AND status = 200 AND NOT evidence_only
      AND (fetched_at AT TIME ZONE 'UTC')::date = %s
    ORDER BY url, fetched_at DESC
"""


def docs_from_payloads(texts) -> tuple[list[dict], int]:
    """Project payloads from raw snapshot texts. Invalid or repaired JSON is skipped and counted, never fatal."""
    from atlas_engine.formats.jsonlike import parse_json

    docs, skipped = [], 0
    for text in texts:
        parsed = parse_json(text)
        data = parsed.value.get("data") if isinstance(parsed.value, dict) else None
        if parsed.method == "repair" or not isinstance(data, dict):
            skipped += 1
            continue
        docs.append(data)
    return docs, skipped


async def load_day(pool, snapshot_dir: Path, day: date) -> tuple[list[dict], int]:
    """Payloads of the latest 200 snapshot per URL fetched on this UTC day, and how many were skipped."""
    from atlas_engine.snapshots import SnapshotStore

    store = SnapshotStore(pool, snapshot_dir)
    async with pool.connection() as conn:
        cur = await conn.execute(_DAY_SNAPSHOTS, (day,))
        shas = [row[0] for row in await cur.fetchall()]
    texts = [(await store.read(sha)).decode("utf-8", errors="replace") for sha in shas]
    return docs_from_payloads(texts)
