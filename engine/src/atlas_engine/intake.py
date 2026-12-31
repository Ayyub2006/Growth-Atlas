"""Third-party listing file intake: repair from evidence in the row, derive identity, flag quality, drop modelled columns.

See docs/INTAKE_BLEND.md. Every repair is flagged; raw values stay next to the cleaned ones; nothing is guessed.
"""

from __future__ import annotations

import hashlib
import math
import re
import statistics
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal

from atlas_engine.formats.values.common import to_decimal
from atlas_engine.formats.values.locality import Gazetteer, parse_locality

OUTPUT_COLUMNS = (
    "source_family", "source_platform", "source_row_id", "listing_fingerprint", "as_of", "file_sha256",
    "city", "locality", "locality_raw", "locality_id", "project_name", "project_name_norm", "builder_name",
    "property_type", "sub_type", "bhk", "bathrooms", "floor", "possession_status",
    "price_inr", "price_display_raw", "area_sqft", "area_unit_src", "area_display_raw", "area_basis",
    "ppsf_observed", "url_listing", "flags", "usable",
)  # fmt: skip
AREA_FACTORS = {
    "sq.ft.": ("sqft", 1),
    "sq.yd.": ("sqyd", 9),
    "sq.mt.": ("sqm", Decimal("10.7639")),
    "acre": ("acre", 43560),
}
PLACEHOLDER_BUILDERS = {"private developer / resale", "view number", ""}
UNVERIFIED_SOURCES = {"OpenData-PyPI"}
AREA_DISPLAY = re.compile(r"^\s*([\d,]+(?:\.\d+)?)\s*([A-Za-z.]+)")
TITLE_PLACE = re.compile(r"for\s+sale\s+in\s+(.+)$", re.IGNORECASE)
TITLE_BHK = re.compile(r"(?<!\d)(\d{1,2}(?:\.\d)?)\s*bhk", re.IGNORECASE)
OUTLIER_FACTOR = math.log(3)
MIN_BASELINE = 15
GENERIC_URL_ROWS = 5


def _text(value: object) -> str:
    return "" if value is None else re.sub(r"\s+", " ", str(value)[:MAX_TEXT]).strip()


MAX_TEXT = 512
NOISE_STEP = Decimal("0.000001")
MAX_VALUE = Decimal(10) ** 15
MAX_BHK = Decimal(50)
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")
# Columns the code builds itself from digits, hashes or fixed words. Everything else is copied from a third-party
# file and gets formula protection, so a new copied column is safe by default.
GENERATED_COLUMNS = frozenset(
    {
        "listing_fingerprint", "as_of", "file_sha256", "locality_id", "project_name_norm", "bhk", "bathrooms", "price_inr",
        "area_sqft", "area_unit_src", "area_basis", "ppsf_observed", "url_listing", "flags", "usable",
    }
)  # fmt: skip


def _decimal(value: object) -> Decimal | None:
    text = _text(value)
    number = to_decimal(text) if text else None
    if number is None or not number.is_finite() or not 0 <= number < MAX_VALUE:
        return None
    return number.quantize(
        NOISE_STEP
    )  # float noise from the producer (x.0000000002) must not move a rounding boundary


def _safe_cell(value: str) -> str:
    """A third-party text that starts like a spreadsheet formula gets a leading quote."""
    return "'" + value if value.startswith(FORMULA_STARTS) else value


def _family(platform: str) -> str:
    return "builder:" + platform.split("-", 1)[1] if platform.startswith("Builder-") else platform


def _int_text(number: Decimal | None) -> str:
    return "" if number is None else str(int(number.quantize(Decimal(1), rounding=ROUND_HALF_UP)))


