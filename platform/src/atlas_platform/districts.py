"""State district master and the export-coverage config (Plan 2 Task 1).

A district with no rows in an export is UNKNOWN, never zero. Spellings are matched on name_norm
(lowercase alphanumerics); add aliases to the yaml, never in code.
"""

from pathlib import Path

import psycopg
import yaml

from atlas_platform.areas import get_or_create_area as _area
from atlas_platform.normalise import normalise_name


def seed_districts(conn: psycopg.Connection, yaml_path: Path) -> int:
    """Upsert the state's districts, their spelling aliases and the export-coverage config."""
    doc = yaml.safe_load(Path(yaml_path).read_text())
    country = _area(conn, "country", "India", None)
    state = _area(conn, "state", doc["state"], country)
    for entry in doc["districts"]:
        area_id = _area(conn, "district", entry["name"], state)
        for spelling in [entry["name"], *entry.get("aliases", [])]:
            conn.execute(
                "INSERT INTO district_alias(norm, area_id) VALUES (%s,%s) "
                "ON CONFLICT (norm) DO UPDATE SET area_id=EXCLUDED.area_id",
                (normalise_name(spelling), area_id),
            )
    cfg = doc["export_coverage"]
    conn.execute(
        "INSERT INTO export_coverage_cfg(source_id, site_reported) VALUES (%s,%s) "
        "ON CONFLICT (source_id) DO UPDATE SET site_reported=EXCLUDED.site_reported",
        (cfg["source"], cfg["site_reported"]),
    )
    return len(doc["districts"])
