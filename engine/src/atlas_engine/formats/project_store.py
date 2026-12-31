"""Database side of the typed `project` table: idempotent, newest-snapshot-wins upsert."""

from __future__ import annotations

import json
from datetime import UTC, datetime

COLUMNS = (
    "prj_reg_id", "source_id", "rera_no", "rera_state", "rera_kind", "rera_serial", "registered_on",
    "extended_to", "amendments", "extensions", "state_code", "district_id", "taluka_id", "pin", "name",
    "name_norm", "name_key", "phase", "address", "project_class", "status", "status_raw",
    "estimated_cost", "total_cost", "land_area", "area_unit_src", "start_date", "completion_date",
    "months_delayed", "reason_delayed", "units", "flags", "confidence", "needs_review", "usable",
    "parser_version", "observed_at", "snapshot_sha256", "projected_at",
)  # fmt: skip
_UPDATES = ", ".join(f"{c} = EXCLUDED.{c}" for c in COLUMNS if c != "prj_reg_id")
UPSERT = (
    f"INSERT INTO project ({', '.join(COLUMNS)}) VALUES ({', '.join(['%s'] * len(COLUMNS))}) "
    f"ON CONFLICT (prj_reg_id) DO UPDATE SET {_UPDATES} "
    "WHERE (EXCLUDED.parser_version, EXCLUDED.observed_at) >= (project.parser_version, project.observed_at)"
)


async def upsert_project(conn, row: dict) -> bool:
    """True when the row was written; False when an equal or newer observation already stands."""
    values = {
        "amendments": [],
        "extensions": [],
        "flags": [],
        **row,
        "projected_at": datetime.now(UTC),
    }
    values["units"] = json.dumps(values.get("units") or [], default=str, ensure_ascii=False)
    cur = await conn.execute(UPSERT, tuple(values.get(c) for c in COLUMNS))
    return cur.rowcount == 1