def clean_row(
    raw: dict, *, as_of: str, file_sha256: str, gazetteer: Gazetteer | None
) -> dict[str, str]:
    flags: list[str] = []
    platform, city = _text(raw.get("source_platform")), _text(raw.get("city"))
    title = _text(raw.get("title"))

    locality_raw = _text(raw.get("locality"))
    locality, project = locality_raw, _text(raw.get("project_name"))
    place = TITLE_PLACE.search(title)
    if place:
        parts = [p.strip() for p in place.group(1).split(",") if p.strip()]
        if len(parts) >= 2 and locality_raw.casefold() == city.casefold():
            locality = parts[-2]
            flags.append("locality:from_title")
        if len(parts) >= 3 and not project:
            project = parts[0]
            flags.append("project:from_title")
    if locality.casefold() == city.casefold():
        flags.append("locality:city_level")
    locality_id = ""
    if (
        gazetteer is not None
        and city.casefold() == "ahmedabad"
        and "locality:city_level" not in flags
    ):
        match = parse_locality(locality, gazetteer)
        locality_id = match.key or ""
        if not locality_id:
            flags.append("locality:unmatched")

    bhk = _text(raw.get("bedrooms"))
    bhk_number = _decimal(bhk)
    if bhk_number and bhk_number <= MAX_BHK:
        bhk = format(bhk_number.normalize(), "f")
    elif bhk:
        bhk = ""
        flags.append("bhk:invalid")
    if not bhk:
        found = TITLE_BHK.search(title)
        bhk = format(Decimal(found.group(1)).normalize(), "f") if found else ""
        if bhk:
            flags.append("bhk:from_title")

    bathrooms = _text(raw.get("bathrooms"))
    bathrooms_number = _decimal(bathrooms)
    if bathrooms_number is not None and 0 < bathrooms_number <= MAX_BHK:
        bathrooms = format(bathrooms_number.normalize(), "f")
    elif bathrooms:
        bathrooms = ""
        flags.append("bathrooms:invalid")

    price_text = _text(raw.get("price_inr"))
    price = _decimal(price_text)
    if not price_text:
        flags.append("price:missing")
    elif price is None:
        flags.append("price:invalid")
    elif price == 0:
        flags.append("price:source_zero")
        price = None

    area_raw = _decimal(raw.get("area_sqft"))
    area, unit_src = area_raw, ""
    shown = AREA_DISPLAY.match(_text(raw.get("area_display")))
    if shown:
        value = to_decimal(shown.group(1))
        unit, factor = AREA_FACTORS.get(shown.group(2).lower(), ("", None))
        unit_src = unit
        needs_repair = not area_raw or (
            value is not None
            and factor is not None
            and abs(value * Decimal(str(factor)) / area_raw - 1) > Decimal("0.03")
        )
        if value is not None and factor is not None and needs_repair:
            area = value * Decimal(str(factor))
            flags.append("area:repaired_from_display")
    if area is not None and area == 0:
        flags.append("area:source_zero")
        area = None
    if area is None and "area:source_zero" not in flags:
        flags.append("area:missing")

    ppsf = price / area if price is not None and area else None
    url = _text(raw.get("url"))
    if not url.startswith("http") or "javascript:" in url:
        url = ""
        flags.append("url:junk")
    builder = (
        ""
        if _text(raw.get("builder_name")).casefold() in PLACEHOLDER_BUILDERS
        else _text(raw.get("builder_name"))
    )
    family = _family(platform)
    if platform in UNVERIFIED_SOURCES:
        flags.append("source:unverified")

    project_norm = re.sub(r"[^a-z0-9]", "", project.casefold())
    fingerprint = hashlib.sha1(
        "|".join(
            [
                family,
                city,
                locality,
                project,
                _text(raw.get("floor")),
                bhk,
                _int_text(price),
                _int_text(area),
            ]
        )
        .casefold()
        .encode()
    ).hexdigest()[:16]
    usable = price is not None and area is not None and "source:unverified" not in flags
    row = {
        "source_family": family, "source_platform": platform, "source_row_id": _text(raw.get("property_id")),
        "listing_fingerprint": fingerprint, "as_of": as_of, "file_sha256": file_sha256, "city": city,
        "locality": locality, "locality_raw": locality_raw, "locality_id": locality_id, "project_name": project,
        "project_name_norm": project_norm, "builder_name": builder, "property_type": _text(raw.get("property_type")),
        "sub_type": _text(raw.get("sub_type")), "bhk": bhk, "bathrooms": bathrooms,
        "floor": _text(raw.get("floor")), "possession_status": _text(raw.get("possession_status")),
        "price_inr": _int_text(price), "price_display_raw": _text(raw.get("price_display")),
        "area_sqft": _int_text(area) if area is not None and area >= 10 else (str(area.quantize(Decimal("0.01"))) if area is not None else ""),
        "area_unit_src": unit_src, "area_display_raw": _text(raw.get("area_display")), "area_basis": "unknown",
        "ppsf_observed": _int_text(ppsf), "url_listing": url, "flags": "|".join(flags),
        "usable": "true" if usable else "false",
    }  # fmt: skip
    return {k: v if k in GENERATED_COLUMNS else _safe_cell(v) for k, v in row.items()}


def _flag(row: dict, flag: str, *, unusable: bool = False) -> None:
    row["flags"] = "|".join([*filter(None, row["flags"].split("|")), flag])
    if unusable:
        row["usable"] = "false"


def clean_file(
    rows, *, as_of: str, file_sha256: str, gazetteer: Gazetteer | None
) -> tuple[list[dict], dict]:
    """Clean every row, then apply file-level gates: duplicates, generic URLs, robust price-per-sqft outliers."""
    cleaned = []
    for raw in rows:
        try:
            cleaned.append(
                clean_row(raw, as_of=as_of, file_sha256=file_sha256, gazetteer=gazetteer)
            )
        except Exception:  # noqa: BLE001 - one hostile row must not stop a daily file
            cleaned.append(
                {c: "" for c in OUTPUT_COLUMNS} | {"source_row_id": _text(raw.get("property_id")), "flags": "row:unparsed",
                 "usable": "false", "as_of": as_of, "file_sha256": file_sha256}
            )  # fmt: skip
    seen: set[str] = set()
    for row in cleaned:
        key = row["listing_fingerprint"]
        if key and key in seen:
            _flag(row, "duplicate_in_file", unusable=True)
        seen.add(key)
    url_counts = Counter(r["url_listing"] for r in cleaned if r["url_listing"])
    for row in cleaned:
        if row["url_listing"] and url_counts[row["url_listing"]] > GENERIC_URL_ROWS:
            row["url_listing"] = ""
            _flag(row, "url:generic")
    groups: dict[tuple[str, str], list[float]] = {}
    for row in cleaned:
        if row["ppsf_observed"] and "duplicate_in_file" not in row["flags"]:
            groups.setdefault((row["city"], row["property_type"]), []).append(
                math.log(int(row["ppsf_observed"]))
            )
    baseline = {k: statistics.median(v) for k, v in groups.items() if len(v) >= MIN_BASELINE}
    for row in cleaned:
        if not row["ppsf_observed"] or int(row["ppsf_observed"]) <= 0:
            continue
        base = baseline.get((row["city"], row["property_type"]))
        if base is None:
            _flag(row, "ppsf:no_baseline")
        elif abs(math.log(int(row["ppsf_observed"])) - base) > OUTLIER_FACTOR:
            _flag(row, "ppsf:outlier", unusable=True)
    report = {
        "rows": len(cleaned),
        "usable": sum(1 for r in cleaned if r["usable"] == "true"),
        "families": dict(Counter(r["source_family"] for r in cleaned)),
        "flags": dict(
            Counter(f for r in cleaned for f in filter(None, r["flags"].split("|"))).most_common()
        ),
    }
    return cleaned, report
