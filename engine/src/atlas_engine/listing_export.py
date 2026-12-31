"""Derived columns for the listing exports: city, property type, sale/rent and residential/commercial."""

from __future__ import annotations

import re
from decimal import Decimal
from urllib.parse import urlsplit

GUJARAT_CITIES = (
    "ahmedabad", "surat", "vadodara", "rajkot", "gandhinagar", "bhavnagar", "jamnagar", "junagadh", "anand", "bharuch",
    "navsari", "mehsana", "morbi", "nadiad", "surendranagar", "porbandar", "valsad", "vapi", "bhuj", "gandhidham",
    "palanpur", "amreli", "godhra", "patan", "dahod", "kalol", "sanand", "dholera", "gift-city",
)  # fmt: skip
TYPE_RULES = (
    (re.compile(r"warehouse|godown", re.IGNORECASE), "warehouse"),
    (
        re.compile(r"commercial\s*/?\s*industrial land|commercial land", re.IGNORECASE),
        "commercial_land",
    ),
    (re.compile(r"office", re.IGNORECASE), "office"),
    (re.compile(r"shop|showroom", re.IGNORECASE), "shop"),
    (re.compile(r"plot|\bland\b", re.IGNORECASE), "plot"),
    (re.compile(r"villa|house|bungalow|row house", re.IGNORECASE), "house"),
    (re.compile(r"flat|apartment|studio|penthouse|builder floor", re.IGNORECASE), "flat"),
)
COMMERCIAL_TYPES = {"office", "shop", "warehouse", "commercial_land"}


def city_from_url(url: str) -> str | None:
    """The rightmost Gujarat city named in the URL path (a locality such as anand-nagar-ahmedabad belongs to Ahmedabad)."""
    path = urlsplit(url).path.lower()
    best, best_at = None, -1
    for city in GUJARAT_CITIES:
        for match in re.finditer(rf"(?<![a-z]){re.escape(city)}(?![a-z])", path):
            if match.start() > best_at:
                best, best_at = city, match.start()
    return best


def property_type(title: str | None) -> str:
    text = title or ""
    for pattern, kind in TYPE_RULES:
        if pattern.search(text):
            return kind
    return "other"


def listing_segment(source_id: str, kind: str) -> tuple[str, str]:
    """(sale|rent, residential|commercial)."""
    listing = "rent" if source_id.endswith("_rent") else "sale"
    segment = (
        "commercial"
        if source_id.endswith("_commercial") or kind in COMMERCIAL_TYPES
        else "residential"
    )
    return listing, segment


MB_ID = re.compile(r"[?&]id=([0-9a-f]+)$", re.IGNORECASE)
TRAILING_ID = re.compile(r"/(\d{5,})(?:/project)?$")
LISTING_SLUG = re.compile(r"[a-z]{1,2}(\d{5,})$", re.IGNORECASE)
SLUG_AREA = re.compile(
    r"-(\d+(?:\.\d+)?)-(sq-ft|sq-yd|sq-yard|sq-yards|sq-m|sqm)(?=-|/|$|&)", re.IGNORECASE
)
SQFT_PER = {
    "sq-ft": Decimal(1),
    "sq-yd": Decimal(9),
    "sq-yard": Decimal(9),
    "sq-yards": Decimal(9),
    "sq-m": Decimal("10.7639"),
    "sqm": Decimal("10.7639"),
}


def listing_id(source_id: str, link: str | None) -> tuple[str | None, str | None]:
    """(native id as it appears in the link, readable id): MagicBricks hex id -> MB87509473, Square Yards trailing number, ..."""
    if not link:
        return None, None
    if source_id.startswith("magicbricks"):
        match = MB_ID.search(link)
        if not match:
            return None, None
        try:
            return match.group(1), bytes.fromhex(match.group(1)).decode("ascii")
        except ValueError:
            return match.group(1), None
    path = urlsplit(link).path.rstrip("/")
    match = TRAILING_ID.search(path)
    if match:
        return match.group(1), match.group(1)
    last = path.rsplit("/", 1)[-1]
    inner = LISTING_SLUG.search(last)
    if inner and last.lower().startswith("li"):
        return last, inner.group(1)
    tail = re.search(r"-(?:npd-)?(\d{4,})$", last)
    return (tail.group(1), tail.group(1)) if tail else (None, None)


def slug_area(link: str | None) -> tuple[str | None, str | None, str | None]:
    """(value, unit, sqft) of the area written in the link slug; the unit is the seller's own (sq-ft, sq-yd or sq-m)."""
    match = SLUG_AREA.search(link or "")
    if not match:
        return None, None, None
    value, unit = Decimal(match.group(1)), match.group(2).lower()
    sqft = (value * SQFT_PER[unit]).quantize(Decimal("0.1")).normalize()
    return match.group(1), unit if unit in ("sq-ft", "sq-m") else "sq-yd", format(sqft, "f")


def locality_from_title(title: str | None) -> str | None:
    """The text after the last ' in ' of a listing title, without a trailing comma-separated or trailing known city."""
    match = re.search(r"\bin\s+(.+)$", title or "", re.IGNORECASE)
    if not match:
        return None
    place = re.sub(r"\s+", " ", match.group(1)).strip()
    if "," in place:
        return place.split(",")[0].strip() or None
    words = place.split(" ")
    if len(words) > 1 and words[-1].lower() in GUJARAT_CITIES:
        words = words[:-1]
    return " ".join(words) or None
