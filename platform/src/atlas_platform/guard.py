"""Pure logic of the section 16e duplicate guard: row normalisation, entity keys, clusters."""

import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from uuid import UUID

from atlas_platform.normalise import area_to_sqft, normalise_name, parse_price_inr

CLUSTER_MIN_ROWS = 10
LINK_TOLERANCE = Decimal("0.03")
FORBIDDEN_MAPPING_PREFIXES = ("contact", "phone", "email", "seller")
# Source COLUMN names that hold personal data (matched after dropping case, spaces and punctuation).
CONTACT_COLUMN_TERMS = ("phone", "mobile", "email", "contact", "seller", "whatsapp", "ownername")
# Our text fields that may carry free text: personal data in them is redacted before storage.
TEXT_FIELDS = ("title", "address", "description", "project", "locality", "city", "status")
REDACTED = "[redacted]"
_MOBILE = re.compile(
    r"(?<!\d)(?:(?:\+?91|0)[\s-]*)?[6-9](?:\d{9}|\d{4}[\s-]\d{5}|\d{2}[\s-]?\d{2}[\s-]?\d{5})(?!\d)"
)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


@dataclass
class GuardReport:
    rows_in: int = 0
    exact_dupes: int = 0
    already_present: int = 0
    versioned: int = 0
    held: int = 0
    quarantined: int = 0
    linked: int = 0
    to_insert: int = 0
    reobserved: int = 0
    blocked_reason: str | None = None
    batch_id: UUID | None = None
    held_reasons: dict[str, int] = field(default_factory=dict)
    quality: dict[str, int] = field(default_factory=dict)


Transform = Callable[[Mapping[str, str], Mapping[str, str]], tuple[str | None, dict]]


def clean(value: str | None) -> str | None:
    text = (value or "").strip()
    return text or None


def to_decimal(value: str | None) -> Decimal | None:
    text = clean(value)
    if text is None:
        return None
    try:
        number = Decimal(text.replace(",", ""))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def dec_str(value: Decimal | None) -> str | None:
    """Canonical text for a Decimal: no exponent, no trailing zeros."""
    if value is None:
        return None
    return format(value.normalize(), "f")


AREA_BASES = {"carpet", "built_up", "super_built_up", "unknown"}


def quality(text: str | None, parsed: Decimal | None) -> str:
    """Contract flag for a numeric value: ok, missing (blank/unparseable) or source_zero."""
    if parsed is None:
        return "missing"
    return "source_zero" if parsed == 0 else "ok"


def _price_fields(value: str | None) -> dict:
    price = parse_price_inr(value)
    if price is not None:
        return {"price": dec_str(price), "price_quality": "ok"}
    return {"price": None, "price_quality": quality(value, to_decimal(value))}


def _area_fields(raw: Mapping[str, str], mapping: Mapping[str, str]) -> dict:
    text = clean(raw.get(mapping["area"]))
    value = to_decimal(text)
    unit = clean(raw.get(mapping["area_unit"])) if "area_unit" in mapping else None
    out = {"area": None, "area_quality": quality(text, value)}
    if value is not None and value != 0:
        try:
            out["area"] = dec_str(area_to_sqft(value, unit) if unit else value)
        except ValueError:  # unknown unit: keep the raw value, never guess a conversion
            out.update(area_raw=text, area_quality="unknown_unit")
    src = clean(raw.get(mapping["area_unit_src"])) if "area_unit_src" in mapping else unit
    basis = (clean(raw.get(mapping["area_basis"])) or "").lower() if "area_basis" in mapping else ""
    out["area_unit_src"] = src
    out["area_basis"] = basis if basis in AREA_BASES else "unknown"
    return out


