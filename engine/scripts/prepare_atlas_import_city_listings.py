"""Package a hand-supplied multi-city listing JSON as a complete, cleaned import for the Atlas main database.

  prepare_atlas_import_city_listings.py <source.json> <out_dir>

Every listing and every column is kept, EXCEPT:
  * `seller_name` is dropped (broker / owner names are personal data and never leave this repo's drops);
  * phone numbers and e-mail addresses in free text are removed: in `description` the whole sentence that holds one is replaced by
    "[contact detail removed]" (that also removes a name written next to a number); in title / project_name / address / locality the
    number itself is replaced by "[removed]". `url`, `image_url` and `property_id` hold long digit runs that are identifiers: untouched.
  * `contact_redacted` (true/false) marks the rows where anything was removed, so nothing is silently different.
The package contains the CSV, schema.sql (types inferred from the data), import.sh (psql \\copy + checks), verify.sql, README.md and MANIFEST.json.
A verification pass re-reads the CSV and compares it with the source (row count, per-column non-null counts, numeric sums, unique keys, no phone or
e-mail pattern left in free text) and the script exits non-zero if anything differs.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from pathlib import Path

from atlas_engine.redact import contains_contact, mask_contacts

DROPPED = {"seller_name"}
FREE_TEXT = ("description", "title", "project_name", "address", "locality")
PHONE = re.compile(r"(?<![\d₹.])(?<!Rs )(?<!Rs\. )(?:\+?\s?91[\s-]?)?(?:\d[\s.-]?){9,}\d(?!\d)")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}")
SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
REMOVED_SENTENCE = "[contact detail removed]"
REMOVED_INLINE = "[removed]"
BATCH = "2026-11-27-other-cities"


def has_contact(text: str) -> bool:
    # the wide raw-text pattern OR the engine's hardened scan (written and decoded forms: zero-width characters, fullwidth digits, entities)
    return bool(PHONE.search(text) or EMAIL.search(text)) or contains_contact(text)


def clean_description(text: str) -> tuple[str, bool]:
    if not has_contact(text):
        return text, False
    parts = [REMOVED_SENTENCE if has_contact(s) else s for s in SENTENCE.split(text)]
    collapsed = [
        p
        for i, p in enumerate(parts)
        if not (p == REMOVED_SENTENCE and i and parts[i - 1] == REMOVED_SENTENCE)
    ]
    cleaned = " ".join(collapsed)
    if has_contact(
        cleaned
    ):  # a number split across sentences survives sentence-level removal: wipe the whole description
        return REMOVED_SENTENCE, True
    return cleaned, True


def clean_inline(text: str) -> tuple[str, bool]:
    if not has_contact(text):
        return text, False
    return EMAIL.sub(REMOVED_INLINE, PHONE.sub(REMOVED_INLINE, mask_contacts(text))), True


def clean_row(row: dict) -> dict:
    out, redacted = {}, False
    for key, value in row.items():
        if key in DROPPED:
            continue
        if key in FREE_TEXT and isinstance(value, str):
            value, changed = (clean_description if key == "description" else clean_inline)(value)
            redacted = redacted or changed
        out[key] = value
    return {**out, "contact_redacted": redacted, "import_batch": BATCH}


def infer_types(rows: list[dict], columns: list[str]) -> dict[str, str]:
    types = {}
    for column in columns:
        seen = {type(r[column]).__name__ for r in rows if r.get(column) not in (None, "")}
        if column == "scraped_at":
            types[column] = "timestamptz"
        elif column == "as_of_date":
            types[column] = "date"
        elif column in ("latitude", "longitude"):
            types[column] = "double precision"
        elif column == "contact_redacted":
            types[column] = "boolean"
        elif seen and seen <= {"int", "float"}:
            types[column] = "numeric"
        else:
            types[column] = "text"
    return types


def write_package(rows: list[dict], out_dir: Path, source: Path) -> dict:
    columns = list(rows[0].keys())
    csv_path = out_dir / "listings_other_cities_2026-11-27.csv"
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
    (out_dir / "schema.sql").write_text(
        f"""-- Complete cleaned listing snapshot for Chandigarh, Jaipur, Kanpur, Lucknow, Thiruvananthapuram (Square Yards + MagicBricks), batch {BATCH}.
