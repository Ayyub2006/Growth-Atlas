"""Unit-type taxonomy: free-text inventory labels to a class (residential, commercial, plot, mixed, other)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from atlas_engine.formats.values.bhk import parse_bhk
from atlas_engine.formats.values.common import EXPLICIT, INFERRED, LIKELY, clip

# (label, class, pattern). First match per class wins; patterns are lowercase unicode-aware.
_TERMS: tuple[tuple[str, str, str], ...] = (
    (
        "flat",
        "residential",
        r"\bflats?\b|\bapartments?\b|\bbhk\b|\bstudio\b|\b\d\s*rk\b|ફ્લેટ|फ्लैट|फ्लेट",
    ),
    ("tenement", "residential", r"\btenements?\b|ટેનામેન્ટ"),
    ("bungalow", "residential", r"\bbungalows?\b|\bbungalows?\b|બંગલો|बंगला"),
    ("row_house", "residential", r"\brow\s*houses?\b|\browhouses?\b|રો\s*હાઉસ"),
    ("duplex", "residential", r"\bduplex(?:es)?\b"),
    ("penthouse", "residential", r"\bpent\s*houses?\b"),
    ("villa", "residential", r"\bvillas?\b|વિલા"),
    ("farm_house", "residential", r"\bfarm\s*houses?\b|ફાર્મ\s*હાઉસ"),
    ("shop", "commercial", r"\bshops?\b|દુકાન|दुकान"),
    ("showroom", "commercial", r"\bshowrooms?\b"),
    ("office", "commercial", r"\boffices?\b|ઓફિસ|ऑफिस|कार्यालय"),
    ("godown", "commercial", r"\bgodowns?\b|\bwarehouses?\b|ગોડાઉન|गोदाम"),
    ("shed", "commercial", r"\bsheds?\b|\bindustrial\b"),
    ("plot", "plot", r"\bplots?\b|\bland\b|પ્લોટ|प्लॉट"),
    ("parking", "other", r"\bparking\b|\bgarage\b"),
)
_COMPILED = tuple((label, cls, re.compile(pattern)) for label, cls, pattern in _TERMS)
_GENERIC_RESIDENTIAL = re.compile(r"\bresidential\b|\bhousing\b|\bhouse\b")
_GENERIC_COMMERCIAL = re.compile(r"\bcommercial\b|\bretail\b")


@dataclass(frozen=True)
class Inventory:
    raw: str
    unit_class: str
    label: str | None
    bhk: Decimal | None
    confidence: float
    notes: tuple[str, ...]
    ok: bool


def parse_inventory(value: object) -> Inventory:
    try:
        return _parse(value)
    except Exception:  # noqa: BLE001 - a normaliser must never raise
        return Inventory(str(value)[:64], "other", None, None, 0.0, ("unexpected_error",), False)


def _parse(value: object) -> Inventory:
    raw, notes = clip(value)
    text = raw.casefold().strip()
    if not text:
        return Inventory(raw, "other", None, None, 0.0, ("blank", *notes), False)
    hits = [(label, cls) for label, cls, rx in _COMPILED if rx.search(text)]
    classes = {cls for _, cls in hits if cls != "other"}
    if not classes:
        if _GENERIC_RESIDENTIAL.search(text) and not _GENERIC_COMMERCIAL.search(text):
            return Inventory(raw, "residential", None, _bhk(raw), INFERRED, notes, True)
        if _GENERIC_COMMERCIAL.search(text) and not _GENERIC_RESIDENTIAL.search(text):
            return Inventory(raw, "commercial", None, None, INFERRED, notes, True)
        if hits:  # only "other" terms such as parking
            return Inventory(raw, "other", hits[0][0], None, EXPLICIT, notes, True)
        return Inventory(raw, "other", None, None, 0.0, ("unmapped", *notes), False)
    if classes != {"plot"}:  # a generic adjective counts unless it only describes plots
        if _GENERIC_RESIDENTIAL.search(text):
            classes.add("residential")
        if _GENERIC_COMMERCIAL.search(text):
            classes.add("commercial")
    if len(classes) > 1:
        return Inventory(raw, "mixed", None, _bhk(raw), LIKELY, ("mixed_classes", *notes), True)
    label, cls = next(h for h in hits if h[1] != "other")
    return Inventory(
        raw, cls, label, _bhk(raw) if cls == "residential" else None, EXPLICIT, notes, True
    )


def _bhk(raw: str) -> Decimal | None:
    result = parse_bhk(raw)
    return result.rooms if result.ok and result.kind == "bhk" else None
