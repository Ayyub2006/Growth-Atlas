"""Indian price strings: lakh/crore, ranges, per-sq-ft rates, 'price on request'.

Rules (decided with Fable): a bare small number is never a total; a range never becomes a
midpoint; a per-unit rate is converted to per sq ft; implausible values keep their number but
drop to confidence 0.3 so projection flags them for review.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from decimal import Decimal, localcontext
from typing import Literal

from atlas_engine.formats.values.common import (
    EXPLICIT,
    INFERRED,
    LIKELY,
    SUSPECT,
    clip,
    digits_to_ascii,
    to_decimal,
)
from atlas_engine.formats.values.units import AREA_UNIT, SQFT_PER_UNIT, canonical_unit

Basis = Literal["total", "per_sqft", "on_request", "unknown"]

MULTIPLIERS = {
    "lakh": Decimal(100000),
    "lakhs": Decimal(100000),
    "lac": Decimal(100000),
    "lacs": Decimal(100000),
    "lk": Decimal(100000),
    "lks": Decimal(100000),
    "l": Decimal(100000),
    "લાખ": Decimal(100000),
    "लाख": Decimal(100000),
    "crore": Decimal(10000000),
    "crores": Decimal(10000000),
    "cr": Decimal(10000000),
    "crs": Decimal(10000000),
    "કરોડ": Decimal(10000000),
    "करोड़": Decimal(10000000),
    "करोड": Decimal(10000000),
    "rupee": Decimal(1),  # plain rupee amounts (rent pages): used only as a source default unit
    "thousand": Decimal(1000),
    "k": Decimal(1000),
    "હજાર": Decimal(1000),
    "हजार": Decimal(1000),
    "हज़ार": Decimal(1000),
}
UNIT_WORDS = r"lakhs?|lacs?|lks?|crores?|crs?|thousand|k|l|લાખ|કરોડ|હજાર|लाख|करोड़|करोड|हजार|हज़ार"
LETTER = r"A-Za-z઀-૿ऀ-ॿ"
CURRENCY = re.compile(r"₹|\brs\b\.?|\binr\b|\brupees?\b|/-")
ON_REQUEST = re.compile(
    r"\b(?:price\s+)?on\s+(?:request|application)\b|\bcall\s+for\s+price\b|\bask\s+for\s+price\b"
    r"|\bpoa\b|\bcontact\s+for\s+price\b"
)
AMOUNT = re.compile(rf"(?P<num>\d[\d,]*(?:\.\d+)?)\s*(?P<unit>{UNIT_WORDS})?(?![{LETTER}])")
PER_UNIT = re.compile(rf"(?:/|\bper\b|\bp\.)\s*(?P<unit>{AREA_UNIT})|\bpsf\b")
RANGE_JOINER = re.compile(r"^\s*(?:-|–|—|to|and)\s*$")
LOWER_BOUND = re.compile(r"\b(?:onwards?|starting|starts?|from|above|upwards?)\b")
INDIAN_GROUPING = re.compile(r"\d{1,3}(?:,\d{2})+,\d{3}")

TOTAL_RANGE = (Decimal(100000), Decimal(5000000000))
PER_SQFT_RANGE = (Decimal(200), Decimal(200000))
RENT_RANGE = (
    Decimal(500),
    Decimal(1000000),
)  # monthly rent in rupees; rent sources declare default_unit=rupee


@dataclass(frozen=True)
class Price:
    raw: str
    ok: bool
    basis: Basis
    total_inr: Decimal | None = None
    low: Decimal | None = None
    high: Decimal | None = None
    per_sqft_inr: Decimal | None = None
    per_unit: str | None = None
    confidence: float = 0.0
    notes: tuple[str, ...] = ()


PRICE_FIELDS = ("total_inr", "low", "high", "per_sqft_inr")


def _nullify_zero(price: Price) -> Price:
    """A source zero is not a price: NULL it and flag `source_zero`."""
    zeros = [f for f in PRICE_FIELDS if getattr(price, f) is not None and getattr(price, f) == 0]
    if not zeros:
        return price
    kept = any(getattr(price, f) is not None for f in PRICE_FIELDS if f not in zeros)
    notes = tuple(n for n in price.notes if n != "implausible_total")
    return replace(
        price,
        **dict.fromkeys(zeros),
        ok=price.ok and kept,
        confidence=price.confidence if kept else min(price.confidence, SUSPECT),
        notes=(*notes, "source_zero"),
    )


def parse_price(text: object, *, default_unit: str | None = None) -> Price:
    try:
        price = _nullify_zero(_parse(text, default_unit))
        return _rent_checked(price) if default_unit == "rupee" else price
    except Exception:  # noqa: BLE001 - a normaliser must never raise
        return Price(str(text)[:64], False, "unknown", notes=("unexpected_error",))


def _rent_checked(price: Price) -> Price:
    """The sale-price range flags every monthly rent and passes absurd ones: re-judge totals and ranges against the rent range."""
    values = [v for v in (price.total_inr, price.low, price.high) if v is not None]
    if not values:
        return price
    notes = tuple(n for n in price.notes if n != "implausible_total")
    if all(RENT_RANGE[0] <= v <= RENT_RANGE[1] for v in values):
        return replace(
            price,
            confidence=EXPLICIT if CURRENCY.search(price.raw.lower()) else LIKELY,
            notes=notes,
        )
    return replace(
        price, confidence=min(price.confidence, SUSPECT), notes=(*notes, "implausible_total")
    )


def _fail(raw: str, *notes: str) -> Price:
    return Price(raw, False, "unknown", notes=notes)


def _parse(text: object, default_unit: str | None) -> Price:
    raw, notes = clip(text)
    if not raw.strip():
        return _fail(raw, *notes, "missing", "no_number")
    lowered = digits_to_ascii(raw).lower()
    if "[redacted:" in lowered:
        return _fail(raw, *notes, "redacted_value")
    if ON_REQUEST.search(lowered) and not re.search(r"\d", lowered):
        return Price(raw, True, "on_request", confidence=EXPLICIT, notes=notes)
    has_currency = bool(CURRENCY.search(lowered))
    cleaned = CURRENCY.sub(" ", lowered)
    amounts = list(AMOUNT.finditer(cleaned))
    if not amounts:
        return _fail(raw, *notes, "no_number")
    if re.fullmatch(
        r"[\s0.,]*0[\s0.,]*", cleaned
    ):  # a bare zero in any unit is still a source zero
        return Price(raw, False, "unknown", confidence=SUSPECT, notes=(*notes, "source_zero"))
    per_unit = PER_UNIT.search(cleaned)
    if per_unit:
        rate = _rate_amount(amounts, per_unit, cleaned)
        if rate is not None:
            return _with_rate(
                raw, amounts, rate, per_unit, cleaned, has_currency, default_unit, notes
            )
    return _total_price(raw, amounts, cleaned, has_currency, default_unit, notes)


def _rate_amount(amounts: list[re.Match], per_unit: re.Match, cleaned: str) -> re.Match | None:
    """The amount written directly before a per-unit marker (only whitespace between them)."""
    for amount in reversed(amounts):
        if (
            amount.end() <= per_unit.start()
            and not cleaned[amount.end() : per_unit.start()].strip()
        ):
            return amount
    return None


def _total_price(raw, amounts, cleaned, has_currency, default_unit, notes) -> Price:
    if len(amounts) >= 2 and RANGE_JOINER.match(cleaned[amounts[0].end() : amounts[1].start()]):
        return _range(raw, amounts[0], amounts[1], has_currency, default_unit, notes)
    chosen = next((a for a in amounts if a.group("unit")), amounts[0])
    return _single(raw, chosen, cleaned, has_currency, default_unit, notes)


def _with_rate(raw, amounts, rate, per_unit, cleaned, has_currency, default_unit, notes) -> Price:
    """A per-unit marker binds to the amount beside it; any other amount is the total."""
    rate_price = _per_unit(raw, rate, per_unit, has_currency, notes)
    others = [a for a in amounts if a is not rate]
    if not others or not rate_price.ok:
        return rate_price
    total = _total_price(raw, others, cleaned, has_currency, default_unit, notes)
    if not total.ok:
        return rate_price
    return replace(
        total,
        per_sqft_inr=rate_price.per_sqft_inr,
        per_unit=rate_price.per_unit,
        notes=(*total.notes, "rate_also_present"),
    )


def _scaled(match: re.Match, fallback_unit: str | None) -> tuple[Decimal | None, Decimal | None]:
    number = to_decimal(match.group("num"))
    unit = match.group("unit") or fallback_unit
    return number, (MULTIPLIERS.get(unit) if unit else None)


def _times(number: Decimal, multiplier: Decimal) -> Decimal:
    with localcontext() as context:
        context.prec = 60
        return number * multiplier


def _plausible(
    value: Decimal, bounds: tuple[Decimal, Decimal], label: str
) -> tuple[float, tuple[str, ...]]:
    low, high = bounds
    return (EXPLICIT, ()) if low <= value <= high else (SUSPECT, (f"implausible_{label}",))


def _single(raw, match, cleaned, has_currency, default_unit, notes) -> Price:
    number, multiplier = _scaled(match, None)
    if number is None:
        return _fail(raw, *notes, "number_too_long")
    lower_bound = ("lower_bound",) if LOWER_BOUND.search(cleaned) else ()
    if multiplier is not None:
        confidence = EXPLICIT if has_currency else LIKELY
        return _total(raw, _times(number, multiplier), confidence, (*notes, *lower_bound))
    if default_unit and default_unit in MULTIPLIERS:
        total = _times(number, MULTIPLIERS[default_unit])
        return _total(raw, total, INFERRED, (*notes, *lower_bound, "default_unit"))
    if number >= TOTAL_RANGE[0] and (has_currency or INDIAN_GROUPING.search(match.group("num"))):
        return _total(raw, number, LIKELY if has_currency else INFERRED, (*notes, *lower_bound))
    return _fail(raw, *notes, "unit_missing")


def numeric_price(raw: str, value: Decimal) -> Price:
    """A price that arrived as a JSON number: rupees, at inferred confidence."""
    return _nullify_zero(_total(raw, value, INFERRED, ("numeric_input",)))


def _total(raw: str, total: Decimal, confidence: float, notes: tuple[str, ...]) -> Price:
    plausibility, flags = _plausible(total, TOTAL_RANGE, "total")
    return Price(
        raw,
        True,
        "total",
        total_inr=total,
        confidence=min(confidence, plausibility),
        notes=(*notes, *flags),
    )


def _range(raw, first, second, has_currency, default_unit, notes) -> Price:
    n1, m1 = _scaled(first, second.group("unit"))
    n2, m2 = _scaled(second, first.group("unit"))
    if default_unit and (m1 is None or m2 is None) and default_unit in MULTIPLIERS:
        m1 = m1 or MULTIPLIERS[default_unit]
        m2 = m2 or MULTIPLIERS[default_unit]
        notes = (*notes, "default_unit")
    if n1 is None or n2 is None or m1 is None or m2 is None:
        return _fail(raw, *notes, "unit_missing")
    low, high = sorted((_times(n1, m1), _times(n2, m2)))
    confidence = EXPLICIT if has_currency else LIKELY
    flags = tuple(f for v in (low, high) for f in _plausible(v, TOTAL_RANGE, "total")[1])
    if flags:
        confidence = SUSPECT
    return Price(
        raw, True, "total", low=low, high=high, confidence=confidence, notes=(*notes, *flags)
    )


def _per_unit(raw, amount, per_unit, has_currency, notes) -> Price:
    number, multiplier = _scaled(amount, None)
    if number is None:
        return _fail(raw, *notes, "number_too_long")
    unit = "sqft" if per_unit.group("unit") is None else canonical_unit(per_unit.group("unit"))
    factor = SQFT_PER_UNIT.get(unit or "")
    if factor is None:
        return _fail(raw, *notes, "unsupported_rate_unit")
    value = _times(number, multiplier) if multiplier else number
    with localcontext() as context:
        context.prec = 60
        per_sqft = value / factor
    plausibility, flags = _plausible(per_sqft, PER_SQFT_RANGE, "per_sqft")
    confidence = min(
        EXPLICIT if has_currency or per_unit.group(0) == "psf" else LIKELY, plausibility
    )
    return Price(
        raw,
        True,
        "per_sqft",
        per_sqft_inr=per_sqft,
        per_unit=unit,
        confidence=confidence,
        notes=(*notes, *flags),
    )
