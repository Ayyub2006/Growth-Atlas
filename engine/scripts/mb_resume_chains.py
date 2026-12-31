"""Resume MagicBricks pagination chains that ended early (a page showed nothing new to the source, though the site lists many more).

  mb_resume_chains.py <audit.log> <source> [--apply]

Reads the coverage audit (mb_coverage.py output), takes the seeds flagged "<-- gap" for the source, finds the highest page of each already in the queue and,
with --apply, makes that page due now. Run the source afterwards with ATLAS_FULL_SWEEP=1 so the chain walks every remaining page instead of stopping at the
first page with nothing new. Only the queue's schedule (not_before) changes; nothing is fetched here. Reads DATABASE_URL.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import psycopg

PAGE = re.compile(r"/page-(\d+)$")
HOST = "https://www.magicbricks.com/"
LINE = re.compile(
    r"^(?P<source>\S+)\s+(?P<slug>\S+-pppf[sr])\s+says\s+\d+\s+have\s+\d+\s+\d+%\s+<-- gap"
)


def seed_of(url: str) -> str:
    return PAGE.sub("", url)


def flagged(lines: list[str], source: str) -> set[str]:
    """Seed slugs the audit flagged as gaps for `source`."""
    out = set()
    for line in lines:
        m = LINE.match(line.strip())
        if m and m["source"] == source:
            out.add(m["slug"])
    return out


def last_pages(urls: list[str], seeds: set[str]) -> list[str]:
    """For each seed in `seeds` (full URLs), the queue URL with the highest page number."""
    best: dict[str, tuple[int, str]] = {}
    for url in urls:
        seed = seed_of(url)
        if seed not in seeds:
            continue
        m = PAGE.search(url)
        number = int(m[1]) if m else 1
        if seed not in best or number > best[seed][0]:
            best[seed] = (number, url)
    return [url for _, url in best.values()]


def main() -> None:
    log, source = Path(sys.argv[1]), sys.argv[2]
    slugs = flagged(log.read_text(encoding="utf-8").splitlines(), source)
    seeds = {HOST + slug for slug in slugs}
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        urls = [r[0] for r in conn.execute("SELECT url FROM queue WHERE source_id = %s", (source,))]
        pages = last_pages(urls, seeds)
        print(f"{source}: {len(slugs)} flagged seeds, {len(pages)} found in the queue")
        if "--apply" in sys.argv and pages:
            conn.execute(
                "UPDATE queue SET not_before = now() WHERE source_id = %s AND url = ANY(%s)",
                (source, pages),
            )
            print(f"made {len(pages)} last pages due now; run the source with ATLAS_FULL_SWEEP=1")


if __name__ == "__main__":
    main()
