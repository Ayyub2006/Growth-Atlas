"""Verifiable export bundles for the VPS. Approved sources only, never probe evidence."""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

import zstandard
from psycopg_pool import AsyncConnectionPool

from atlas_engine.redact import redact_contacts

MANIFEST = "manifest.json"
FORMAT_VERSION = 2
OBSERVATION_COLUMNS = (
    "record_id",
    "run_id",
    "source_id",
    "url",
    "observed_at",
    "snapshot_sha256",
    "title",
    "price_inr",
    "price_low",
    "price_high",
    "price_basis",
    "price_per_sqft",
    "area_sqft",
    "area_kind",
    "areas",
    "bhk",
    "bhk_kind",
    "listed_date",
    "listed_granularity",
    "locality_key",
    "locality_score",
    "raw",
    "meta",
    "extra",
    "issues",
    "needs_review",
    "usable",
    "parser_version",
    "projected_at",
)
OPTIONAL_FILES = {
    "records": "records.jsonl.zst",
    "snapshots": "snapshots.jsonl.zst",
    "observations": "listing_observations.jsonl.zst",
    "quarantine": "quarantine_summary.jsonl.zst",
}


@dataclass(frozen=True)
class BundleManifest:
    name: str
    counts: dict[str, int]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    lines = "".join(json.dumps(row, ensure_ascii=False, default=str) + "\n" for row in rows)
    path.write_bytes(zstandard.ZstdCompressor(level=6).compress(lines.encode("utf-8")))


async def _fetch(pool, sql: str, params: tuple, columns: tuple[str, ...]) -> list[dict]:
    async with pool.connection() as conn:
        rows = await (await conn.execute(sql, params)).fetchall()
    return [dict(zip(columns, row, strict=True)) for row in rows]


async def export_bundle(
    pool: AsyncConnectionPool,
    snapshot_root: Path,
    out_dir: Path,
    *,
    approved_sources: set[str],
    since: datetime | None,
    now: datetime,
) -> BundleManifest:
    sources = sorted(approved_sources)
    name = f"bundle-{now:%Y%m%dT%H%M%SZ}"
    bundle = Path(out_dir) / name
    (bundle / "snapshots").mkdir(parents=True)
    records = await _fetch(
        pool,
        "SELECT source_id, url, kind, fields, observed_at, snapshot_sha256, adapter_version, ordinal "
        "FROM record WHERE source_id = ANY(%s) AND (%s::timestamptz IS NULL OR observed_at >= %s) "
        "ORDER BY id",
        (sources, since, since),
        (
            "source_id",
            "url",
            "kind",
            "fields",
            "observed_at",
            "snapshot_sha256",
            "adapter_version",
            "ordinal",
        ),
    )
    snaps = await _fetch(
        pool,
        "SELECT id, source_id, url, status, sha256, byte_length, content_type, redaction_count, "
        "fetched_at FROM snapshot WHERE source_id = ANY(%s) AND NOT evidence_only "
        "AND (%s::timestamptz IS NULL OR fetched_at >= %s) ORDER BY id",
        (sources, since, since),
        (
            "id",
            "source_id",
            "url",
            "status",
            "sha256",
            "byte_length",
            "content_type",
            "redaction_count",
            "fetched_at",
        ),
    )
    observations = await _fetch(
        pool,
        f"SELECT {', '.join(OBSERVATION_COLUMNS)} FROM listing_observation WHERE source_id = ANY(%s) "
        "AND (%s::timestamptz IS NULL OR observed_at >= %s) ORDER BY id",
        (sources, since, since),
        OBSERVATION_COLUMNS,
    )
    quarantine = await _fetch(
        pool,
        "SELECT source_id, stage, error_code, count(*) FROM quarantine WHERE status = 'open' "
        "AND source_id = ANY(%s) GROUP BY 1, 2, 3 ORDER BY 1, 2, 3",
        (sources,),
        ("source_id", "stage", "error_code", "count"),
    )
    _write_jsonl(bundle / OPTIONAL_FILES["records"], records)
    _write_jsonl(bundle / OPTIONAL_FILES["snapshots"], snaps)
    _write_jsonl(bundle / OPTIONAL_FILES["observations"], observations)
    _write_jsonl(bundle / OPTIONAL_FILES["quarantine"], quarantine)
    files = {s["sha256"] for s in snaps}
    for sha in sorted(files):
        source = Path(snapshot_root) / sha[:2] / sha[2:4] / f"{sha}.zst"
        target = bundle / "snapshots" / sha[:2] / sha[2:4] / source.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    counts = {
        "records": len(records),
        "snapshots": len(snaps),
        "snapshot_files": len(files),
        "listing_observations": len(observations),
        "quarantine_open": sum(int(row["count"]) for row in quarantine),
    }
    schema = await _fetch(pool, "SELECT max(version) FROM schema_migration", (), ("version",))
    hashes = {str(p.relative_to(bundle)): _sha256(p) for p in sorted(bundle.rglob("*.zst"))}
    manifest = {
        "format_version": FORMAT_VERSION,
        "engine_version": version("atlas-engine"),
        "schema_version": schema[0]["version"],
        "created_at": now.isoformat(),
        "since": since.isoformat() if since else None,
        "sources": sources,
        "counts": counts,
        "files": hashes,
    }
    (bundle / MANIFEST).write_text(json.dumps(manifest, indent=2))
    return BundleManifest(name, counts)


def _contact_problem(label: str, packed: bytes) -> str | None:
    try:
        text = zstandard.ZstdDecompressor().decompress(packed).decode("utf-8", errors="replace")
    except zstandard.ZstdError:
        return f"{label}: not valid zstd"
    return f"{label}: contact pattern found" if redact_contacts(text)[1] else None


def verify_bundle(bundle: Path) -> list[str]:
    bundle = Path(bundle)
    manifest = json.loads((bundle / MANIFEST).read_text())
    problems: list[str] = []
    for rel, expected in manifest["files"].items():
        path = bundle / rel
        if not path.exists():
            problems.append(f"{rel}: missing")
        elif _sha256(path) != expected:
            problems.append(f"{rel}: hash mismatch")
        elif problem := _contact_problem(rel, path.read_bytes()):
            problems.append(problem)
    return problems


@dataclass(frozen=True)
class LoadedBundle:
    manifest: dict
    records: list[dict]
    snapshots: list[dict]
    observations: list[dict]
    quarantine: list[dict]


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    text = zstandard.ZstdDecompressor().decompress(path.read_bytes()).decode("utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def load_bundle(bundle: Path) -> LoadedBundle:
    """Read a bundle of ANY format version. Unknown manifest keys and row columns are preserved,
    optional files that an older engine did not write come back empty, so an import never breaks
    on a newer or older writer.
    """
    bundle = Path(bundle)
    manifest = json.loads((bundle / MANIFEST).read_text())
    rows = {name: _read_jsonl(bundle / filename) for name, filename in OPTIONAL_FILES.items()}
    return LoadedBundle(
        manifest, rows["records"], rows["snapshots"], rows["observations"], rows["quarantine"]
    )
