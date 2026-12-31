"""The delivery ledger: which rows of each dataset the Atlas platform already has."""

from __future__ import annotations

import csv
import hashlib
from pathlib import Path

import psycopg

# dataset -> (file name prefix, watermark column in that file, how to order it)
DATASETS = {
    "gujrera_projects": ("gujrera_projects_", "projected_at"),
    "jantri_rates": ("jantri_rates_", "observed_at"),
    "jantri_catalogue": ("jantri_catalogue_", "fetched_at"),
}


class ProjectionStale(RuntimeError):
    """Fetched GujRERA projects are missing from the typed `project` table: an export now would silently leave them out."""


def assert_projection_current(done: int, projected: int, allowed: int = 25) -> None:
    """Raise when more than `allowed` fetched GujRERA pages are not in the typed project table (a few unusable pages are normal)."""
    if done - projected > allowed:
        raise ProjectionStale(
            f"{done - projected} of {done} fetched GujRERA projects are not in the project table: run `python -m atlas_engine.cli project-gujrera` first"
        )


def dataset_for(file_name: str) -> tuple[str, str] | None:
    """(dataset, watermark column) for a drop file name, or None for files that are not row datasets (the manifest)."""
    if file_name.startswith("listings_") and "_observations_" in file_name:
        source = file_name[len("listings_") : file_name.index("_gujarat_")]
        for suffix in ("_sale_projects", "_commercial_sale", "_sale", "_rent"):
            if source.endswith(suffix) and source not in (
                "magicbricks_rent",
                "magicbricks_commercial",
                "squareyards_rent",
            ):
                source = source[: -len(suffix)]
                break
        return f"listings:{source}", "id"
    if file_name.startswith("context_"):
        return f"context:{file_name[len('context_') : file_name.index('_gujarat_')]}", "observed_at"
    for dataset, (prefix, column) in DATASETS.items():
        if file_name.startswith(prefix):
            return dataset, column
    return None


def last_watermark(conn: psycopg.Connection, dataset: str) -> str | None:
    row = conn.execute(
        "SELECT watermark FROM delivery WHERE dataset = %s ORDER BY delivered_at DESC, id DESC LIMIT 1",
        (dataset,),
    ).fetchone()
    return row[0] if row else None


def record_delivery(
    conn: psycopg.Connection,
    drop_name: str,
    dataset: str,
    watermark: str,
    rows: int,
    sha256: str,
    file_name: str,
) -> None:
    conn.execute(
        "INSERT INTO delivery (drop_name, dataset, watermark, rows, sha256, file_name) VALUES (%s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (drop_name, dataset, file_name) DO NOTHING",
        (drop_name, dataset, watermark, rows, sha256, file_name),
    )


def mark_drop(
    conn: psycopg.Connection, drop_dir: Path, drop_name: str
) -> list[tuple[str, str, int]]:
    """Record every row-dataset file of an already delivered drop; the watermark is the largest value in its watermark column."""
    marked = []
    for path in sorted(drop_dir.glob("*.csv")):
        found = dataset_for(path.name)
        if found is None:
            continue
        dataset, column = found
        with path.open(newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        if not rows or column not in rows[0]:
            continue
        values = [r[column] for r in rows if r[column]]
        watermark = str(max(int(v) for v in values)) if column == "id" else max(values)
        record_delivery(
            conn,
            drop_name,
            dataset,
            watermark,
            len(rows),
            hashlib.sha256(path.read_bytes()).hexdigest(),
            path.name,
        )
        marked.append((dataset, watermark, len(rows)))
    conn.commit()
    return marked
