"""MagicBricks coverage audit from stored data only (no requests): for every seed page, what MagicBricks says it holds
(`resultCount` in the first stored page) against the distinct listings we collected under that seed.

  mb_coverage.py [--gaps]    --gaps: print only seeds below 90% coverage

Reads DATABASE_URL and config/sources/magicbricks*.yaml.
"""

from __future__ import annotations

import os
import re
import sys
from collections import defaultdict
from pathlib import Path

import psycopg
import yaml
import zstandard

ENGINE = Path(__file__).resolve().parent.parent
SOURCES = ("magicbricks", "magicbricks_rent", "magicbricks_commercial")
COUNT = re.compile(r'"resultCount":(\d+)')
PAGE_SIZE = 30


def seeds(source: str) -> list[str]:
    return yaml.safe_load((ENGINE / "config" / "sources" / f"{source}.yaml").read_text())["seeds"]


def stored_count(snapshots: Path, sha: str) -> int | None:
    path = snapshots / sha[:2] / sha[2:4] / f"{sha}.zst"
    if not path.exists():
        return None
    html = (
        zstandard.ZstdDecompressor().stream_reader(path.open("rb")).read().decode("utf-8", "ignore")
    )
    found = COUNT.search(html)
    return int(found.group(1)) if found else None


def main() -> None:
    snapshots = Path(os.environ.get("ATLAS_SNAPSHOT_DIR", ENGINE / "snapshots"))
    rows = []
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        for source in SOURCES:
            collected: dict[str, set[str]] = defaultdict(set)
            first_sha: dict[str, str] = {}
            for url, link, sha in conn.execute(
                "SELECT url, coalesce(fields->>'link', ''), snapshot_sha256 FROM record WHERE source_id = %s ORDER BY id",
                (source,),
            ):
                base = re.sub(r"/page-\d+$", "", url)
                if link:
                    collected[base].add(link)
                if base == url:
                    first_sha[base] = sha
            for seed in seeds(source):
                total = stored_count(snapshots, first_sha[seed]) if seed in first_sha else None
                have = len(collected.get(seed, ()))
                rows.append((source, seed.rsplit("/", 1)[-1], total, have))
    gaps_only = "--gaps" in sys.argv
    by_source: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
    for source, name, total, have in rows:
        tally = by_source[source]
        tally[0] += 1
        if total is None:
            tally[3] += 1
            continue
        tally[1] += total
        tally[2] += min(have, total)
        ratio = have / total if total else 1.0
        if not gaps_only or ratio < 0.9:
            print(
                f"{source:22} {name[:62]:62} says {total:6}  have {have:6}  {ratio:5.0%}"
                + ("  <-- gap" if ratio < 0.9 else "")
            )
    for source, (seeds_n, said, got, unknown) in by_source.items():
        print(
            f"== {source}: {seeds_n} seeds ({unknown} never fetched or no count); pages say {said}, we hold {got} ({got / said:.0%})"
            if said
            else f"== {source}: no counts"
        )


if __name__ == "__main__":
    main()
