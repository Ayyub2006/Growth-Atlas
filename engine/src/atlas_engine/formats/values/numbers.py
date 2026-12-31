"""Plain numbers: Indian (1,25,00,000) and western (1,250,500) grouping, any digit script."""

from __future__ import annotations

import re

from atlas_engine.formats.values.common import EXPLICIT, Value, clip, digits_to_ascii, to_decimal

__all__ = ["digits_to_ascii", "parse_number"]

PLAIN = re.compile(r"^\d+(?:\.\d+)?$")
INDIAN = re.compile(r"^\d{1,3}(?:,\d{2})*,\d{3}(?:\.\d+)?$")
WESTERN = re.compile(r"^\d{1,3}(?:,\d{3})+(?:\.\d+)?$")


def parse_number(text: str) -> Value:
    try:
        return _parse(text)
    except Exception:  # noqa: BLE001 - a normaliser must never raise
        return Value(str(text)[:64], None, None, 0.0, ("unexpected_error",), False)


def _parse(text: str) -> Value:
    clipped, notes = clip(text)
    candidate = digits_to_ascii(clipped).strip()
    if not candidate or not any(c.isdigit() for c in candidate):
        return Value(clipped, None, None, 0.0, (*notes, "no_number"), False)
    if not (PLAIN.match(candidate) or INDIAN.match(candidate) or WESTERN.match(candidate)):
        return Value(clipped, None, None, 0.0, (*notes, "bad_number_format"), False)
    value = to_decimal(candidate)
    if value is None:
        return Value(clipped, None, None, 0.0, (*notes, "number_too_long"), False)
    return Value(clipped, value, None, EXPLICIT, notes, True)
