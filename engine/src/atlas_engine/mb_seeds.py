"""MagicBricks listing-page families: which page belongs to which source, the URL allow-list per source, and the generated seed block.

Only real listing types are crawled. Filtered views of the same listings (by BHK, "ready to move", "luxury", "corner plots", owner-only,
resale) and the all-types aggregate pages are not: they repeat listings the type pages already hold.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

SALE_FAMILIES = (
    "flats-in", "independent-house-for-sale-in", "residential-plots-land-for-sale-in", "villa-for-sale-in", "penthouse-for-sale-in",
    "builder-floor-for-sale-in", "agricultural-land-for-sale-in", "farm-house-for-sale-in",
)  # fmt: skip
COMMERCIAL_FAMILIES = (
    "office-space-for-sale-in", "shops-for-sale-in", "showroom-for-sale-in", "commercial-land-for-sale-in", "warehouse-godown-for-sale-in",
    "industrial-land-for-sale-in", "industrial-building-for-sale-in", "industrial-shed-for-sale-in",
)  # fmt: skip
RENT_FAMILIES = (
    "flats-for-rent-in", "independent-house-for-rent-in", "villa-for-rent-in", "office-space-for-rent-in", "shops-for-rent-in",
    "showroom-for-rent-in", "single-room-for-rent-in", "pg-in", "hostels-in", "coliving-spaces-in", "builder-floor-for-rent-in",
    "agricultural-land-for-rent-in", "farm-house-for-rent-in", "commercial-land-for-rent-in", "industrial-land-for-rent-in",
    "industrial-shed-for-rent-in", "warehouse-godown-for-rent-in",
)  # fmt: skip
FAMILIES = {
    "magicbricks": SALE_FAMILIES,
    "magicbricks_commercial": COMMERCIAL_FAMILIES,
    "magicbricks_rent": RENT_FAMILIES,
}
SUFFIX = {
    "magicbricks": r"(?:-for-sale)?-pppfs",
    "magicbricks_commercial": r"-pppfs",
    "magicbricks_rent": r"-pppfr",
}
BEGIN, END = "  # BEGIN generated seeds (scripts/mb_build_seeds.py)\n", "  # END generated seeds\n"


def classify(slug: str) -> str | None:
    """The source a listing-page slug belongs to, or None for filtered views and aggregate pages."""
    for source, families in FAMILIES.items():
        for family in families:
            if slug.startswith(family + "-") and slug.endswith(("-pppfs", "-pppfr")):
                return source if (source == "magicbricks_rent") == slug.endswith("-pppfr") else None
    return None


def allow_pattern(source: str, cities: Sequence[str]) -> str:
    """Regex for a source (applied by the engine to the full URL):  its type families, any locality words, then a listed Gujarat city, then optional paging."""
    cities_alt = "|".join(
        re.escape(c) for c in sorted(cities, key=len, reverse=True) if c != "gift-city"
    )
    families = "|".join(re.escape(f) for f in FAMILIES[source])
    return rf"/(?:{families})-(?:[a-z0-9]+-)*(?:{cities_alt}){SUFFIX[source]}(?:/page-\d+)?$"


def apply_generated_block(yaml_text: str, urls: Sequence[str]) -> str:
    """Put the generated seeds between BEGIN/END markers just before `options:`; replacing the block in place keeps hand-written seeds."""
    block = BEGIN + "".join(f'  - "{u}"\n' for u in urls) + END
    if BEGIN in yaml_text:
        start = yaml_text.index(BEGIN)
        return yaml_text[:start] + block + yaml_text[yaml_text.index(END) + len(END) :]
    marker = "options:\n"
    return yaml_text.replace(marker, block + marker, 1)
