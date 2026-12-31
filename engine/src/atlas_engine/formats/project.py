"""Project a parsed record into typed CORE columns, keeping raw text, confidence and issues.

Rules: one bad field nulls only that field; nothing is dropped (unknown fields go to `extra`);
personal keys are dropped with an issue; every free-text value is redacted before it can be stored;
a repaired JSON document never yields a confident number.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from atlas_engine.config import CANONICAL_FIELDS, SourceConfig
from atlas_engine.formats.values.area import Area, parse_area
from atlas_engine.formats.values.bhk import parse_bhk
from atlas_engine.formats.values.dates import parse_date
from atlas_engine.formats.values.locality import Gazetteer, parse_locality
from atlas_engine.formats.values.price import numeric_price, parse_price
from atlas_engine.redact import redact_contacts, redact_fields

PARSER_VERSION = 5  # 5: rent amounts judged against a monthly-rent range; 2: rupee default unit for rent amounts; 3: area basis from the selector; 4: labelled area_basis field
MAX_TEXT = 500
MAX_EXTRA_BYTES = 20_000
REVIEW_CONFIDENCE = 0.8
REPAIRED_CAP = 0.5
PII_TOKENS = {
    "tel",
    "telephone",
    "email",
    "mail",
    "phone",
    "mobile",
    "mobileno",
    "whatsapp",
    "agent",
    "seller",
    "contact",
    "owner",
    "broker",
    "dealer",
    "advertiser",
    "landlord",
    "realtor",
    "username",
}
PII_COMPOUNDS = {
    "postedby",
    "listedby",
    "postedbyname",
    "listedbyname",
    "contactperson",
    "contactname",
}
AREA_PRIORITY = ("carpet", "built_up", "super_built_up", "plot", "unknown")
INFO_CODES = {
    "locality_unmatched",
    "default_unit",
    "lower_bound",
    "relative",
    "numeric_input",
    "range_low",
    "range_high",
    "input_truncated",
}
TOKEN_SPLIT = re.compile(r"[^A-Za-z]+|(?<=[a-z])(?=[A-Z])")


@dataclass(frozen=True)
class Issue:
    field: str
    code: str
    severity: str = "review"


@dataclass(frozen=True)
class Projection:
    row: dict[str, Any]
    issues: tuple[Issue, ...]
    usable: bool
    needs_review: bool
    winners: dict[str, int] = field(default_factory=dict)
    filled: frozenset[str] = frozenset()


def _is_pii_key(key: str) -> bool:
    tokens = [token.lower() for token in TOKEN_SPLIT.split(key) if token]
    return "".join(tokens) in PII_COMPOUNDS or any(token in PII_TOKENS for token in tokens)


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, bool | int | float | Decimal):
        return str(value)
    return json.dumps(value, default=str, ensure_ascii=False)


def _clean(text: str) -> str:
    return redact_contacts(text)[0][:MAX_TEXT]


class _Builder:
    def __init__(
        self, src: SourceConfig, observed_at: datetime, gazetteer: Gazetteer | None, repaired: bool
    ):
        self.src, self.observed_at, self.gazetteer = src, observed_at, gazetteer
        self.cap = REPAIRED_CAP if repaired else 1.0
        self.row: dict[str, Any] = {}
        self.meta: dict[str, dict] = {}
        self.issues: list[Issue] = []
        self.low_confidence = repaired

    def note(self, name: str, confidence: float, notes: tuple[str, ...], method: str) -> float:
        confidence = min(confidence, self.cap)
        self.meta[name] = {"method": method, "confidence": confidence, "notes": list(notes)}
        if confidence < REVIEW_CONFIDENCE:
            self.low_confidence = True
        for code in notes:
            if code not in INFO_CODES:
                self.issues.append(Issue(name, code))
        return confidence

    def fail(self, name: str, notes: tuple[str, ...], method: str) -> None:
        self.meta[name] = {"method": method, "confidence": 0.0, "notes": list(notes)}
        self.issues.append(Issue(name, notes[0] if notes else "unparseable"))


def _price(b: _Builder, raw_value: Any, text: str) -> None:
    numeric = isinstance(raw_value, int | float | Decimal) and not isinstance(raw_value, bool)
    scaled = numeric and b.src.price_unit_default and Decimal(str(raw_value)) < 100000
    result = (
        numeric_price(text, Decimal(str(raw_value)))
        if numeric and not scaled
        else parse_price(text, default_unit=b.src.price_unit_default)
    )
    if not result.ok:
        b.fail("price", result.notes, "parse_price")
        return
    b.note("price", result.confidence, result.notes, "parse_price")
    b.row.update(
        price_basis=result.basis,
        price_inr=result.total_inr,
        price_low=result.low,
        price_high=result.high,
        price_per_sqft=result.per_sqft_inr,
    )


def _area_json(area: Area) -> dict:
    return {
        "value": str(area.value) if area.value is not None else None,
        "unit": area.unit,
        "kind": area.kind,
        "sqft": None if area.sqft is None else str(area.sqft),
        "confidence": area.confidence,
        "notes": list(area.notes),
    }


def _area(b: _Builder, text: str) -> None:
    areas = parse_area(text, bigha_sqft=b.src.bigha_sqft)
    if not areas:
        b.fail("area", ("no_area",), "parse_area")
        return
    b.row["areas"] = [_area_json(a) for a in areas]
    chosen = next(
        (a for kind in AREA_PRIORITY for a in areas if a.kind == kind and a.sqft is not None), None
    )
    notes = tuple(n for a in areas for n in a.notes)
    if chosen is None:
        b.note("area", min(a.confidence for a in areas), notes, "parse_area")
        return
    b.note("area", chosen.confidence, notes, "parse_area")
    b.row.update(area_sqft=chosen.sqft, area_kind=chosen.kind)


def _bhk(b: _Builder, text: str) -> None:
    result = parse_bhk(text)
    if not result.ok:
        b.fail("bhk", result.notes, "parse_bhk")
        return
    b.note("bhk", result.confidence, result.notes, "parse_bhk")
    b.row.update(bhk=result.rooms, bhk_kind=result.kind)


def _listed(b: _Builder, text: str) -> None:
    result = parse_date(text, b.observed_at)
    if not result.ok:
        b.fail("listed", result.notes, "parse_date")
        return
    b.note("listed", result.confidence, result.notes, "parse_date")
    b.row.update(listed_date=result.value, listed_granularity=result.granularity)


def _locality(b: _Builder, text: str) -> None:
    if b.gazetteer is None:
        return
    result = parse_locality(text, b.gazetteer)
    if result.key:
        b.meta["locality"] = {
            "method": result.method,
            "confidence": result.score / 100,
            "notes": [],
        }
        b.row.update(locality_key=result.key, locality_score=result.score)
        if result.score < 95:
            b.low_confidence = True
        return
    code = "locality_ambiguous" if result.ambiguous else "locality_unmatched"
    severity = "review" if result.ambiguous else "info"
    b.meta["locality"] = {"method": result.method, "confidence": 0.0, "notes": [code]}
    b.issues.append(Issue("locality", code, severity))


def _json_safe(value: Any) -> Any:
    return json.loads(json.dumps(redact_fields(value), default=str, ensure_ascii=False))


def _split_fields(fields: Mapping[str, Any], mapped_keys: set[str]):
    extra, dropped, winners = {}, [], {}
    for key, value in fields.items():
        if key == "_selector_index" and isinstance(value, dict):
            winners = {str(k): int(v) for k, v in value.items() if isinstance(v, int)}
        elif key.startswith("_") or key in mapped_keys:
            continue
        elif _is_pii_key(key):
            dropped.append(key)
        else:
            extra[key] = value
    return extra, dropped, winners


def _basis_from_selector(
    b: _Builder, src: SourceConfig, winners: dict[str, int], fields: Mapping[str, Any]
) -> None:
    """A source whose area selectors are ordered by basis (carpet first, then super built-up, ...) tells the basis even when the
    text carries no label; a label in the text always wins."""
    stated = fields.get("area_basis")
    if (
        stated in ("carpet", "built_up", "super_built_up")
        and b.row.get("area_sqft") is not None
        and b.row.get("area_kind") in (None, "unknown")
    ):
        b.row["area_kind"] = (
            stated  # the adapter read a labelled basis (e.g. "Approx. Carpet Area: 569")
        )
        return
    bases = src.options.get("area_basis_by_index") or []
    index = winners.get("area")
    if index is None or index >= len(bases) or b.row.get("area_sqft") is None:
        return
    if b.row.get("area_kind") in (None, "unknown"):
        b.row["area_kind"] = bases[index]
        b.meta.setdefault("area", {})["basis_from"] = "selector_index"


def project_listing(
    fields: Mapping[str, Any],
    kind: str,
    src: SourceConfig,
    observed_at: datetime,
    gazetteer: Gazetteer | None,
) -> Projection:
    mapping = {**{name: name for name in CANONICAL_FIELDS}, **src.field_map}
    b = _Builder(src, observed_at, gazetteer, bool(fields.get("_repaired")))
    raw: dict[str, str] = {}
    values = {name: fields[key] for name, key in mapping.items() if key in fields}
    for name, value in values.items():
        text = _clean(_text(value))
        if text:
            raw[name] = text
    steps = {"price": _price, "area": _area, "bhk": _bhk, "listed": _listed, "locality": _locality}
    for name, step in steps.items():
        if name in raw:
            step(b, values[name], raw[name]) if name == "price" else step(b, raw[name])
    if fields.get("_source") == "json-ld":
        b.issues.append(Issue("source", "embedded_fallback"))
    extra, dropped, winners = _split_fields(fields, {k for k in mapping.values()} & set(fields))
    b.issues.extend(Issue(key, "pii_key_dropped", "info") for key in dropped)
    _basis_from_selector(b, src, winners, fields)
    extra_json = _json_safe(extra)
    if len(json.dumps(extra_json)) > MAX_EXTRA_BYTES:
        extra_json = {}
        b.issues.append(Issue("extra", "extra_truncated"))
    usable = _usable(kind, b.row)
    needs_review = b.low_confidence or any(i.severity == "review" for i in b.issues)
    b.row.update(
        title=raw.get("title"),
        raw=_json_safe(raw),
        meta=_json_safe(b.meta),
        extra=extra_json,
        needs_review=needs_review,
        usable=usable,
        parser_version=PARSER_VERSION,
        issues=[{"field": i.field, "code": i.code, "severity": i.severity} for i in b.issues],
    )
    return Projection(
        _with_defaults(b.row), tuple(b.issues), usable, needs_review, winners, frozenset(raw)
    )


_COLUMNS = (
    "title",
    "price_inr",
    "price_low",
    "price_high",
    "price_basis",
    "price_per_sqft",
    "area_sqft",
    "area_kind",
    "areas",
    "bhk",
    "bhk_kind",
    "listed_date",
    "listed_granularity",
    "locality_key",
    "locality_score",
)


def _with_defaults(row: dict[str, Any]) -> dict[str, Any]:
    return {**{column: None for column in _COLUMNS}, "areas": [], **row}


def _usable(kind: str, row: dict[str, Any]) -> bool:
    measured = any(
        row.get(k) is not None
        for k in ("price_inr", "price_low", "price_per_sqft", "area_sqft", "bhk")
    )
    if kind == "listing_card" or "price_basis" in row:
        return (
            measured
            or row.get("price_basis") == "on_request"
            or row.get("bhk_kind") in ("studio", "plot")
        )
    return measured or any(
        row.get(k) is not None for k in ("locality_key", "listed_date", "bhk_kind")
    )
