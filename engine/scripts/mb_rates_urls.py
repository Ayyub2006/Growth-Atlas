"""List the MagicBricks locality trend URLs linked from the stored city rate pages (one per line, deduplicated).

  mb_rates_urls.py [--missing]   --missing: only URLs not yet stored in the document table
Reads DATABASE_URL.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import psycopg
from selectolax.lexbor import LexborHTMLParser

TREND = re.compile(
    r"^https://www\.magicbricks\.com/Property-Rates-Trends/[A-Za-z-]+-rates-.+-in-[A-Za-z-]+$"
)


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        pages = conn.execute(
            "SELECT path FROM document WHERE source = 'magicbricks_rates' AND url LIKE '%ALL-RESIDENTIAL-rates-in-%'"
        ).fetchall()
        have = {
            r[0]
            for r in conn.execute(
                "SELECT url FROM document WHERE source = 'magicbricks_rates' AND status = 200"
            )
        }
    urls: dict[str, None] = {}
    for (path,) in pages:
        for anchor in LexborHTMLParser(Path(path).read_text(errors="ignore")).css("a[href]"):
            href = anchor.attributes.get("href", "")
            if TREND.match(href) and (href not in have or "--missing" not in sys.argv):
                urls[href] = None
    print("\n".join(urls))


if __name__ == "__main__":
    main()
