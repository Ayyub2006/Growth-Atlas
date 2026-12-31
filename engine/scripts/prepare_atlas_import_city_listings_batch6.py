"""Package the sixth hand-supplied multi-city listing snapshot (the same 23 non-Gujarat cities as
batch 5, refreshed for 2026-12-04) as a complete, cleaned import.

  prepare_atlas_import_city_listings_batch6.py <city1.json> <city2.json> ... <out_dir>

Same rules as the earlier batches (prepare_atlas_import_city_listings.py): every listing and column
kept except `seller_name` (dropped) and phone numbers / e-mails in free text (removed,
`contact_redacted` marks the row). Four of the source files (mumbai, nagpur, pune, thane) were each
delivered twice under different filenames for the same date (one with a "_06-57" suffix) and are
byte-identical - rows are deduplicated by (source_platform, property_id), keeping the row with the
latest scraped_at, so the duplicate pair collapses with no information loss either way. Ships into
its own table so it never collides with earlier batches.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from prepare_atlas_import_city_listings import clean_row, has_contact, infer_types

BATCH = "2026-12-04-sixth-cities"
CSV_NAME = "listings_sixth_cities_2026-12-04.csv"
COLUMN_NAME = re.compile(r"[a-z_][a-z0-9_]{0,62}")


def dedupe(source_rows: list[dict]) -> tuple[list[dict], int]:
    """One row per (source_platform, property_id), keeping the latest scraped_at. Returns the
    deduplicated rows and the number of duplicate rows dropped."""
    best: dict[tuple[str, str], dict] = {}
    dropped = 0
    for row in source_rows:
        key = (row["source_platform"], row["property_id"])
        current = best.get(key)
        if current is None:
            best[key] = row
        elif row["scraped_at"] > current["scraped_at"]:
            best[key] = row
            dropped += 1
        else:
            dropped += 1
    return sorted(best.values(), key=lambda r: (r["source_platform"], r["property_id"])), dropped


def own_rows(source_rows: list[dict]) -> list[dict]:
    """clean_row() stamps the FIRST script's batch label; replace it with this script's own."""
    return [{**clean_row(r), "import_batch": BATCH} for r in source_rows]


def check_column_names(columns: list[str]) -> None:
    """Column names end up unquoted in DDL and \\copy; refuse anything that is not a plain lowercase identifier."""
    bad = [c for c in columns if not COLUMN_NAME.fullmatch(c)]
    if bad:
        raise SystemExit(
            f"refusing to write SQL: {len(bad)} column name(s) from the source JSON are not a plain lowercase identifier"
        )


def write_package(
    rows: list[dict], out_dir: Path, sources: list[Path], duplicates_dropped: int
) -> dict:
    import hashlib

    columns = list(rows[0].keys())
    check_column_names(columns)
    csv_path = out_dir / CSV_NAME
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, quoting=csv.QUOTE_MINIMAL)
        writer.writerow(columns)
        for row in rows:
            writer.writerow(
                [
                    ""
                    if row[c] is None
                    else ("true" if row[c] is True else "false" if row[c] is False else row[c])
                    for c in columns
                ]
            )
    types = infer_types(rows, columns)
    ddl = ",\n".join(f"    {c} {types[c]}" for c in columns)
    cities = sorted({r["city"] for r in rows if r.get("city")})
    (out_dir / "schema.sql").write_text(
        f"""-- Complete cleaned listing snapshot for {len(cities)} non-Gujarat cities (SquareYards), batch {BATCH}.
-- Deduplicated by (source_platform, property_id) across source files captured on different dates;
-- {duplicates_dropped} duplicate row(s) were dropped, keeping the latest scraped_at each time.
CREATE TABLE IF NOT EXISTS external_listing_snapshot_6 (
{ddl},
    PRIMARY KEY (source_platform, property_id)
);
CREATE INDEX IF NOT EXISTS external_listing_snapshot_6_city ON external_listing_snapshot_6 (city, transaction_type, property_type);
""",
        encoding="utf-8",
    )
    (out_dir / "import.sh").write_text(
        f"""#!/usr/bin/env bash
# Load the snapshot into Postgres. Usage: DATABASE_URL=postgres://... [ATLAS_SCHEMA=name] ./import.sh
set -euo pipefail
cd "$(dirname "$0")"
SCHEMA="${{ATLAS_SCHEMA:-atlas_handover}}"
[[ "$SCHEMA" =~ ^[a-z_][a-z0-9_]*$ ]] || {{ echo "invalid ATLAS_SCHEMA: $SCHEMA" >&2; exit 1; }}
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -q -c "CREATE SCHEMA IF NOT EXISTS $SCHEMA"
export PGOPTIONS="-c search_path=$SCHEMA"
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f schema.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 <<'SQL'
BEGIN;
DELETE FROM external_listing_snapshot_6 WHERE import_batch = '{BATCH}';
\\copy external_listing_snapshot_6 FROM '{CSV_NAME}' WITH (FORMAT csv, HEADER true)
COMMIT;
SQL
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f verify.sql
""",
        encoding="utf-8",
    )
    (out_dir / "import.sh").chmod(0o755)
    expected = {c: sum(1 for r in rows if r[c] not in (None, "")) for c in columns}
    (out_dir / "verify.sql").write_text(
        f"""-- Expect {len(rows)} rows for the batch, {len({r["property_id"] for r in rows})} distinct property ids; city counts below.
