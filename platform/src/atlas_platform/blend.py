"""Blend inputs and the robust estimator (spec §16b.3, §16f), revised 2026-11-25 (Nash): RANGES ONLY.

Only asking-price inputs are blended. GujRERA bounds, index series and statutory rates are separate
layers and never enter here. Atlas never publishes one price: wherever at least one usable price exists
the answer is a range, "unknown" only when there is none. The default range is the observed minimum minus
BAND through the observed maximum plus BAND (BAND = 15%), so one price of 2,000 gives 1,700 to 2,300.
Outlying families are left out of the min/max (the robust estimator still guards it: no family exceeds
40% weight, no outlier sets the result) and flagged. Prices with no stated area basis form their own
bucket and are never pooled with a stated basis. `figure` is never produced. No noise is ever added.
"""

from dataclasses import dataclass, field
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal
from statistics import median
from typing import Literal

import psycopg

from atlas_platform.normalise import PTYPES, PUBLISH_BASES, canonical_ptype

WEIGHT_CAP = Decimal("0.40")
MAD_SCALE = Decimal("1.4826")
SCALE_FLOOR = Decimal("0.05")
OUTLIER_K = Decimal(3)
WIDE_SPREAD = Decimal(
    6
)  # high/low beyond this is flagged as widely divergent (a label, never a gate). 6x: ordinary same-locality spreads (about 3-5x) are not flagged
FIGURE_STEP = Decimal(50)
RANGE_STEP = Decimal(100)
BAND = Decimal("0.15")  # default window: observed min - 15% .. observed max + 15% (Nash 2026-11-25)


@dataclass(frozen=True)
class FamilyInput:
    family: str
    value: Decimal  # the family's median: the robust centre and the outlier test use this
    weight: Decimal
    lo: Decimal | None = (
        None  # the family's observed span (true min and max): the range edges use these; default = value
    )
    hi: Decimal | None = None

    @property
    def low_edge(self) -> Decimal:
        return self.value if self.lo is None else self.lo

    @property
    def high_edge(self) -> Decimal:
        return self.value if self.hi is None else self.hi


@dataclass(frozen=True)
class BlendResult:
    tier: Literal["range", "coming_soon"]  # "figure" retired: Atlas never publishes a single price
    figure: Decimal | None = None
    low: Decimal | None = None
    high: Decimal | None = None
    outliers: list[str] = field(default_factory=list)
    insufficient_consensus: bool = False
    families_used: int = 0
    clamped_mean: Decimal | None = None
    used_families: list[str] = field(default_factory=list)  # families inside the figure/range


def _round(value: Decimal, step: Decimal) -> Decimal:
    return (value / step).quantize(Decimal(1), rounding=ROUND_HALF_UP) * step


def _capped_weights(weights: list[Decimal]) -> list[Decimal]:
    """Normalise to 1, then cap each at WEIGHT_CAP and redistribute the excess proportionally."""
    total = sum(weights)
    w = [x / total for x in weights]
    if len(w) * WEIGHT_CAP < 1:
        return w  # cap infeasible (fewer than 3 families); such sets never publish a figure
    capped: set[int] = set()
    while True:
        over = [i for i, x in enumerate(w) if x > WEIGHT_CAP and i not in capped]
        if not over:
            return w
        for i in over:
            capped.add(i)
            w[i] = WEIGHT_CAP
        free = [i for i in range(len(w)) if i not in capped]
        rest = 1 - WEIGHT_CAP * len(capped)
        free_total = sum(w[i] for i in free)
        for i in free:
            w[i] = w[i] / free_total * rest


def _weighted_mean(inputs: list[FamilyInput], values: list[Decimal]) -> Decimal:
    weights = _capped_weights([i.weight for i in inputs])
    return sum(v * w for v, w in zip(values, weights, strict=True))


