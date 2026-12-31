"""Dates from listing text. Relative dates resolve against the OBSERVATION time (never 'today'),
partial dates keep their granularity, and no day is ever invented.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

from dateparser.date import DateDataParser

from atlas_engine.formats.values.common import EXPLICIT, LIKELY, SUSPECT, digits_to_ascii

MAX_DATE_INPUT = 64
MIN_YEAR, MAX_YEAR = 1990, 2100
MAX_RELATIVE = 1000

Granularity = Literal["day", "month", "quarter"]

MONTHS = {
    m: i
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"],
        start=1,
    )
}
MONTH_NAMES = "|".join(MONTHS)
LOCAL_UNITS = {
    "मिनट": "minute",
    "घंटे": "hour",
    "घंटा": "hour",
    "दिन": "day",
    "सप्ताह": "week",
    "हफ्ते": "week",
    "हफ़्ते": "week",
    "हफ्ता": "week",
    "महीने": "month",
    "माह": "month",
    "साल": "year",
    "वर्ष": "year",
    "મિનિટ": "minute",
    "કલાક": "hour",
    "દિવસ": "day",
    "અઠવાડિયા": "week",
    "અઠવાડિયું": "week",
    "મહિના": "month",
    "મહિનો": "month",
    "વર્ષ": "year",
    "વરસ": "year",
}
LOCAL_AGO = "પહેલાં|પહેલા|અગાઉ|पहले|पूर्व"
LOCAL_UNIT_ALT = "|".join(sorted(map(re.escape, LOCAL_UNITS), key=len, reverse=True))
RELATIVE_LOCAL = re.compile(rf"(?P<n>\d+)\s*(?P<unit>{LOCAL_UNIT_ALT})\s*(?:{LOCAL_AGO})")
LOCAL_TODAY = re.compile(r"(?<!\w)(?:आज|આજે|આજ)(?!\w)")
LOCAL_YESTERDAY = re.compile(r"(?<!\w)(?:ગઈ\s*કાલે|ગઈકાલે)(?!\w)")
UNRESOLVED_RELATIVE = re.compile(rf"\bago\b|{LOCAL_AGO}|(?<!\w)(?:कल|परसों|કાલે|આવતીકાલ)(?!\w)")
NUMERIC_DATE = re.compile(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})")
RELATIVE = re.compile(
    r"\b(?P<n>\d+|a|an|one)\s+(?P<unit>minute|hour|day|week|month|year)s?\s+ago\b"
)
QUARTER_Q = re.compile(r"\bq(?P<q>[1-4])\s*[-'’ ]?\s*(?P<y>\d{4})\b")
QUARTER_RANGE = re.compile(
    rf"\b(?P<a>{MONTH_NAMES})[a-z]*\.?\s*(?:-|–|—|to)\s*(?P<b>{MONTH_NAMES})[a-z]*\.?\s*,?\s*(?P<y>\d{{4}})\b"
)
MONTH_YEAR_NAMED = re.compile(rf"^[^\d]*?\b(?P<m>{MONTH_NAMES})[a-z]*\.?[\s,'\-]*(?P<y>\d{{4}})$")
MONTH_YEAR_NUMERIC = re.compile(r"^(?P<m>\d{1,2})[/\-.](?P<y>\d{4})$")

_PARSER = DateDataParser(
    languages=["en", "gu", "hi"],
    settings={
        "DATE_ORDER": "DMY",
        "STRICT_PARSING": True,
        "REQUIRE_PARTS": ["day", "month", "year"],
        "PREFER_LOCALE_DATE_ORDER": False,
    },
)


@dataclass(frozen=True)
class DateValue:
    raw: str
    ok: bool
    value: date | None = None
    granularity: Granularity | None = None
    confidence: float = 0.0
    notes: tuple[str, ...] = ()


def parse_date(text: object, base: datetime) -> DateValue:
    """`base` is the observation time of the page, so replays resolve 'yesterday' correctly."""
    try:
        return _parse(text, base)
    except Exception:  # noqa: BLE001 - a normaliser must never raise
        return DateValue(str(text)[:64], False, notes=("unexpected_error",))


def _parse(text: object, base: datetime) -> DateValue:
    raw = (text if isinstance(text, str) else str(text or ""))[:MAX_DATE_INPUT]
    lowered = digits_to_ascii(raw).lower().strip()
    if not lowered:
        return DateValue(raw, False, notes=("empty",))
    for attempt in (_relative, _quarter, _month_year):
        found = attempt(lowered, base)
        if found:
            return _checked(raw, *found)
    if UNRESOLVED_RELATIVE.search(lowered):
        return DateValue(raw, False, notes=("relative_unresolved",))
    return _absolute(raw, lowered)


def _checked(
    raw: str, value: date, granularity: Granularity, confidence: float, notes: tuple[str, ...]
) -> DateValue:
    if not MIN_YEAR <= value.year <= MAX_YEAR:
        return DateValue(raw, True, value, granularity, SUSPECT, (*notes, "implausible_year"))
    return DateValue(raw, True, value, granularity, confidence, notes)


def _shift_months(day: date, months: int) -> date:
    index = day.year * 12 + (day.month - 1) - months
    year, month = divmod(index, 12)
    month += 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def _relative(text: str, base: datetime):
    if re.search(r"\bjust now\b|\btoday\b", text):
        return base.date(), "day", LIKELY, ("relative",)
    if re.search(r"\byesterday\b", text):
        return base.date() - timedelta(days=1), "day", LIKELY, ("relative",)
    if LOCAL_TODAY.search(text):
        return base.date(), "day", LIKELY, ("relative",)
    if LOCAL_YESTERDAY.search(text):
        return base.date() - timedelta(days=1), "day", LIKELY, ("relative",)
    local = RELATIVE_LOCAL.search(text)
    match = local or RELATIVE.search(text)
    if not match:
        return None
    word = match.group("n")
    count = 1 if word in ("a", "an", "one") else min(int(word), MAX_RELATIVE)
    unit = LOCAL_UNITS[match.group("unit")] if local else match.group("unit")
    if unit == "month":
        return _shift_months(base.date(), count), "day", LIKELY, ("relative",)
    if unit == "year":
        return _shift_months(base.date(), count * 12), "day", LIKELY, ("relative",)
    delta = timedelta(**{f"{unit}s": count})
    return (base - delta).date(), "day", LIKELY, ("relative",)


def _quarter(text: str, base: datetime):
    match = QUARTER_Q.search(text)
    if match:
        return date(int(match["y"]), (int(match["q"]) - 1) * 3 + 1, 1), "quarter", LIKELY, ()
    match = QUARTER_RANGE.search(text)
    if match:
        start, end = MONTHS[match["a"]], MONTHS[match["b"]]
        if start in (1, 4, 7, 10) and end == start + 2:
            return date(int(match["y"]), start, 1), "quarter", LIKELY, ()
    return None


def _month_year(text: str, base: datetime):
    named = MONTH_YEAR_NAMED.match(text)
    if named:
        return date(int(named["y"]), MONTHS[named["m"]], 1), "month", LIKELY, ()
    numeric = MONTH_YEAR_NUMERIC.match(text)
    if numeric and 1 <= int(numeric["m"]) <= 12:
        return date(int(numeric["y"]), int(numeric["m"]), 1), "month", LIKELY, ()
    return None


def _absolute(raw: str, text: str) -> DateValue:
    parsed = _PARSER.get_date_data(text)
    found = parsed.date_obj if parsed else None
    if found is None:
        return DateValue(raw, False, notes=("incomplete_or_unparseable",))
    swapped = NUMERIC_DATE.fullmatch(text)
    if swapped and int(swapped[2]) > 12 and int(swapped[1]) <= 12:
        return _checked(raw, found.date(), "day", LIKELY, ("day_month_swapped",))
    return _checked(raw, found.date(), "day", EXPLICIT, ())
