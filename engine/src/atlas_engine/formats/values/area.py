"""Area mentions to square feet, keeping carpet/built-up/super built-up/plot kinds apart."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from decimal import Decimal, localcontext
from typing import Literal

from atlas_engine.formats.values.common import (
    EXPLICIT,
    INFERRED,
    SUSPECT,
    clip,
    digits_to_ascii,
    to_decimal,
)
from atlas_engine.formats.values.units import AREA_UNIT, SQFT_PER_UNIT, canonical_unit

Kind = Literal["carpet", "built_up", "super_built_up", "plot", "unknown"]

NUM = r"\d[\d,]*(?:\.\d+)?"
MENTION = re.compile(
    rf"(?P<a>{NUM})\s*(?:-|–|—|to)\s*(?P<b>{NUM})\s*(?P<ru>{AREA_UNIT})"
    rf"|(?P<n>{NUM})\s*(?P<lk>lakh|lac)?\s*(?P<u>{AREA_UNIT})",
    re.IGNORECASE,
)
SUPER = re.compile(r"super\s*(?:built|area)|\bsba\b")
BUILT = re.compile(r"built[\s\-]*up|builtup|\bbua\b")
CARPET = re.compile(r"carpet")
PLOT = re.compile(r"\bplot\b|\bland\b")
KIND_WINDOW = 28
MAX_SQFT = Decimal(1000000000)


@dataclass(frozen=True)
class Area:
    raw: str
    value: Decimal | None
    unit: str
    sqft: Decimal | None
    kind: Kind
    confidence: float
    notes: tuple[str, ...] = ()


def _nullify_zero(area: Area) -> Area:
    """A source zero is not an area: no sqft, flagged `source_zero`."""
    if area.value != 0:
        return area
    notes = tuple(n for n in area.notes if n != "implausible_area")
    return replace(
        area,
        value=None,
        sqft=None,
        confidence=min(area.confidence, SUSPECT),
        notes=(*notes, "source_zero"),
    )


def parse_area(text: object, *, bigha_sqft: Decimal | None = None) -> list[Area]:
    try:
        return [_nullify_zero(a) for a in _parse(text, bigha_sqft)]
    except Exception:  # noqa: BLE001 - a normaliser must never raise
        return []


def _kind(context: str) -> Kind | None:
    lowered = context.lower()
    for pattern, kind in (
        (SUPER, "super_built_up"),
        (BUILT, "built_up"),
        (CARPET, "carpet"),
        (PLOT, "plot"),
    ):
        if pattern.search(lowered):
            return kind
    return None


def _parse(text: object, bigha_sqft: Decimal | None) -> list[Area]:
    raw, _ = clip(text)
    cleaned = digits_to_ascii(raw)
    matches = list(MENTION.finditer(cleaned))
    areas: list[Area] = []
    for index, match in enumerate(matches):
        previous_end = matches[index - 1].end() if index else 0
        next_start = matches[index + 1].start() if index + 1 < len(matches) else len(cleaned)
        after = cleaned[match.end() : min(match.end() + KIND_WINDOW, next_start)]
        before = cleaned[max(previous_end, match.start() - KIND_WINDOW) : match.start()]
        kind = _kind(after) or _kind(before) or "unknown"
        areas.extend(_mention(match, kind, bigha_sqft))
    return areas


def _mention(match: re.Match, kind: Kind, bigha_sqft: Decimal | None) -> list[Area]:
    if match.group("a"):
        unit = canonical_unit(match.group("ru"))
        return [
            _area(match.group(0), match.group(group), unit, kind, bigha_sqft, (note,))
            for group, note in (("a", "range_low"), ("b", "range_high"))
        ]
    multiplier = Decimal(100000) if match.group("lk") else Decimal(1)
    return [
        _area(
            match.group(0),
            match.group("n"),
            canonical_unit(match.group("u")),
            kind,
            bigha_sqft,
            (),
            multiplier,
        )
    ]


def _area(raw, number_text, unit, kind, bigha_sqft, notes, multiplier=Decimal(1)) -> Area:
    number = to_decimal(number_text)
    if number is None or unit is None:
        return Area(
            raw, Decimal(0), unit or "unknown", None, kind, SUSPECT, (*notes, "unparseable")
        )
    with localcontext() as context:
        context.prec = 60
        value = number * multiplier
        factor = bigha_sqft if unit == "bigha" else SQFT_PER_UNIT[unit]
        sqft = value * factor if factor is not None else None
    if sqft is None:
        return Area(raw, value, unit, None, kind, INFERRED, (*notes, "bigha_unconfigured"))
    if not (0 < sqft <= MAX_SQFT):
        return Area(raw, value, unit, sqft, kind, SUSPECT, (*notes, "implausible_area"))
    return Area(raw, value, unit, sqft, kind, EXPLICIT, notes)
