"""Fact listings and market cards built from staging (migration 0046, writes market_card_calc from 0043).

Rules (docs/platform/DATA_MODEL_PLAN_RENT_COMMERCIAL.md): one fact listing per identity (latest sighting). Tier A = a matched locality and a direct
listing link; B = a matched locality with a project link, no link or a hash identity (lower traceability); C = city-level evidence; X = excluded
with a reason (no price, starting-price role, type conflict, unsupported type, implausible value), kept and never aggregated.
A card is a range (observed min -15 percent .. max +15 percent, rounded outward: Nash's rule), needs >= MIN_N distinct listings, never mixes sale
and rent or residential and commercial; a single family gives `indicative`, two or more `corroborated`; a wide spread is flagged, never trimmed.
"""

import math
from decimal import Decimal

import psycopg

from atlas_platform import locality, name_key
from atlas_platform.areas import get_or_create_area

MIN_N = 5
TYPICAL_N = 20  # from this many listings a card also carries the typical band (p10 to p90)
BAND = 0.15
RESIDENTIAL = ("flat", "house", "plot")
COMMERCIAL = ("office", "shop", "showroom", "warehouse", "commercial_land", "other_commercial")
BASES = ("carpet", "built_up", "super_built_up")
# Implausible values are excluded (tier X, kept): sale price per sqft above 1,000,000 (unit error, as in blend.py), a sale total above its type ceiling,
# a monthly rent above 10 lakh (residential) or 50 lakh (commercial); these are unit and parse errors, not high prices. There is no low floor: wide spread is flagged, never trimmed.
# Sale total ceilings by type: above these a price is a unit or parse error, not a listing (flat 200 crore, house and commercial 500 crore, plot 1,000 crore)
MAX_SALE_TOTAL = {"flat": 2_000_000_000, "house": 5_000_000_000, "plot": 10_000_000_000}
MAX_SALE_COMMERCIAL = 5_000_000_000
MAX_RENT_MONTH = {
    "residential": 1_000_000,
    "commercial": 5_000_000,
}  # per month: 10 lakh residential, 50 lakh commercial
MAX_PER_SQFT = 1_000_000
STEP = {"total": 100, "per_sqft": 100, "per_month": 100, "per_sqft_per_month": 1}
WIDE_SPREAD = 6


def _ptype(segment: str, src: str | None) -> str | None:
    src = (src or "").lower()
    if segment == "commercial":
        if src in COMMERCIAL:
            return src
        return "commercial_land" if src == "plot" else "other_commercial"
    return src if src in RESIDENTIAL else None


def _exclusion(lt, seg, ptype, price, area, price_role, flags) -> str | None:
    if price is None or price <= 0:
        return "no_price"
    if price_role not in ("asking", "rent"):
        return f"price_role_{price_role}"  # PropTiger "starting from": never in a range; the row and its project count stay
    if "ptype_title_conflict" in flags:
        return "ptype_title_conflict"
    if ptype is None:
        return "unsupported_type"
    too_big = (
        lt == "sale"
        and price
        > (MAX_SALE_COMMERCIAL if seg == "commercial" else MAX_SALE_TOTAL.get(ptype, 5_000_000_000))
    ) or (lt == "rent" and price > MAX_RENT_MONTH[seg])
    per_sqft = lt == "sale" and area and area > 0 and price / area > MAX_PER_SQFT
    return "price_outlier" if too_big or per_sqft else None


def _bhk(raw: str | None) -> float | None:
    """Bedrooms as given (2.5 stays 2.5); outside 1..10, or not a number, is unknown."""
    try:
        v = float((raw or "").strip())
    except ValueError:
        return None
    return v if 1 <= v <= 10 and (v * 2).is_integer() else None


