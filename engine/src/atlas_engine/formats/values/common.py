"""Shared pieces for the value normalisers. Every normaliser is total and bounded."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, localcontext

MAX_INPUT = 256
MAX_DIGITS = 15
# Confidence is a small ladder, not a probability.
EXPLICIT, LIKELY, INFERRED, SUSPECT = 1.0, 0.9, 0.6, 0.3


def digits_to_ascii(text: str) -> str:
    """Map every Unicode decimal digit (Gujarati, Devanagari, Arabic-Indic, Persian, Bengali, ...) to ASCII."""
    if text.isascii():
        return text
    return "".join(
        str(unicodedata.decimal(c)) if not c.isascii() and c.isdecimal() else c for c in text
    )


def clip(value: object) -> tuple[str, tuple[str, ...]]:
    """Coerce to text and cap the length so hostile input cannot cost much."""
    text = value if isinstance(value, str) else ("" if value is None else str(value))
    if len(text) > MAX_INPUT:
        return text[:MAX_INPUT], ("input_truncated",)
    return text, ()


def to_decimal(number_text: str) -> Decimal | None:
    """Decimal from a digit string with optional commas; None if too long or malformed."""
    cleaned = number_text.replace(",", "").strip(".")
    if not re.fullmatch(r"\d+(?:\.\d*)?|\.\d+", cleaned):  # no exponents, signs, NaN or Infinity
        return None
    integer_part = cleaned.split(".")[0]
    if not cleaned or len(integer_part) > MAX_DIGITS:
        return None
    try:
        with localcontext() as context:
            context.prec = 60
            return Decimal(cleaned)
    except ArithmeticError:
        return None


@dataclass(frozen=True)
class Value:
    raw: str
    value: Decimal | str | None
    unit: str | None
    confidence: float
    notes: tuple[str, ...]
    ok: bool
