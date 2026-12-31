"""Coverage report per city: the §16b.5 go/no-go input (Plan 1 Task 8).

Counts only ASKING-PRICE families (via blend_area). GujRERA, indices and statutory rates are
reported as separate layers and never make a locality "covered".
"""

from dataclasses import dataclass, field

import psycopg

from atlas_platform.blend import BlendResult, blend_area
from atlas_platform.normalise import PTYPES, PUBLISH_BASES

GATE_SHARE = 0.40  # spec §16b.5: >= 40% of ALL indexed (known) localities at range-or-better


@dataclass
class CoverageReport:
    city: str
    ptype: str = ""
    area_basis: str = ""
    localities_known: int = 0
    localities_with_data: int = 0
    tiers: dict[str, int] = field(default_factory=lambda: {"range": 0, "coming_soon": 0})
    by_locality: dict[str, BlendResult] = field(default_factory=dict)
    share_range_or_better: float = 0.0
    gate_passed: bool = False
    unmatched_entities: int = 0


def coverage(conn: psycopg.Connection, city: str, ptype: str, area_basis: str) -> CoverageReport:
    """Coverage for ONE property type on ONE known area basis (the same filter blend_area uses)."""
    rep = CoverageReport(city=city, ptype=ptype, area_basis=area_basis)
    locs = conn.execute(
        "SELECT l.id, l.name FROM area l JOIN area c ON c.id=l.parent_id "
        "WHERE l.level='locality' AND c.level='city' AND c.name=%s ORDER BY l.name",
        (city,),
    ).fetchall()
    rep.localities_known = len(locs)
    for area_id, name in locs:
        result = blend_area(conn, area_id, ptype, area_basis)  # no input -> coming_soon
        if result.families_used or result.outliers:
            rep.localities_with_data += 1
        rep.by_locality[name] = result
        rep.tiers[result.tier] += 1
    # Denominator = the KNOWN (indexed) locality set, never only covered ones (Codex 2026-11-25).
    if rep.localities_known:
        good = rep.tiers["range"]
        rep.share_range_or_better = good / rep.localities_known
    rep.gate_passed = rep.localities_known > 0 and rep.share_range_or_better >= GATE_SHARE
    return rep


def coverage_all(conn: psycopg.Connection, city: str) -> dict[tuple[str, str], CoverageReport]:
    """Coverage for every (ptype, area_basis) combination, including the unspecified-basis bucket; judged per combination."""
    return {(p, b): coverage(conn, city, p, b) for p in PTYPES for b in PUBLISH_BASES}


def freshest_observed(conn: psycopg.Connection, source_id: str):
    """Latest TRUE observation date for a source; acquired-only (undated) batches never count.

    Any "updated", freshness or trend claim must come from here, never from file receipt dates.
    """
    row = conn.execute(
        "SELECT max(as_of) FROM import_ledger WHERE source_id=%s AND outcome='committed' "
        "AND date_basis='source_observed'",
        (source_id,),
    ).fetchone()
    return row[0]


def context_price_rows(conn: psycopg.Connection) -> dict[str, int]:
    """Observations retained but excluded from asking-price consumers, by role (reported apart)."""
    return dict(
        conn.execute(
            "SELECT price_role::text, count(*) FROM observation WHERE price_role <> 'asking' "
            "GROUP BY 1"
        ).fetchall()
    )
