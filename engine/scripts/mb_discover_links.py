"""Scan every stored MagicBricks page for the listing-page links MagicBricks itself publishes (no requests).

  mb_discover_links.py [--write]

Prints the URL families (property types) and, per Gujarat city, how many locality pages exist; with --write saves the full link
list to engine/config/mb_links_discovered.txt (one URL per line) for building seeds. Reads DATABASE_URL.
"""

from __future__ import annotations

import os
import re
import sys
from collections import Counter
from pathlib import Path

import psycopg
import zstandard

from atlas_engine.listing_export import GUJARAT_CITIES

ENGINE = Path(__file__).resolve().parent.parent
CITY_ALT = "|".join(sorted((c for c in GUJARAT_CITIES if c != "gift-city"), key=len, reverse=True))
LINK = re.compile(r'https://www\.magicbricks\.com/([a-z0-9-]+-(?:pppfs|pppfr))(?=["\'<\s])')
SPLIT = re.compile(
    rf"^(?P<head>.+?)-(?P<city>{CITY_ALT})(?P<tail>(?:-for-sale|-for-rent)?)-(?P<kind>pppfs|pppfr)$"
)


def main() -> None:
    snapshots = Path(os.environ.get("ATLAS_SNAPSHOT_DIR", ENGINE / "snapshots"))
    links: set[str] = set()
    decompress = zstandard.ZstdDecompressor()
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        shas = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT snapshot_sha256 FROM record WHERE source_id LIKE 'magicbricks%'"
            )
        ]
    for sha in shas:
        path = snapshots / sha[:2] / sha[2:4] / f"{sha}.zst"
        if path.exists():
            html = decompress.stream_reader(path.open("rb")).read().decode("utf-8", "ignore")
            links.update(LINK.findall(html))
    gujarat = sorted(slug for slug in links if SPLIT.match(slug))
    per_city = Counter(SPLIT.match(slug)["city"] for slug in gujarat)
    print(
        f"{len(shas)} stored pages scanned; {len(links)} listing-page links; {len(gujarat)} for Gujarat cities"
    )
    print("link pages per city:", per_city.most_common(15))
    if "--write" in sys.argv:
        out = ENGINE / "config" / "mb_links_discovered.txt"
        out.write_text(
            "\n".join(f"https://www.magicbricks.com/{slug}" for slug in gujarat) + "\n",
            encoding="utf-8",
        )
        print("written", out)


if __name__ == "__main__":
    main()
