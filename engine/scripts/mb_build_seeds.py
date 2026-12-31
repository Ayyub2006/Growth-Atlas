"""Write the generated MagicBricks seeds and allow-patterns from the links MagicBricks itself publishes.

  mb_build_seeds.py [--dry-run]

Input: config/mb_links_discovered.txt (scripts/mb_discover_links.py --write). Each real listing-type page goes to the source that stores
that kind of listing (atlas_engine.mb_seeds.classify); filtered views are skipped. Seeds are written between markers in
config/sources/magicbricks*.yaml, so hand-written seeds stay and a rerun replaces only the generated block.
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

from atlas_engine.listing_export import GUJARAT_CITIES
from atlas_engine.mb_seeds import FAMILIES, allow_pattern, apply_generated_block, classify

ENGINE = Path(__file__).resolve().parent.parent
MARK = "  # generated allow (scripts/mb_build_seeds.py)\n"


def with_allow(yaml_text: str, pattern: str) -> str:
    line = f"{MARK}    - '{pattern}'\n"
    if MARK in yaml_text:
        start = yaml_text.index(MARK)
        return (
            yaml_text[:start]
            + line
            + yaml_text[yaml_text.index("\n", yaml_text.index("\n", start) + 1) + 1 :]
        )
    anchor = re.search(r"  url_allow:[^\n]*\n", yaml_text)
    return yaml_text[: anchor.end()] + line + yaml_text[anchor.end() :]


def main() -> None:
    slugs = [
        u.strip().rsplit("/", 1)[1]
        for u in (ENGINE / "config" / "mb_links_discovered.txt").read_text().split()
        if u.strip()
    ]
    by_source: dict[str, list[str]] = defaultdict(list)
    for slug in sorted(set(slugs)):
        if source := classify(slug):
            by_source[source].append(f"https://www.magicbricks.com/{slug}")
    for source in FAMILIES:
        path = ENGINE / "config" / "sources" / f"{source}.yaml"
        text = path.read_text(encoding="utf-8")
        hand = set(
            re.findall(r'^  - "([^"]+)"$', text.split("# BEGIN generated seeds")[0], re.MULTILINE)
        )
        urls = [u for u in by_source[source] if u not in hand]
        print(
            f"{source}: {len(urls)} generated seeds ({len(by_source[source]) - len(urls)} already hand-written)"
        )
        if "--dry-run" not in sys.argv:
            text = with_allow(
                apply_generated_block(text, urls), allow_pattern(source, GUJARAT_CITIES)
            )
            path.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
