"""Value normalisers: Indian price text, area units, dates, place names. Decimal only."""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

_MULTIPLIERS = {
    "cr": Decimal(10000000),
    "crore": Decimal(10000000),
    "crores": Decimal(10000000),
    "l": Decimal(100000),
    "lac": Decimal(100000),
    "lakh": Decimal(100000),
    "lakhs": Decimal(100000),
    "lacs": Decimal(100000),
}

_SQFT_PER_UNIT = {
    "sqft": Decimal(1),
    "sqyd": Decimal(9),
    "sqm": Decimal("10.7639"),
    "sqmt": Decimal("10.7639"),
    "acre": Decimal(43560),
    "hectare": Decimal(107639),
}

_PRICE_RE = re.compile(r"^([0-9][0-9,]*(?:\.[0-9]+)?)\s*([a-z]*)$")


def parse_price_inr(text: str | None) -> Decimal | None:
    """Parse '₹ 1.21 Cr' / '75 L' / '45,00,000' to rupees. Missing, unparseable or zero -> None."""
    if not text:
        return None
    cleaned = text.lower().replace("₹", "").replace("rs.", "").replace("inr", "").strip()
    match = _PRICE_RE.match(cleaned)
    if not match:
        return None
    number, suffix = match.groups()
    if suffix and suffix not in _MULTIPLIERS:
        return None
    try:
        value = Decimal(number.replace(",", "")) * _MULTIPLIERS.get(suffix, Decimal(1))
    except InvalidOperation:
        return None
    if value <= 0:
        return None
    return value.quantize(Decimal(1)) if value == value.to_integral() else value


def area_to_sqft(value: Decimal, unit: str) -> Decimal:
    """Convert an area to square feet. Raises ValueError for an unknown unit."""
    key = re.sub(r"[^a-z]", "", unit.lower())
    key = {"squarefeet": "sqft", "squareyards": "sqyd", "squaremeters": "sqm"}.get(key, key)
    if key not in _SQFT_PER_UNIT:
        raise ValueError(f"unknown area unit: {unit!r}")
    return value * _SQFT_PER_UNIT[key]


def parse_date(text: str | None) -> date | None:
    """Parse dd/mm/yyyy or ISO yyyy-mm-dd; invalid or empty -> None."""
    if not text:
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            continue
    return None


def normalise_name(text: str) -> str:
    """Lowercase, letters and digits only: 'Sabar Kantha' == 'Sabarkantha'."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


# --- property type and area basis: the ONE place source vocabulary is mapped (spec 7.2) ---
PTYPES = ("flat", "house", "plot")
KNOWN_BASES = (
    "carpet",
    "built_up",
    "super_built_up",
)  # verified area bases: only these are ever pooled together
# 'unknown' is its OWN bucket (Nash 2026-11-25): never pooled with a known basis, shown as an indicative range labelled "area basis not specified".
PUBLISH_BASES = (*KNOWN_BASES, "unknown")
_PTYPE_BY_SOURCE = {
    "plot": "plot",
    "land": "plot",
    "residential plot": "plot",
    "residential land": "plot",
    "residential apartment": "flat",
    "apartment": "flat",
    "flat": "flat",
    "residential flat": "flat",
    "villa": "house",
    "independent house": "house",
    "house": "house",
    "residential house": "house",
    "bungalow": "house",
    "row house": "house",
}
_FLAT_WORDS = re.compile(r"\b(flat|apartment)s?\b")
_HOUSE_WORDS = re.compile(r"\b(villa|bungalow|row ?house|independent house|house)s?\b")


def canonical_ptype(ptype: str | None, title: str | None = None) -> str | None:
    """flat | house | plot, or None when the source does not say reliably.

    A generic 'Residential' (Square Yards, Magicbricks) is flat OR house, so the listing title
    decides; a title that names both, or neither, stays None. Commercial is never mapped.
    """
    key = re.sub(r"\s+", " ", (ptype or "").strip().lower())
    if key in _PTYPE_BY_SOURCE:
        return _PTYPE_BY_SOURCE[key]
    if key != "residential":
        return None
    text = (title or "").lower()
    flat, house = bool(_FLAT_WORDS.search(text)), bool(_HOUSE_WORDS.search(text))
    if flat != house:
        return "flat" if flat else "house"
    return None