SELECT count(*) AS rows_loaded, count(DISTINCT (source_platform, property_id)) AS distinct_listings FROM external_listing_snapshot_6 WHERE import_batch = '{BATCH}';
SELECT city, transaction_type, count(*) FROM external_listing_snapshot_6 WHERE import_batch = '{BATCH}' GROUP BY 1, 2 ORDER BY 1, 2;
SELECT count(*) FILTER (WHERE contact_redacted) AS rows_with_contact_removed FROM external_listing_snapshot_6 WHERE import_batch = '{BATCH}';
""",
        encoding="utf-8",
    )
    manifest = {
        "batch": BATCH, "rows": len(rows), "cities": cities, "columns": columns, "column_types": types,
        "non_null_counts": expected, "dropped_columns": ["seller_name"], "duplicates_dropped": duplicates_dropped,
        "csv": {"name": csv_path.name, "bytes": csv_path.stat().st_size, "sha256": hashlib.sha256(csv_path.read_bytes()).hexdigest()},
        "source_files": [{"name": s.name, "sha256": hashlib.sha256(s.read_bytes()).hexdigest()} for s in sources],
        "rows_with_contact_removed": sum(1 for r in rows if r["contact_redacted"]),
    }  # fmt: skip
    (out_dir / "MANIFEST.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return manifest


def verify(source_rows: list[dict], csv_path: Path, manifest: dict) -> list[str]:
    problems = []
    with csv_path.open(newline="", encoding="utf-8") as fh:
        back = list(csv.DictReader(fh))
    if len(back) != len(source_rows):
        problems.append(f"row count {len(back)} != source {len(source_rows)}")
    keys = {(r["source_platform"], r["property_id"]) for r in back}
    if len(keys) != len(back):
        problems.append("duplicate (source_platform, property_id) in the output")
    if "seller_name" in back[0]:
        problems.append("seller_name is still present")
    kept = [c for c in source_rows[0] if c != "seller_name"]
    for column in kept:
        source_filled = sum(1 for r in source_rows if r.get(column) not in (None, ""))
        back_filled = sum(1 for r in back if r[column] != "")
        if source_filled != back_filled:
            problems.append(f"{column}: non-null {back_filled} != source {source_filled}")
    for column in (
        "price_inr",
        "area_sqft",
        "price_per_sqft",
        "listed_price_per_sqft",
        "bedrooms",
        "latitude",
        "longitude",
    ):
        source_sum = sum(float(r[column]) for r in source_rows if r.get(column) not in (None, ""))
        back_sum = sum(float(r[column]) for r in back if r[column] != "")
        if abs(source_sum - back_sum) > 1e-6 * max(1.0, abs(source_sum)):
            problems.append(f"{column}: sum {back_sum} != source {source_sum}")
    for column in ("description", "title", "project_name", "address", "locality"):
        left = sum(1 for r in back if has_contact(r[column]))
        if left:
            problems.append(f"{column}: {left} rows still contain a phone number or e-mail")
    for column in ("url", "image_url", "property_id", "price_display", "area_display"):
        changed = sum(
            1
            for src, out in zip(source_rows, back, strict=True)
            if (src.get(column) or "") != out[column]
        )
        if changed:
            problems.append(
                f"{column}: {changed} values differ from the source (should be untouched)"
            )
    if int(manifest["rows_with_contact_removed"]) != sum(
        1 for r in back if r["contact_redacted"] == "true"
    ):
        problems.append("contact_redacted count differs from the manifest")
    return problems


def main() -> None:
    import shutil
    import tempfile

    sources = [Path(p) for p in sys.argv[1:-1]]
    out_dir = Path(sys.argv[-1])
    raw_rows = [row for path in sources for row in json.loads(path.read_text())]
    deduped_raw, duplicates_dropped = dedupe(raw_rows)
    rows = own_rows(deduped_raw)
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".staging-", dir=out_dir.parent))
    try:
        manifest = write_package(rows, staging, sources, duplicates_dropped)
        problems = verify(deduped_raw, staging / manifest["csv"]["name"], manifest)
        print(
            f"{len(raw_rows)} source rows, {duplicates_dropped} duplicate(s) dropped, "
            f"{manifest['rows']} rows in package, {len(manifest['cities'])} cities, "
            f"{manifest['rows_with_contact_removed']} rows with a contact removed, "
            f"csv {manifest['csv']['bytes'] / 1e6:.0f} MB"
        )
        print(
            "VERIFICATION:",
            "identical to the deduplicated source apart from the documented removals"
            if not problems
            else problems,
        )
        if problems:
            sys.exit(1)
        staging.rename(out_dir)  # only a verified-clean package ever reaches out_dir
    finally:
        if staging.exists():
            shutil.rmtree(staging)


if __name__ == "__main__":
    main()
