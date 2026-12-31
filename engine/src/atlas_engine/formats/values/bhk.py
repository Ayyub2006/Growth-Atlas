"""Bedroom-count strings: 3 BHK, 2.5 BHK, 1 RK, studio, plot, '2, 3 BHK'."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from atlas_engine.formats.values.common import EXPLICIT, SUSPECT, clip, digits_to_ascii, to_decimal

Kind = Literal["bhk", "rk", "studio", "plot", "unknown"]
MAX_PLAUSIBLE_ROOMS = Decimal(10)

NUMS = r"\d+(?:\.\d+)?(?:\s*[,/&]\s*\d+(?:\.\d+)?)*"
BHK = re.compile(rf"(?P<n>{NUMS})\s*(?:b\.?h\.?k\.?|bed(?:room)?s?|br)(?![a-z])")
RK = re.compile(r"(?P<n>\d+(?:\.\d+)?)\s*rk(?![a-z])")
STUDIO = re.compile(r"\bstudio\b")
PLOT = re.compile(r"\bplots?\b|\bland\b|\bfarm\s*land\b")


@dataclass(frozen=True)
class Bhk:
    raw: str
    ok: bool
    rooms: Decimal | None
    options: tuple[Decimal, ...]
    kind: Kind
    confidence: float
    notes: tuple[str, ...] = ()


def parse_bhk(text: object) -> Bhk:
    try:
        return _parse(text)
    except Exception:  # noqa: BLE001 - a normaliser must never raise
        return Bhk(str(text)[:64], False, None, (), "unknown", 0.0, ("unexpected_error",))


def _parse(text: object) -> Bhk:
    raw, notes = clip(text)
    lowered = digits_to_ascii(raw).lower()
    for pattern, kind in ((BHK, "bhk"), (RK, "rk")):
        match = pattern.search(lowered)
        if match:
            return _rooms(raw, match.group("n"), kind, notes)
    if STUDIO.search(lowered):
        return Bhk(raw, True, None, (), "studio", EXPLICIT, notes)
    if PLOT.search(lowered):
        return Bhk(raw, True, None, (), "plot", EXPLICIT, notes)
    return Bhk(raw, False, None, (), "unknown", 0.0, (*notes, "no_room_count"))


def _rooms(raw: str, numbers: str, kind: Kind, notes: tuple[str, ...]) -> Bhk:
    options = tuple(
        v for part in re.split(r"[,/&]", numbers) if (v := to_decimal(part.strip())) is not None
    )
    if not options:
        return Bhk(raw, False, None, (), "unknown", 0.0, (*notes, "no_room_count"))
    rooms = options[0] if len(options) == 1 else None
    if any(option > MAX_PLAUSIBLE_ROOMS for option in options):
        return Bhk(raw, True, rooms, options, kind, SUSPECT, (*notes, "implausible_rooms"))
    return Bhk(raw, True, rooms, options, kind, EXPLICIT, notes)