def _range(low: Decimal, high: Decimal) -> tuple[Decimal, Decimal]:
    """Round outward to RANGE_STEP (the range never shrinks below min-15% .. max+15%) and never return a point."""
    lo = max(
        (low / RANGE_STEP).to_integral_value(rounding=ROUND_FLOOR) * RANGE_STEP, RANGE_STEP
    )  # never 0: lens divides by it
    hi = (high / RANGE_STEP).to_integral_value(rounding=ROUND_CEILING) * RANGE_STEP
    return lo, max(hi, lo + RANGE_STEP)


def blend(inputs: list[FamilyInput]) -> BlendResult:
    """Robust weighted blend (one input per family): a range whenever any price exists, none otherwise."""
    if not inputs:
        return BlendResult(tier="coming_soon", families_used=0)
    inputs = sorted(inputs, key=lambda i: i.family)
    if len(inputs) == 1:
        one = inputs[0]
        lo, hi = _range(one.low_edge * (1 - BAND), one.high_edge * (1 + BAND))
        # a wide spread inside ONE family is still a range; it is only flagged (never turned into "unknown")
        wide = one.high_edge / one.low_edge > WIDE_SPREAD
        return BlendResult(
            "range",
            low=lo,
            high=hi,
            insufficient_consensus=wide,
            families_used=1,
            used_families=[one.family],
        )
    values = [i.value for i in inputs]
    m = Decimal(median(values))
    mad = Decimal(median([abs(v - m) for v in values]))
    s = max(MAD_SCALE * mad, MAD_SCALE * SCALE_FLOOR * m)
    lo_b, hi_b = m - OUTLIER_K * s, m + OUTLIER_K * s
    clamped = [min(max(v, lo_b), hi_b) for v in values]
    outliers = [i.family for i in inputs if abs(i.value - m) > OUTLIER_K * s]
    agreeing = [i for i in inputs if i.family not in outliers]
    clamped_mean = _weighted_mean(inputs, clamped)
    if len(agreeing) < 2:  # they cannot agree: span all of them, flagged
        lo, hi = _range(
            min(i.low_edge for i in inputs) * (1 - BAND),
            max(i.high_edge for i in inputs) * (1 + BAND),
        )
        return BlendResult(
            "range", low=lo, high=hi, outliers=outliers, insufficient_consensus=True,
            families_used=len(agreeing), clamped_mean=clamped_mean, used_families=[i.family for i in inputs],
        )  # fmt: skip
    span_lo, span_hi = min(i.low_edge for i in agreeing), max(i.high_edge for i in agreeing)
    flag = (
        bool(outliers) or span_hi / span_lo > WIDE_SPREAD
    )  # e.g. 5k vs 50k per sqft: shown, but flagged as widely divergent
    lo, hi = _range(span_lo * (1 - BAND), span_hi * (1 + BAND))
    return BlendResult(
        "range", low=lo, high=hi, outliers=outliers, insufficient_consensus=flag,
        families_used=len(agreeing), clamped_mean=clamped_mean, used_families=[i.family for i in agreeing],
    )  # fmt: skip


# Input sanity, NOT a publication gate: a listing is dropped only when it is not a price at all (zero or negative) or is above a ceiling
# no real asking price reaches (a unit error such as an acre read as a sqft, e.g. 27.5 million per sqft). There is NO low floor: genuine
# cheap plots (about 400 per sqft) must still get a range. Unusual-but-usable values are shown in the range and flagged when the spread is wide.
MAX_PLAUSIBLE_PER_SQFT = Decimal(1_000_000)


def reduce_family(rows: list[tuple[str, Decimal]]) -> dict[str, Decimal]:
    """One figure per origin family: the median of that family's ₹/sqft observations."""
    by_family: dict[str, list[Decimal]] = {}
    for family, value in rows:
        by_family.setdefault(family, []).append(value)
    return {f: Decimal(median(v)) for f, v in by_family.items()}


def family_span(values: list[Decimal]) -> tuple[Decimal, Decimal]:
    """The family's observed span of listing prices: its true minimum and maximum (Nash). Nothing is removed by rank or ratio;
    a genuinely wide spread is FLAGGED (see blend) and shown as a wide range. Only non-prices and unit errors never get here."""
    v = sorted(values)
    return v[0], v[-1]