def build_listings(conn: psycopg.Connection) -> dict:
    """Rebuild fact.listing from every staged listing file. Idempotent."""
    ahmedabad = conn.execute(
        "SELECT id FROM area WHERE level='city' AND name='Ahmedabad'"
    ).fetchone()
    gujarat = conn.execute("SELECT id FROM area WHERE level='state' AND name='Gujarat'").fetchone()
    city_ids: dict[str, int] = {}
    area_names: dict[int, list] = {}  # city area id -> its locality areas, loaded once
    rows = conn.execute(
        "SELECT identity_key, family, listing_type, segment, ptype_src, city, locality_text, price_inr, price_unit, area_card_sqft, "
        "area_card_basis, stage_flags, identity_method, file_kind, observed_at, link_quality, price_role, bhk "
        "FROM stage.listing_row ORDER BY identity_key, observed_at, row_number"
    ).fetchall()
    latest: dict[str, tuple] = {}
    obs_rows: dict[str, int] = {}
    latest_rows: dict[str, int] = {}
    first: dict[str, object] = {}
    for r in rows:
        key = r[0]
        counter = obs_rows if r[13] == "observation" else latest_rows
        counter[key] = counter.get(key, 0) + 1
        first.setdefault(key, r[14])
        if r[13] == "latest" or key not in latest:
            latest[key] = (
                r  # the latest-file row wins; an identity seen only in observations falls back to its last sighting
            )
    out = []
    for key, r in latest.items():
        family, lt, seg, ptype_src, city, loc_text, price, unit, area, basis, flags, method = r[
            1:13
        ]
        seen, link_quality, price_role = r[14:17]
        bhk = _bhk(r[17])
        flags = list(flags or [])
        ptype = _ptype(seg, ptype_src)
        reason = _exclusion(lt, seg, ptype, price, area, price_role, flags)
        city_name = city.strip().title() if city else None
        city_id = None
        if city_name:
            if city_name not in city_ids:
                if city_name == "Ahmedabad" and ahmedabad:
                    city_ids[city_name] = ahmedabad[0]
                else:
                    city_ids[city_name] = get_or_create_area(
                        conn, "city", city_name, gujarat[0] if gujarat else None
                    )
            city_id = city_ids[city_name]
        area_id = None
        # Every city with locality areas links its listings (was Ahmedabad only until 2026-11-30, so Surat, Vadodara, Rajkot and the other Gujarat
        # cities stayed city-level: "0 of 67 areas have market ranges"). Exact name or alias first, then the shared name matcher (exact or folded
        # spelling, one candidate only); never a substring and never a "review" candidate.
        if city_id and loc_text and "city_level_locality" not in flags and "corridor_like" not in flags:
            area_id = locality._field_match(conn, city_id, loc_text)
            if area_id is None:
                if city_id not in area_names:
                    area_names[city_id] = conn.execute(
                        "SELECT id, name FROM area WHERE level='locality' AND parent_id=%s", (city_id,)
                    ).fetchall()
                hit = name_key.find_name(loc_text, area_names[city_id], lambda a: a[1])
                area_id = hit[0][0] if hit else None
        if reason:
            tier = "X"
        elif area_id:
            # provenance is separate from identity: A needs a direct listing link; a project link, no link or a hash identity is B
            tier = "A" if link_quality == "direct" and method != "content_hash" else "B"
        else:
            tier = "C"
        sightings = obs_rows.get(key) or latest_rows.get(
            key, 1
        )  # observation files hold every sighting; the latest file is a subset
        out.append(
            (key, family, lt, seg, ptype, city_name, city_id, loc_text, area_id, tier, reason, price, unit, area, basis, sightings,
             first.get(key), seen, link_quality, flags, bhk)
        )  # fmt: skip
    conn.execute("DELETE FROM fact.listing")
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO fact.listing(identity_key, family, listing_type, segment, ptype, city, city_area_id, locality_text, area_id, tier, "
            "x_reason, price_inr, price_unit, area_card_sqft, area_basis, n_sightings, first_seen, last_seen, link_quality, stage_flags, bhk) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            out,
        )
    by_tier = dict(conn.execute("SELECT tier, count(*) FROM fact.listing GROUP BY tier").fetchall())
    return {"listings": len(out), "tiers": by_tier}


def _range(values: list[float], unit: str) -> tuple[Decimal, Decimal]:
    step = STEP[unit]
    lo = max(math.floor(min(values) * (1 - BAND) / step) * step, step)
    hi = math.ceil(max(values) * (1 + BAND) / step) * step
    return Decimal(lo), Decimal(max(hi, lo + step))


