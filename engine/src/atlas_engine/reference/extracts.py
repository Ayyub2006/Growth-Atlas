"""Write an extracted reference table as a CSV plus a .meta.json (source document, method, validation), under engine/extracts/<source>/."""

from __future__ import annotations

import csv
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path


def write_extract(
    directory: Path,
    source: str,
    name: str,
    columns: list[str],
    rows: list[dict],
    *,
    document_sha256: str,
    document_url: str,
    method: str,
    validation: list[str],
    note: str = "",
) -> Path:
    out = directory / source
    out.mkdir(parents=True, exist_ok=True)
    day = datetime.now(UTC).strftime("%Y-%m-%d")
    path = out / f"{name}_{day}.csv"
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    meta = {
        "file": path.name, "source": source, "rows": len(rows), "columns": columns, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "document_sha256": document_sha256, "document_url": document_url, "method": method, "validation_problems": validation,
        "extracted_utc": datetime.now(UTC).isoformat(), "note": note,
    }  # fmt: skip
    path.with_suffix(".meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return path