def normalise_row(raw: Mapping[str, str], mapping: Mapping[str, str]) -> tuple[str | None, dict]:
    """Default row normaliser: returns (source_key, fields). Prices in rupees, areas in sqft."""
    fields: dict = {}
    for ours, column in mapping.items():
        if ours in ("source_key", "area_unit", "area_unit_src", "area_basis"):
            continue
        value = raw.get(column)
        if ours == "price":
            fields.update(_price_fields(value))
        elif ours == "area":
            fields.update(_area_fields(raw, mapping))
        elif ours in ("lat", "lon") or ours == "bhk":
            fields[ours] = dec_str(to_decimal(value))
        else:
            fields[ours] = clean(value)
    if fields.get("locality"):
        fields["locality_norm"] = normalise_name(fields["locality"])
    if fields.get("city"):
        fields["city_norm"] = normalise_name(fields["city"])
    key = clean(raw.get(mapping["source_key"])) if "source_key" in mapping else None
    return key, fields


def fields_hash(fields: Mapping) -> str:
    return hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()


def entity_key(source_key: str | None, fields: Mapping) -> str:
    """Source listing ID when present; else sha256 of title, price, area, lat, lon."""
    if source_key:
        return source_key
    parts = [str(fields.get(k)) for k in ("title", "price", "area", "lat", "lon")]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def find_clusters(rows: list[dict]) -> set[int]:
    """Indexes of rows in a suspected scraping artefact (spec 16e rule 4).

    >= 10 rows sharing title, price and coordinates but with differing areas.
    """
    groups: dict[tuple, list[int]] = defaultdict(list)
    for index, fields in enumerate(rows):
        sig = tuple(fields.get(k) for k in ("title", "price", "lat", "lon"))
        if all(part is not None for part in sig):
            groups[sig].append(index)
    flagged: set[int] = set()
    for members in groups.values():
        areas = {rows[i].get("area") for i in members}
        if len(members) >= CLUSTER_MIN_ROWS and len(areas) > 1:
            flagged.update(members)
    return flagged


def within_tolerance(a: str | None, b: str | None) -> bool:
    if a is None or b is None:
        return False
    x, y = Decimal(a), Decimal(b)
    top = max(x, y)
    return top > 0 and abs(x - y) <= LINK_TOLERANCE * top


def is_contact_column(name: str) -> bool:
    """True for a source column that holds contact or identity data (phone, email, seller, PAN...)."""
    lowered = (name or "").lower()
    squashed = re.sub(r"[^a-z0-9]", "", lowered)
    tokens = re.split(r"[^a-z0-9]+", lowered)
    return (
        any(term in squashed for term in CONTACT_COLUMN_TERMS)
        or "pan" in tokens
        or squashed in ("pancard", "pannumber", "panno")
    )


def contact_columns(mapping: Mapping[str, str]) -> list[str]:
    return sorted({col for col in mapping.values() if is_contact_column(col)})


def redact(text: str | None) -> str | None:
    """Replace an Indian mobile number or an email address inside free text."""
    if not text:
        return text
    return _EMAIL.sub(REDACTED, _MOBILE.sub(REDACTED, text))


def redact_row(raw: Mapping[str, str], mapping: Mapping[str, str]) -> dict:
    """The row with personal data removed from the columns mapped to free-text fields only."""
    text_columns = {col for ours, col in mapping.items() if ours in TEXT_FIELDS}
    return {k: (redact(v) if k in text_columns else v) for k, v in raw.items()}


IDENTIFIER_FIELDS = ("source_key", "reg_no")


def contact_in_identifier(rows: list[Mapping[str, str]], mapping: Mapping[str, str]) -> int | None:
    """1-based row number whose identifier IS a mobile number or contains an email, else None.

    An identifier is never redacted (a redacted key would collide across people), so such a batch
    is rejected whole. Only a value that is wholly a mobile number counts, so a structured id such
    as a registration number that merely contains digits is left alone.
    """
    columns = [mapping[f] for f in IDENTIFIER_FIELDS if f in mapping]
    for number, row in enumerate(rows, start=1):
        for column in columns:
            value = (row.get(column) or "").strip()
            if value and (_EMAIL.search(value) or _MOBILE.fullmatch(value)):
                return number
    return None
