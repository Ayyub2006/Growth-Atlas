#!/usr/bin/env python3
"""Build web/data/developer-facts.json: per-project units, inventory, dates, price and extensions, keyed by the register's reg_no.

Usage: build_developer_facts.py [out.json]
Reads the register (published.project_public) and the NEWEST staged GujRERA delta read-only over ssh from production. Nothing is written to any
database. Rules and data findings: atlas_platform/developer_facts.py. ponytail: a static JSON per release (about 17k projects). Fine while the
staged delta changes less often than releases; when it changes daily, serve it from an API (Task 6 of the 2026-12-12 plan adds the research API).
"""

import csv
import io
import json
import subprocess
import sys
from pathlib import Path

from atlas_platform.developer_facts import build_facts

SCHEMA_SQL = (
    "select table_schema from information_schema.tables where table_name='gujrera_block_inventory_gujarat' "
    "order by substring(table_schema from '[0-9]{8}$') desc, table_schema desc limit 1"
)


def psql(sql: str) -> str:
    return subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "ucrscraper", "docker exec -i realty-atlas-db-1 psql -U atlas -d atlas -At"],
        input=sql, check=True, capture_output=True, text=True,
    ).stdout


def rows(sql: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(psql(f"COPY ({sql}) TO STDOUT WITH CSV HEADER"))))


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parents[2] / "web" / "data" / "developer-facts.json"
    schema = psql(SCHEMA_SQL).strip()
    if not schema.replace("_", "").isalnum():
        print(f"unexpected schema name {schema!r}", file=sys.stderr)
        return 2
    register = rows(
        "select reg_no, name, start_date::text start_date, completion_date::text completion_date, declared_unit_price_min::text price_min, "
        "declared_unit_price_max::text price_max, price_quality from published.project_public"
    )
    projects = rows(
        f"select prj_reg_id, rera_no, name, start_date, completion_date, status, extensions, land_area, area_unit_src, estimated_cost, total_cost from {schema}.gujrera_projects_gujarat"
    )
    units = rows(f"select prj_reg_id, unit_class, bhk, units_total, units_booked, carpet_area, label from {schema}.gujrera_units_gujarat")
    blocks = rows(f"select prj_reg_id, block_key, units_booked, units_unbooked, observed_at from {schema}.gujrera_block_inventory_gujarat")
    facts = build_facts(register, projects, units, blocks)
    if len(facts) < 15000:
        print(f"refusing to write: only {len(facts)} projects linked (expected about 17,000)", file=sys.stderr)
        return 3
    as_of = psql("select to_char(as_of,'YYYY-MM-DD') from published.export_coverage where source='gujrera'").strip()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"as_of": as_of, "schema": schema, "projects": facts}, separators=(",", ":")), encoding="utf-8")
    by = {k: sum(1 for f in facts.values() if f["link"] == k) for k in ("rera", "name_dates")}
    with_inv = sum(1 for f in facts.values() if f["basis"] == "block")
    print(f"{len(facts)} projects ({by}), block inventory on {with_inv}, schema {schema} -> {out} ({out.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
