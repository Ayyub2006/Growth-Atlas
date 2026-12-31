"""Raw landing of a delivered data drop: every row, every column, verbatim, idempotent by file sha256 (migration 0044).

A drop is a directory with MANIFEST.json and the CSV files it lists. Nothing is interpreted here: staging and the fact layer read from raw.
Refused before anything lands: a file whose sha256, size or row count differs from the manifest; a file that declares personal data or has a
contact-looking column (personal data belongs only in the pii vault).
"""

import csv
import hashlib
import json
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from atlas_platform import guard, unit_supply

CHUNK = 2000
csv.field_size_limit(2**31 - 1)


class IngestRefused(Exception):
    """The drop or one of its files cannot be landed; nothing from that file was written."""


def _check_file(path: Path, entry: dict) -> list[dict]:
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != entry["sha256"]:
        raise IngestRefused(f"{entry['name']}: sha256 differs from the manifest")
    if len(data) != entry["bytes"]:
        raise IngestRefused(f"{entry['name']}: size differs from the manifest")
    declared = entry.get("personal_data_columns") or []
    if declared:
        raise IngestRefused(
            f"{entry['name']}: the manifest declares personal data columns {declared}"
        )
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        columns = list(reader.fieldnames or [])
        contacts = [c for c in columns if guard.is_contact_column(c)]
        if contacts:
            raise IngestRefused(
                f"{entry['name']}: contact-looking columns {contacts} (contacts go to the pii vault only)"
            )
        rows = [dict(r) for r in reader]
    if len(rows) != entry["rows"]:
        raise IngestRefused(f"{entry['name']}: {len(rows)} rows, the manifest says {entry['rows']}")
    return rows


def load_drop(conn: psycopg.Connection, drop_dir: Path, operator: str) -> dict:
    """Land every file of the drop that is not already landed. All-or-nothing per file; a refused file raises."""
    drop_dir = Path(drop_dir)
    manifest = json.loads((drop_dir / "MANIFEST.json").read_text())
    loaded = skipped = total_rows = 0
    for entry in manifest["files"]:
        if conn.execute(
            "SELECT 1 FROM raw.file_batch WHERE file_sha256=%s", (entry["sha256"],)
        ).fetchone():
            skipped += 1
            continue
        rows = _check_file(drop_dir / entry["name"], entry)
        with conn.transaction():
            batch_id = conn.execute(
                "INSERT INTO raw.file_batch(drop_day, file_name, file_sha256, bytes, rows_declared, rows_loaded, row_grain, key_column, "
                "source_site, parser_version, collection_started, collection_finished, manifest, loaded_by) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                (
                    manifest.get("day"),
                    entry["name"],
                    entry["sha256"],
                    entry["bytes"],
                    entry["rows"],
                    len(rows),
                    entry.get("row_grain"),
                    entry.get("key_column"),
                    entry.get("source_site"),
                    entry.get("scraper_version"),
                    entry.get("collection_started_utc"),
                    entry.get("collection_finished_utc"),
                    Jsonb(entry),
                    operator,
                ),
            ).fetchone()[0]
            with conn.cursor() as cur:
                for i in range(0, len(rows), CHUNK):
                    cur.executemany(
                        "INSERT INTO raw.row(batch_id, row_number, data) VALUES (%s,%s,%s)",
                        [
                            (batch_id, i + j + 1, Jsonb(r))
                            for j, r in enumerate(rows[i : i + CHUNK])
                        ],
                    )
        loaded += 1
        total_rows += len(rows)
    if loaded:
        unit_supply.refresh(conn)  # a new units/projects batch must reach the published unit views
    return {"loaded_files": loaded, "skipped_files": skipped, "rows": total_rows}