-- Types inferred from the data. One row per (source_platform, property_id). Adapt the table name to the Atlas main DB conventions.
CREATE TABLE IF NOT EXISTS external_listing_snapshot (
{ddl},
    PRIMARY KEY (source_platform, property_id)
);
CREATE INDEX IF NOT EXISTS external_listing_snapshot_city ON external_listing_snapshot (city, transaction_type, property_type);
""",
        encoding="utf-8",
    )
    (out_dir / "import.sh").write_text(
        f"""#!/usr/bin/env bash
# Load the snapshot into Postgres. Usage: DATABASE_URL=postgres://... [ATLAS_SCHEMA=name] ./import.sh
# Idempotent: a re-run replaces this batch only. The table lives in its own schema (default atlas_handover), never in the default one.
set -euo pipefail
cd "$(dirname "$0")"
SCHEMA="${{ATLAS_SCHEMA:-atlas_handover}}"
[[ "$SCHEMA" =~ ^[a-z_][a-z0-9_]*$ ]] || {{ echo "invalid ATLAS_SCHEMA: $SCHEMA" >&2; exit 1; }}
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -q -c "CREATE SCHEMA IF NOT EXISTS $SCHEMA"
export PGOPTIONS="-c search_path=$SCHEMA"
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f schema.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 <<'SQL'
BEGIN;
DELETE FROM external_listing_snapshot WHERE import_batch = '{BATCH}';
\\copy external_listing_snapshot FROM 'listings_other_cities_2026-11-27.csv' WITH (FORMAT csv, HEADER true)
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
SELECT count(*) AS rows_loaded, count(DISTINCT (source_platform, property_id)) AS distinct_listings FROM external_listing_snapshot WHERE import_batch = '{BATCH}';
SELECT city, transaction_type, count(*) FROM external_listing_snapshot WHERE import_batch = '{BATCH}' GROUP BY 1, 2 ORDER BY 1, 2;
SELECT count(*) FILTER (WHERE contact_redacted) AS rows_with_contact_removed FROM external_listing_snapshot WHERE import_batch = '{BATCH}';
""",
        encoding="utf-8",
    )
    manifest = {
        "batch": BATCH, "rows": len(rows), "columns": columns, "column_types": types, "non_null_counts": expected, "dropped_columns": sorted(DROPPED),
        "csv": {"name": csv_path.name, "bytes": csv_path.stat().st_size, "sha256": hashlib.sha256(csv_path.read_bytes()).hexdigest()},
        "source_file": source.name, "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "rows_with_contact_removed": sum(1 for r in rows if r["contact_redacted"]),
    }  # fmt: skip
    (out_dir / "MANIFEST.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return manifest


def verify(source_rows: list[dict], csv_path: Path, manifest: dict) -> list[str]:
    """Re-read the written CSV and compare it with the source. Returns the list of problems (empty = identical apart from the documented removals)."""
    problems = []
    with csv_path.open(newline="", encoding="utf-8") as fh:
        back = list(csv.DictReader(fh))
    if len(back) != len(source_rows):
        problems.append(f"row count {len(back)} != source {len(source_rows)}")
    keys = {(r["source_platform"], r["property_id"]) for r in back}
    if len(keys) != len(back):
        problems.append("duplicate (source_platform, property_id) in the output")
    kept = [c for c in source_rows[0] if c not in DROPPED]
    if "seller_name" in back[0]:
        problems.append("seller_name is still present")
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
    for column in FREE_TEXT + ("title",):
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
    source, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    data = json.loads(source.read_text())
    source_rows = [r for listings in data["data_by_city"].values() for r in listings]
    rows = [clean_row(r) for r in source_rows]
    out_dir.mkdir(parents=True, exist_ok=False)
    manifest = write_package(rows, out_dir, source)
    problems = verify(source_rows, out_dir / manifest["csv"]["name"], manifest)
    print(
        f"{manifest['rows']} rows, {len(manifest['columns'])} columns, {manifest['rows_with_contact_removed']} rows with a contact removed, csv {manifest['csv']['bytes'] / 1e6:.0f} MB"
    )
    print(
        "VERIFICATION:",
        "identical to the source apart from the documented removals" if not problems else problems,
    )
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