def _typical(
    values: list[float], unit: str, low: Decimal, high: Decimal
) -> tuple[Decimal, Decimal] | None:
    """Middle 80 percent (p10 to p90), rounded outward to the unit step, kept inside the full widened range."""
    if len(values) < TYPICAL_N:
        return None
    v = sorted(values)
    step = STEP[unit]
    lo = Decimal(max(math.floor(v[int(0.10 * (len(v) - 1))] / step) * step, step))
    hi = Decimal(math.ceil(v[math.ceil(0.90 * (len(v) - 1))] / step) * step)
    lo, hi = max(lo, low), min(hi, high)
    return (lo, hi) if lo <= hi else None


def build_cards(conn: psycopg.Connection) -> dict:
    """Rebuild market_card_calc from fact.listing. Locality cards use tiers A/B; city cards use A/B/C. Idempotent."""
    conn.execute("DELETE FROM market_card_calc")
    buckets: dict[tuple, list[tuple]] = {}
    for key, fam, lt, seg, ptype, city_id, area_id, tier, price, area, basis, seen in conn.execute(
        "SELECT identity_key, family, listing_type, segment, ptype, city_area_id, area_id, tier, price_inr, area_card_sqft, "
        "area_basis, last_seen FROM fact.listing WHERE tier <> 'X'"
    ):
        targets = []
        if area_id and tier in ("A", "B"):
            targets.append(area_id)
        if city_id:
            targets.append(city_id)
        total_unit = "total" if lt == "sale" else "per_month"
        per_unit = "per_sqft" if lt == "sale" else "per_sqft_per_month"
        for target in targets:
            buckets.setdefault((target, lt, seg, ptype, "unknown", total_unit), []).append(
                (key, fam, float(price), seen)
            )
            if area and area > 0 and basis in BASES:
                buckets.setdefault((target, lt, seg, ptype, basis, per_unit), []).append(
                    (key, fam, float(price) / float(area), seen)
                )
    written = 0
    for (target, lt, seg, ptype, basis, unit), items in buckets.items():
        n = len({i[0] for i in items})
        if n < MIN_N:
            continue
        values = [i[2] for i in items]
        low, high = _range(values, unit)
        families = len({i[1] for i in items})
        seen = max(i[3] for i in items if i[3] is not None)
        wide = max(values) / max(min(values), 1e-9) > WIDE_SPREAD
        typical = _typical(values, unit, low, high)
        conn.execute(
            "INSERT INTO market_card_calc(area_id, listing_type, segment, ptype, area_basis, price_unit, tier, low, high, n_listings, "
            "n_families, families_used, confidence, price_as_of, date_basis, insufficient_consensus, typical_low, typical_high) "
            "VALUES (%s,%s,%s,%s,%s,%s,'range',%s,%s,%s,%s,%s,%s,%s,'acquired_only',%s,%s,%s)",
            (target, lt, seg, ptype, basis, unit, low, high, n, families, families,
             "corroborated" if families >= 2 else "indicative", seen.date() if seen else None, wide,
             typical[0] if typical else None, typical[1] if typical else None),
        )  # fmt: skip
        written += 1
    snapshot_history(
        conn
    )  # versioned by observed date: price lines grow only from real later observations
    return {"cards": written}


def snapshot_history(conn: psycopg.Connection) -> int:
    """Upsert every dated range card into market_card_history under its card date, keeping its date_basis (idempotent)."""
    return conn.execute(
        "INSERT INTO market_card_history (observed_on, area_id, listing_type, segment, ptype, area_basis, price_unit, "
        "low, high, typical_low, typical_high, n_listings, n_families, confidence, date_basis) "
        "SELECT price_as_of, area_id, listing_type, segment, ptype, area_basis, price_unit, low, high, typical_low, "
        "typical_high, n_listings, n_families, confidence, date_basis FROM market_card_calc "
        "WHERE tier = 'range' AND NOT suppressed AND price_as_of IS NOT NULL AND date_basis IS NOT NULL "
        "ON CONFLICT (observed_on, area_id, listing_type, segment, ptype, area_basis, price_unit) DO UPDATE SET "
        "low = EXCLUDED.low, high = EXCLUDED.high, typical_low = EXCLUDED.typical_low, "
        "typical_high = EXCLUDED.typical_high, n_listings = EXCLUDED.n_listings, n_families = EXCLUDED.n_families, "
        "confidence = EXCLUDED.confidence, date_basis = EXCLUDED.date_basis, recorded_at = now()"
    ).rowcount
