"""Process one third-party file end to end, or every new file in an inbox. Same code path for the CLI and the supervisor."""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
from datetime import UTC, date, datetime
from pathlib import Path

from atlas_engine.formats.values.locality import load_gazetteer
from atlas_engine.intake import OUTPUT_COLUMNS
from atlas_engine.intake_run import load_producer, run_intake
from atlas_engine.intake_store import latest_profile, save_file

EXTENSIONS = {".csv", ".json", ".xlsx", ".zip", ".gz"}


def _write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


async def process_file(
    path: Path, out_dir: Path, *, as_of: str, producer: str | None, root: Path, pool=None
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    gazetteer = load_gazetteer(root / "config" / "gazetteer" / "ahmedabad.yaml")
    config = load_producer(root / "config" / "intake" / f"{producer}.yaml") if producer else None
    previous = await latest_profile(pool, config.name) if (pool is not None and config) else None
    body = path.read_bytes()
    result = await run_intake(
        body, path.name, as_of=as_of, profile=config.roles if config else None, gazetteer=gazetteer,
        gates=config.gates if config else None, previous=previous,
    )  # fmt: skip
    stem = path.stem
    files = []
    _write_csv(out_dir / f"{stem}_cleaned.csv", result.listings, list(OUTPUT_COLUMNS))
    files.append(f"{stem}_cleaned.csv")
    if result.published_rates:
        _write_csv(
            out_dir / f"{stem}_published_rates.csv",
            result.published_rates,
            list(result.published_rates[0]),
        )
        files.append(f"{stem}_published_rates.csv")
    (out_dir / f"{stem}_report.json").write_text(json.dumps(result.report, indent=1))
    (out_dir / f"{stem}_producer_report.md").write_text(result.report.get("producer_report", ""))
    if pool is not None and config:
        await save_file(
            pool, hashlib.sha256(body).hexdigest(), config.name, date.fromisoformat(as_of),
            result.report.get("profile", {}), held=result.report["held"], hold_reasons=result.report["hold_reasons"],
        )  # fmt: skip
    return {
        "file": path.name, "held": result.report["held"], "hold_reasons": result.report["hold_reasons"],
        "rows": len(result.listings), "usable": sum(1 for r in result.listings if r["usable"] == "true"),
        "files": files + [f"{stem}_report.json", f"{stem}_producer_report.md"],
    }  # fmt: skip


async def _already_seen(pool, sha: str) -> bool:
    async with pool.connection() as conn:
        cur = await conn.execute("SELECT 1 FROM intake_file WHERE file_sha256 = %s", (sha,))
        return await cur.fetchone() is not None


async def run_inbox(inbox: Path, *, root: Path, pool) -> list[dict]:
    """Each folder under the inbox is a producer (its profile is config/intake/<folder>.yaml). New files only, once."""
    summaries = []
    for folder in sorted(p for p in inbox.iterdir() if p.is_dir()) if inbox.exists() else []:
        profile_path = root / "config" / "intake" / f"{folder.name}.yaml"
        for path in sorted(
            p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONS
        ):
            if not profile_path.exists():
                summaries.append(
                    {"file": path.name, "held": True, "rows": 0, "usable": 0, "files": [],
                     "hold_reasons": [f"no producer profile config/intake/{folder.name}.yaml"]}
                )  # fmt: skip
                continue
            if await _already_seen(pool, hashlib.sha256(path.read_bytes()).hexdigest()):
                continue
            as_of = datetime.fromtimestamp(path.stat().st_mtime, UTC).date().isoformat()
            summary = await process_file(
                path, folder / ("held" if False else "_work") / path.stem, as_of=as_of, producer=folder.name, root=root, pool=pool
            )  # fmt: skip
            target = folder / ("held" if summary["held"] else "processed")
            target.mkdir(exist_ok=True)
            work = folder / "_work" / path.stem
            shutil.move(str(work), str(target / path.stem))
            shutil.move(str(path), str(target / path.name))
            (folder / "_work").rmdir()
            summaries.append(summary)
    return summaries
