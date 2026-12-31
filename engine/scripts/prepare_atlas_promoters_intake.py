"""Consolidate the 58 per-district GujRERA promoter batch CSVs (docs/promoters/) into one
deduplicated intake drop for Atlas, who keeps only 23 batch files on disk and cannot rebuild
a full promoter list from what survives.

  prepare_atlas_promoters_intake.py <docs/promoters glob dir> <out_dir>

Atlas's requested columns: reg_no, promoter_id, promoter_name, promoter_type, name_withheld,
source_url, fetched_at. The source batches are one row per (promoter, project) match; this
script deduplicates to one row per (reg_no, promoter_id), keeping the most recently fetched
row for each.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

WANTED_COLUMNS = [
    "reg_no",
    "promoter_id",
    "promoter_name",
    "promoter_type",
    "name_withheld",
    "source_url",
    "fetched_at",
]
CSV_NAME = "promoters_all_districts_2026-12-03.csv"


def load_rows(batch_dir: Path) -> list[dict]:
    rows: list[dict] = []
    for path in sorted(batch_dir.glob("promoters_*.csv")):
        with path.open(newline="", encoding="utf-8") as fh:
            rows.extend(csv.DictReader(fh))
    return rows


def dedupe(rows: list[dict]) -> list[dict]:
    """One row per (reg_no, promoter_id), keeping the row with the latest fetched_at."""
    best: dict[tuple[str, str], dict] = {}
    for row in rows:
        key = (row["reg_no"], row["promoter_id"])
        current = best.get(key)
        if current is None or row["fetched_at"] > current["fetched_at"]:
            best[key] = row
    return sorted(best.values(), key=lambda r: (r["reg_no"], r["promoter_id"]))


def write_package(rows: list[dict], out_dir: Path) -> dict:
    csv_path = out_dir / CSV_NAME
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, quoting=csv.QUOTE_MINIMAL)
        writer.writerow(WANTED_COLUMNS)
        for row in rows:
            writer.writerow([row[c] for c in WANTED_COLUMNS])
    manifest = {
        "batch": "2026-12-03-promoters-full-intake",
        "rows": len(rows),
        "distinct_promoters": len({(r["reg_no"], r["promoter_id"]) for r in rows}),
        "columns": WANTED_COLUMNS,
        "csv": {
            "name": CSV_NAME,
            "bytes": csv_path.stat().st_size,
            "sha256": hashlib.sha256(csv_path.read_bytes()).hexdigest(),
        },
    }
    (out_dir / "MANIFEST.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def verify(rows: list[dict], csv_path: Path) -> list[str]:
    problems = []
    with csv_path.open(newline="", encoding="utf-8") as fh:
        back = list(csv.DictReader(fh))
    if len(back) != len(rows):
        problems.append(f"row count {len(back)} != expected {len(rows)}")
    keys = {(r["reg_no"], r["promoter_id"]) for r in back}
    if len(keys) != len(back):
        problems.append("duplicate (reg_no, promoter_id) in the output")
    for column in WANTED_COLUMNS:
        if column not in (back[0] if back else {}):
            problems.append(f"missing column: {column}")
    return problems


def main() -> None:
    import shutil
    import tempfile

    batch_dir = Path(sys.argv[1])
    out_dir = Path(sys.argv[2])
    rows = dedupe(load_rows(batch_dir))
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".staging-", dir=out_dir.parent))
    try:
        manifest = write_package(rows, staging)
        problems = verify(rows, staging / manifest["csv"]["name"])
        print(
            f"{manifest['rows']} rows, {manifest['distinct_promoters']} distinct promoters, csv {manifest['csv']['bytes'] / 1e3:.0f} KB"
        )
        print("VERIFICATION:", "clean" if not problems else problems)
        if problems:
            sys.exit(1)
        staging.rename(out_dir)
    finally:
        if staging.exists():
            shutil.rmtree(staging)


if __name__ == "__main__":
    main()