_BLEND_SQL = (
    "SELECT e.source_id, effective_family(s.origin_family, s.independence), e.id, o.as_of, "
    "o.fields->>'price', "
    "o.fields->>'area', o.fields->>'locality_norm', e.area_id, il.date_basis, "
    "o.fields->>'ptype', o.fields->>'title', o.fields->>'area_basis' FROM entity e "
    "JOIN source_registry s ON s.id=e.source_id AND s.enabled "
    "AND s.measure_type='asking_price' "
    "JOIN LATERAL (SELECT as_of, fields, price_role, batch_id FROM observation "
    "  WHERE entity_id=e.id ORDER BY as_of DESC, id DESC LIMIT 1) o ON true "
    "JOIN import_ledger il ON il.batch_id=o.batch_id "
    "WHERE {scope} o.fields->>'price' IS NOT NULL AND o.fields->>'area' IS NOT NULL "
    # Typed role (migration 0008): auction reserves are context, never asking prices.
    "AND o.price_role = 'asking' "
    "ORDER BY e.id"
)
_AREA_SQL = _BLEND_SQL.format(scope="e.area_id = %(area_id)s AND")


def blend_inputs(conn: psycopg.Connection, area_id: int | None = None) -> list[dict]:
    """Latest priced observation per entity from enabled ASKING-PRICE sources only.

    Scoped to one area in SQL (index entity_area_source_idx), so a page never scans the national
    catalogue. area_id=None is for admin-wide reports only. Supply sources (GujRERA), index series
    and statutory rates never appear here (spec 16e: measures are never mixed).
    """
    if area_id is None:
        rows = conn.execute(_BLEND_SQL.format(scope="")).fetchall()
    else:
        rows = conn.execute(_AREA_SQL, {"area_id": area_id}).fetchall()
    return [
        {
            "source_id": r[0],
            "origin_family": r[1],
            "entity_id": r[2],
            "as_of": r[3],
            "price": r[4],
            "area_sqft": r[5],
            "locality_norm": r[6],
            "area_id": r[7],
            "date_basis": r[8],  # 'acquired_only' levels never drive an "updated" date
            "ptype": canonical_ptype(r[9], r[10]),  # flat | house | plot | None (unreliable)
            "area_basis": r[11] or "unknown",
        }
        for r in rows
    ]


blend_inputs.sql = _AREA_SQL  # type: ignore[attr-defined]  # for EXPLAIN tests


def matching(inputs: list[dict], ptype: str, area_basis: str) -> list[dict]:
    """Inputs of ONE property type on ONE area basis (spec 7.2). The "unknown" basis is its own bucket:
    an input matches only the basis it carries, so unlabelled and labelled prices are never pooled.
    """
    if ptype not in PTYPES:
        raise ValueError(f"ptype must be one of {PTYPES}, got {ptype!r}")
    if area_basis not in PUBLISH_BASES:
        raise ValueError(f"area_basis must be one of {PUBLISH_BASES}, got {area_basis!r}")
    return [i for i in inputs if i["ptype"] == ptype and i["area_basis"] == area_basis]


def blend_inputs_result(inputs: list[dict], ptype: str, area_basis: str) -> BlendResult:
    """Per-family median of the matching inputs' asking Rs/sqft, then blend()."""
    by_family: dict[str, list[Decimal]] = {}
    for r in matching(inputs, ptype, area_basis):
        area = Decimal(r["area_sqft"])
        if area > 0:
            per_sqft = Decimal(r["price"]) / area
            if 0 < per_sqft <= MAX_PLAUSIBLE_PER_SQFT:
                by_family.setdefault(r["origin_family"], []).append(per_sqft)
    out = []
    for f, vals in by_family.items():
        lo, hi = family_span(vals)
        out.append(FamilyInput(f, Decimal(median(vals)), Decimal(1), lo, hi))
    return blend(out)


def blend_area(conn: psycopg.Connection, area_id: int, ptype: str, area_basis: str) -> BlendResult:
    """Blend asking Rs/sqft for one area, one property type and one known area basis."""
    return blend_inputs_result(blend_inputs(conn, area_id=area_id), ptype, area_basis)
