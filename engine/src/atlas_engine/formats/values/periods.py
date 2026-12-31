"""Reporting periods: Q1.2026-27, Mar-2025, FY2024-25, 2025-03-31 -> ISO start/end, a clean label and `provisional`.

Indian financial year runs April to March. A quarter written with FY or a year range is a financial quarter;
`Q1 2026` is ambiguous and is read as a calendar quarter with a flag.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date

from atlas_engine.formats.values.common import EXPLICIT, INFERRED, clip, digits_to_ascii

MIN_YEAR, FUTURE_YEARS = 2000, 15
MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}
# Only real month words count: abbreviations, full names and "sept"; "decade" is not December.
MONTH_WORDS = {
    **MONTHS,
    **{m.lower(): i for i, m in enumerate(calendar.month_name) if m},
    "sept": 9,
}
PROVISIONAL = re.compile(
    r"(?:\(\s*(?:p|pe|prov|provisional|re|be|ae)\s*\)|\b(?:provisional|prov|pe|re|be|ae|p)\b\.?)\s*$"
)
FY_QUARTER = re.compile(r"^q([1-4])[\s.\-_]*(?:fy)?[\s.\-_]*(\d{4}\s*-\s*\d{2,4}|\d{2,4})$")
FY = re.compile(r"^(?:fy)?\s*(\d{4})\s*-\s*(\d{2,4})$|^fy\s*(\d{2,4})$")
QUARTER_RANGE = re.compile(r"^([a-z]{3,9})\s*-\s*([a-z]{3,9})\s+(\d{4})$")
MONTH_YEAR = re.compile(r"^([a-z]{3,9})[\s\-/.,]*(\d{4}|\d{2})$")
ISO_MONTH = re.compile(r"^(\d{4})-(\d{2})$")
ISO_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
DMY = re.compile(r"^(\d{1,2})[/.](\d{1,2})[/.](\d{4})$")
YEAR = re.compile(r"^(\d{4})$")
QUARTER_STARTS = {1: 4, 2: 7, 3: 10, 4: 1}  # financial quarter -> first month


@dataclass(frozen=True)
class Period:
    raw: str
    ok: bool
    kind: str | None = None
    label: str | None = None
    start: date | None = None
    end: date | None = None
    provisional: bool = False
    confidence: float = 0.0
    notes: tuple[str, ...] = ()


def _month_end(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


def _year(text: str) -> int:
    return int(text) if len(text) == 4 else 2000 + int(text)


def parse_period(value: object, today: date | None = None) -> Period:
    try:
        return _parse(value, today or date.today())
    except Exception:  # noqa: BLE001 - a normaliser must never raise
        return Period(str(value)[:64], False, notes=("unexpected_error",))


def _parse(value: object, today: date) -> Period:
    raw, notes = clip(value)
    text = digits_to_ascii(raw).casefold().strip()
    if not text:
        return Period(raw, False, notes=("missing", *notes))
    marker = PROVISIONAL.search(text)
    provisional = bool(marker)
    if marker:
        text = text[: marker.start()].strip()
    result = _match(text, today)
    if result is None:
        return Period(raw, False, notes=("unparsed", *notes))
    kind, label, start, end, extra, confidence = result
    if not (MIN_YEAR <= start.year <= today.year + FUTURE_YEARS):
        return Period(raw, False, notes=("year_out_of_range", *notes))
    return Period(raw, True, kind, label, start, end, provisional, confidence, (*extra, *notes))


def _fy_bounds(start_year: int) -> tuple[date, date]:
    return date(start_year, 4, 1), date(start_year + 1, 3, 31)


def _fy_year(first: str, second: str | None) -> int | None:
    """Starting calendar year of a financial year written as 2024-25, 2024-2025 or FY25."""
    if second is None:
        return _year(first) - 1
    start = int(first)
    end = int(second) if len(second) == 4 else (start // 100) * 100 + int(second)
    return start if end == start + 1 else None


def _match(text: str, today: date):
    if m := FY_QUARTER.match(text):
        q, tail = int(m.group(1)), re.sub(r"\s+", "", m.group(2))
        parts = tail.split("-")
        fy_start = _fy_year(parts[0], parts[1] if len(parts) > 1 else None)
        has_fy = "fy" in text or len(parts) > 1
        if fy_start is None:
            return None
        if not has_fy:  # Q1 2026: calendar or financial?
            year = int(parts[0]) if len(parts[0]) == 4 else _year(parts[0])
            first = (q - 1) * 3 + 1
            return (
                "quarter",
                f"{year}-Q{q}",
                date(year, first, 1),
                _month_end(year, first + 2),
                ("calendar_or_fy_ambiguous",),
                INFERRED,
            )
        month = QUARTER_STARTS[q]
        year = fy_start + (1 if q == 4 else 0)
        return (
            "fy_quarter",
            f"Q{q}.{fy_start}-{(fy_start + 1) % 100:02d}",
            date(year, month, 1),
            _month_end(year, month + 2),
            (),
            EXPLICIT,
        )
    if m := QUARTER_RANGE.match(text):
        a, b, year = MONTH_WORDS.get(m.group(1)), MONTH_WORDS.get(m.group(2)), int(m.group(3))
        if a and b and b == a + 2 and a % 3 == 1:
            return (
                "quarter",
                f"{year}-Q{(a - 1) // 3 + 1}",
                date(year, a, 1),
                _month_end(year, b),
                (),
                EXPLICIT,
            )
        return None
    if m := ISO_DATE.match(text):
        d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        return "date", d.isoformat(), d, d, (), EXPLICIT
    if m := DMY.match(text):
        d = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        return "date", d.isoformat(), d, d, (), EXPLICIT
    if m := ISO_MONTH.match(text):
        a, b = int(m.group(1)), int(m.group(2))
        if b == (a + 1) % 100:
            start, end = _fy_bounds(a)
            return (
                "fy",
                f"FY{a}-{b:02d}",
                start,
                end,
                ("fy_or_month_ambiguous",) if b <= 12 else (),
                EXPLICIT,
            )
        if 1 <= b <= 12:
            return "month", f"{a}-{b:02d}", date(a, b, 1), _month_end(a, b), (), EXPLICIT
        return None
    if m := FY.match(text):
        first, second, single = m.group(1), m.group(2), m.group(3)
        fy_start = _fy_year(first or single, second if first else None)
        if fy_start is None:
            return None
        start, end = _fy_bounds(fy_start)
        return "fy", f"FY{fy_start}-{(fy_start + 1) % 100:02d}", start, end, (), EXPLICIT
    if m := MONTH_YEAR.match(text):
        month = MONTH_WORDS.get(m.group(1))
        if month:
            year = _year(m.group(2))
            return (
                "month",
                f"{year}-{month:02d}",
                date(year, month, 1),
                _month_end(year, month),
                (),
                EXPLICIT,
            )
        return None
    if YEAR.match(text):
        year = int(text)
        return "year", str(year), date(year, 1, 1), date(year, 12, 31), (), EXPLICIT
    return None
