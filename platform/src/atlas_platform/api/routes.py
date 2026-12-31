"""Read-only endpoints (Plan 2 Task 3). Every query reads the `published` schema only.

Rules enforced here, each with a test in tests/test_api.py:
- a price is shown only through PriceNumber from a stored tier; coming_soon carries NULLs;
- a count that is unknown is None with a status, never 0;
- index points keep their `provisional` flag;
- the Budget lens does arithmetic only on range/figure tiers.
"""

import functools
import math
import re
import time
from collections.abc import Iterator
from datetime import UTC, date
from decimal import Decimal
from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg.rows import dict_row

from atlas_platform.api.schemas import (
    EVIDENCE,
    PROJECTS_FUTURE_WORDING,
    CountNumber,
    IndexNumber,
    PriceNumber,
)
from atlas_platform.name_key import match_name

router = APIRouter(prefix="/api/v1")
Measure = Literal["rbi_hpi", "nhb_residex"]
Ptype = Literal["flat", "house", "plot"]
_SLUG_SQL = "trim(both '-' from regexp_replace(lower({col}), '[^a-z0-9]+', '-', 'g'))"
BUDGET_STEP = 10  # sqft; the size range is rounded outward to this


def get_conn() -> Iterator[psycopg.Connection]:  # replaced by create_app()
    raise RuntimeError("get_conn is provided by create_app()")


Conn = Annotated[psycopg.Connection, Depends(get_conn)]

# Published data changes only when a drop is merged, so a heavy aggregate can be reused for a short time. The state stats read three
# views that cost about 350 ms together and the Gujarat city page calls them on every render. ponytail: per-process dict, no size cap
# (one key per state, a few dozen at most); a merge shows up within API_CACHE_S seconds. Upgrade path: key on the newest merge id.
API_CACHE_S = 120
_cache: dict[str, tuple[float, dict]] = {}


def clear_api_cache() -> None:
    _cache.clear()


def _memo(fn):
    """Cache a route's result per argument set (the injected connection is not part of the key). A raised HTTPException is never cached."""
    @functools.wraps(fn)
    def inner(*a, **kw):
        key = fn.__name__ + repr(sorted((k, v) for k, v in kw.items() if k != "conn"))
        return _cached(key, lambda: fn(*a, **kw))

    return inner


def _cached(key: str, build) -> dict:
    now = time.monotonic()
    hit = _cache.get(key)
    if hit and now - hit[0] < API_CACHE_S:
        return hit[1]
    out = build()
    _cache[key] = (now, out)
    return out


def q(conn: psycopg.Connection, sql: str, params=()) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def slug(text: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


def _int(value) -> int | None:
    return None if value is None else int(Decimal(value))


def _float(value) -> float | None:
    return None if value is None else float(value)


def _like(text: str) -> str:
    """Literal substring pattern: LIKE wildcards in user input are escaped."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


LEGACY_FIGURE_BAND = 0.05


def as_range(card: dict) -> dict:
    """Atlas never shows one price. A card stored under the retired 'figure' tier (computed before range-only, until the next
    publish) is shown as a +-5% range around that figure and reported as a range; every other card is returned unchanged."""
    if card["tier"] != "figure" or card["figure"] is None:
        return card
    f = float(card["figure"])
    step = 100
    return {**card, "tier": "range", "figure": None,
            "low": math.floor(f * (1 - LEGACY_FIGURE_BAND) / step) * step, "high": math.ceil(f * (1 + LEGACY_FIGURE_BAND) / step) * step}  # fmt: skip


def price_number(card: dict) -> dict:
    card = as_range(card)
    return PriceNumber(
        value=None,
        low=_int(card["low"]),
        high=_int(card["high"]),
        tier=card["tier"],
        as_of=card["price_as_of"],
        date_basis=card["date_basis"],
        indicative=(card["area_basis"] == "unknown" or (card["families_used"] or 0) <= 1)
        if card["tier"] == "range"
        else False,
        ptype=card["ptype"],
        # a basis is stated only when a price is: a coming_soon card has no basis to claim
        area_basis=card["area_basis"] if card["tier"] == "range" else None,
        status_reasons=status_reasons(card),
    ).model_dump()


def status_reasons(card: dict) -> list[str]:
    """Machine-readable, vendor- and count-free reasons a price is withheld or limited (public JSON: no source talk)."""
    tier, fam = card["tier"], card.get("families_used") or 0
    reasons: list[str] = []
    if tier == "updating":
        return ["public_refresh_pending"]
    if card.get("insufficient_consensus"):
        reasons.append("prices_vary_widely")
    elif tier == "coming_soon":
        reasons.append("no_price_data")
    if tier == "range":  # informational labels on a shown range, never a reason to withhold it
        if fam <= 2:
            reasons.append("limited_data")
        if card.get("area_basis") == "unknown":
            reasons.append("area_measure_not_stated")
    if card.get("date_basis") == "acquired_only":
        reasons.append("received_only_date")
    return reasons


def supply(card: dict) -> dict:
    status, as_of = card["coverage_status"], card["rera_as_of"]
    base = {"as_of": as_of, "status": status}
    projects = CountNumber(
        value=card["projects_total"],
        source_field="GujRERA address matched to a locality name",
        **base,
    )
    future = CountNumber(
        value=card["projects_future_completion"],
        source_field="GujRERA completion_date",
        wording=PROJECTS_FUTURE_WORDING,
        **base,
    )
    return {
        "projects": projects.model_dump(),
        "projects_future_completion": future.model_dump(),
    }


def index_number(row: dict) -> dict:
    return IndexNumber(
        value=float(row["value"]),
        measure=row["measure"],
        base=row["base"],
        period=row["period"],
        as_of=row["as_of"],
        provisional=row["provisional"],
        yoy_pct=_float(row["yoy_pct"]),
        yoy_basis=row.get("yoy_basis"),
    ).model_dump()


def card_summary(card: dict) -> dict:
    return {
        "slug": card["slug"],
        "name": card["name"],
        "city": card["city"],
        "price": price_number(card),
        "evidence": EVIDENCE[card["tier"]],
        "supply": supply(card),
        "updated": card["updated"],
        "changed": card["changed"].isoformat() if card.get("changed") else None,
        "url": f"/{slug(card['state'])}/{slug(card['city'])}/{card['slug']}",
    }


# One card per locality for the requested property type: the best tier across area bases, never a
# blend of bases (spec 7.2). A price on a verified basis wins over one with no stated basis; then more families; then
# carpet, built_up, super_built_up.
_BEST_CARD = (
    "(SELECT DISTINCT ON (c.city, c.slug) c.* FROM published.locality_card c "
    "WHERE c.ptype = %(ptype)s ORDER BY c.city, c.slug, "
    "CASE c.tier WHEN 'figure' THEN 0 WHEN 'range' THEN 0 ELSE 1 END, "
    "CASE c.area_basis WHEN 'unknown' THEN 1 ELSE 0 END, c.families_used DESC, "
    "CASE c.area_basis WHEN 'carpet' THEN 0 WHEN 'built_up' THEN 1 ELSE 2 END)"
)
_CARD_SQL = (
    # updated = the source's data date (freshness copy); changed = when the page's content last changed (sitemap lastmod)
    "SELECT c.*, p.data_updated AS updated, p.lastmod AS changed FROM " + _BEST_CARD + " c "
    "LEFT JOIN published.page_lastmod p ON p.path = '/' || {st} || '/' || {city} || '/' || c.slug "
).format(st=_SLUG_SQL.format(col="c.state"), city=_SLUG_SQL.format(col="c.city"))


def _cards(conn, slugs: list[str], city: str | None, ptype: str) -> list[dict]:
    """One card per slug, in request order; 404 if absent, 409 if a slug names two cities."""
    out = []
    for s in slugs:
        rows = q(
            conn, _CARD_SQL + "WHERE c.slug = %(slug)s ORDER BY c.city", {"slug": s, "ptype": ptype}
        )
        if city:
            rows = [r for r in rows if slug(r["city"]) == slug(city)]
        if not rows:
            raise HTTPException(404, f"unknown locality {s!r}")
        if len(rows) > 1:
            raise HTTPException(409, f"locality {s!r} exists in several cities; pass city=")
        out.append(rows[0])
    return out


def _city_gate(conn, city_slug: str) -> dict | None:
    rows = q(
        conn,
        "SELECT city, localities_known, localities_range_or_better, share, gate_share, "
        "gate_passed, updating, computed_at FROM published.city_gate WHERE "
        + _SLUG_SQL.format(col="city")
        + " = %s",
        (city_slug,),
    )
    if not rows:
        return None
    gate = rows[0]
    gate["share"], gate["gate_share"] = float(gate["share"]), float(gate["gate_share"])
    return gate


@router.get("/india/cities")
def india_cities(conn: Conn, measure: Measure = "rbi_hpi") -> dict:
    rows = q(
        conn,
        "SELECT DISTINCT ON (city, base) * FROM published.city_index "
        "WHERE measure = %s AND level = 'city' ORDER BY city, base, as_of DESC NULLS LAST",
        (measure,),
    )
    cities = [
        {
            "city": r["city"],
            "state": r["state"],
            "lat": None,  # no geometry stored yet; the UI keeps its own coordinate table
            "lng": None,
            **index_number(r),
        }
        for r in rows
    ]
    return {"measure": measure, "cities": cities}


@router.get("/india/series")
def india_series(
    conn: Conn,
    measure: Measure = "rbi_hpi",
    level: Literal["country", "city"] = "country",
    name: str | None = None,
) -> dict:
    """Every point of one index line (latest base only, so the line never mixes bases), oldest first."""
    if level == "city" and not name:
        raise HTTPException(status_code=422, detail="name is required for a city series")
    where = "measure = %s AND level = %s" + (
        " AND lower(city) = lower(%s)" if level == "city" else ""
    )
    args: tuple = (measure, level, name) if level == "city" else (measure, level)
    rows = q(
        conn,
        f"SELECT * FROM published.city_index WHERE {where} AND base = "
        f"(SELECT base FROM published.city_index WHERE {where} ORDER BY as_of DESC NULLS LAST LIMIT 1) "
        "ORDER BY as_of",
        args + args,
    )
    return {
        "measure": measure,
        "level": level,
        "name": rows[0]["city"] if rows and level == "city" else None,
        "points": [index_number(r) for r in rows],
    }


@router.get("/india/summary")
@_memo
def india_summary(conn: Conn) -> dict:
    index = q(
        conn,
        "SELECT DISTINCT ON (measure, base) * FROM published.city_index WHERE level = 'country' "
        "ORDER BY measure, base, as_of DESC NULLS LAST",
    )
    cov = q(conn, "SELECT * FROM published.export_coverage WHERE source = 'gujrera'")
    states = q(
        conn,
        "SELECT count(DISTINCT state) AS n FROM published.city_index "
        "WHERE level = 'city' AND state IS NOT NULL",
    )
    export = cov[0] if cov else None
    projects = CountNumber(
        value=export["rows_in_export"] if export else None,
        source_field="GujRERA export rows",
        as_of=export["as_of"] if export else None,
        status="ok" if export else "no_records_in_export",
    )
    return {
        "all_india_index": [index_number(r) for r in index],
        "rera_projects": projects.model_dump(),
        "export_coverage": _export_coverage(export),
        "covered_states": states[0]["n"],
    }


def _export_coverage(row: dict | None) -> dict | None:
    if row is None:
        return None
    return {
        "rows": row["rows_in_export"],
        "site_reported": row["site_reported"],
        "as_of": row["as_of"],
        "unmatched_district_rows": row["unmatched_district_rows"],
    }


@router.get("/india/coverage")
def india_coverage(conn: Conn) -> dict:
    measured = {r["state"] for r in q(conn, "SELECT DISTINCT state FROM published.city_index")}
    deep = {r["state"] for r in q(conn, "SELECT DISTINCT state FROM published.locality_card")}
    names = sorted((measured | deep) - {None})
    return {
        "states": [
            {
                "state": s,
                "measured": s in measured,
                "state_metric": None,  # a state is never aggregated from its city points
                "deep_data": s in deep,
            }
            for s in names
        ]
    }


@router.get("/states/{state}/districts")
@_memo
def state_districts(state: str, conn: Conn) -> dict:
    rows = q(
        conn,
        "SELECT state, district, projects_total, future_completion, status "
        "FROM published.district_pipeline WHERE " + _SLUG_SQL.format(col="state") + " = %s "
        "ORDER BY district",
        (slug(state),),
    )
    if not rows:
        raise HTTPException(404, "unknown state")
    cov = q(conn, "SELECT * FROM published.export_coverage WHERE source = 'gujrera'")
    districts = [
        {
            "district": r["district"],
            "projects_total": r["projects_total"],  # None = no records in the export, never 0
            "projects_future_completion": r["future_completion"],
            "status": r["status"],
            "count_kind": "projects",
            "source_field": "GujRERA district",
            "wording": PROJECTS_FUTURE_WORDING,
        }
        for r in rows
    ]
    return {
        "state": rows[0]["state"],
        "districts": districts,
        "export_coverage": _export_coverage(cov[0] if cov else None),
    }


@router.get("/districts/{district_slug}/supply")
@_memo
def district_supply(district_slug: str, conn: Conn) -> dict:
    """The WHOLE registered-project register of one district (matched to an area or not), by declared start year, declared completion
    year and type. City pages use it for the 1/3/5/10-year development windows; area pages show only their matched share."""
    where = _SLUG_SQL.format(col="district") + " = %s"
    key = (slug(district_slug),)
    head = q(
        conn,
        "SELECT min(district) AS district, count(*) AS n, count(locality_slug) AS matched FROM published.project_public WHERE "
        + where,
        key,
    )[0]
    if not head["n"]:
        raise HTTPException(404, "unknown district")
    cov = q(conn, "SELECT * FROM published.export_coverage WHERE source = 'gujrera'")
    return {
        "district": head["district"],
        "projects_total": head["n"],
        "matched_to_areas": head["matched"],
        "supply_by_start_year": _rows_by(
            conn,
            "SELECT extract(year FROM start_date)::int AS k, count(*) AS n FROM published.project_public WHERE "
            + where
            + " AND start_date IS NOT NULL GROUP BY 1 ORDER BY 1",
            key,
        ),
        "supply_by_completion_year": _rows_by(
            conn,
            "SELECT extract(year FROM completion_date)::int AS k, count(*) AS n FROM published.project_public WHERE "
            + where
            + " AND completion_date IS NOT NULL GROUP BY 1 ORDER BY 1",
            key,
        ),
        "types": _rows_by(
            conn,
            "SELECT ptype AS k, count(*) AS n FROM published.project_public WHERE "
            + where
            + " AND ptype IS NOT NULL GROUP BY 1 ORDER BY 2 DESC, 1",
            key,
        ),
        "as_of": _export_coverage(cov[0] if cov else None)["as_of"],
        "count_kind": "projects",
    }


@router.get("/cities/{city}/area-growth")
@_memo
def area_growth(
    city: str, conn: Conn, now: Annotated[int | None, Query(ge=2000, le=2100)] = None
) -> dict:
    """Per area of a city: registered projects that declared a start inside the last 1 / 3 / 5 CALENDAR years (windows end at `now`, default this
    year) against the projects registered before each window (a start dated AFTER `now` is a plan beyond the window: neither growth nor stock), plus how many declare a completion this year or later. A SUPPLY signal from the
    register, not a price trend; an area with no matched project is absent. `before` is the base a percentage must be read against."""
    year = now or date.today().year
    rows = q(
        conn,
        "SELECT locality_slug AS slug, count(*) AS total, "
        "count(*) FILTER (WHERE extract(year FROM completion_date) >= %(y)s) AS future, "
        + ", ".join(
            f"count(*) FILTER (WHERE extract(year FROM start_date) BETWEEN %(y{n})s AND %(y)s) AS s{n}, "
            f"count(*) FILTER (WHERE extract(year FROM start_date) < %(y{n})s) AS b{n}"
            for n in (1, 3, 5)
        )
        + " FROM published.project_public WHERE "
        + _SLUG_SQL.format(col="city")
        + " = %(city)s AND locality_slug IS NOT NULL GROUP BY 1 ORDER BY 1",
        {"city": slug(city), "y": year, "y1": year, "y3": year - 2, "y5": year - 4},
    )
    if not rows:
        raise HTTPException(404, "unknown city or no matched projects")
    cov = q(conn, "SELECT * FROM published.export_coverage WHERE source = 'gujrera'")
    return {
        "city": slug(city),
        "now": year,
        "areas": [
            {
                "slug": r["slug"],
                "total": r["total"],
                "future_completion": r["future"],
                "started": {"1": r["s1"], "3": r["s3"], "5": r["s5"]},
                "before": {"1": r["b1"], "3": r["b3"], "5": r["b5"]},
            }
            for r in rows
        ],
        "as_of": _export_coverage(cov[0] if cov else None)["as_of"],
        "count_kind": "projects",
    }


_MIN_BUILD_N = 5  # a median planned build time needs at least this many projects with both dates


LOCALITY_TOP = 30  # localities listed per portal and transaction, by listings count


@router.get("/cities/{state}/{city}/listing-detail")
def city_listing_detail(state: str, city: str, conn: Conn) -> dict:
    """Aggregates of the portal listings of a city that has no register or area data: asking price per sq ft and size by type and bedrooms, the most
    listed localities per portal (price per sq ft, with a median map point when 5+ listings carry coordinates) and the seller, resale or new,
    possession and furnishing mix. Every portal and capture day is its own row, nothing is blended; a slice needs 5+ listings. No listing, seller or
    contact detail exists in these views. Unknown city or nothing published = 404."""
    where = _SLUG_SQL.format(col="state") + " = %(state)s AND " + _SLUG_SQL.format(col="city") + " = %(city)s"
    p = {"state": slug(state), "city": slug(city), "top": LOCALITY_TOP}
    size = q(
        conn,
        "SELECT source_platform, transaction_type, property_type, sub_type, bedrooms, as_of, n, area_p10::float8, area_median::float8, area_p90::float8, psf_p10::float8, psf_median::float8, psf_p90::float8 "
        f"FROM published.city_size_summary WHERE {where} ORDER BY source_platform, transaction_type, property_type, sub_type, bedrooms",
        p,
    )
    localities = q(
        conn,
        "SELECT source_platform, transaction_type, locality_key, locality, as_of, n, psf_p10::float8, psf_median::float8, psf_p90::float8, price_median::float8, area_median::float8, lat::float8, lon::float8, geo_n, "
        "total_localities FROM (SELECT l.*, row_number() OVER (PARTITION BY source_platform, transaction_type ORDER BY n DESC, locality_key) AS rk, "
        "count(*) OVER (PARTITION BY source_platform, transaction_type) AS total_localities "
        f"FROM published.city_locality_summary l WHERE {where}) t WHERE rk <= %(top)s ORDER BY source_platform, transaction_type, rk",
        p,
    )
    facets = q(
        conn,
        "SELECT source_platform, transaction_type, scope, facet, value, as_of, n, price_median::float8, psf_median::float8 "
        f"FROM published.city_facet WHERE {where} ORDER BY source_platform, transaction_type, scope, facet, n DESC",
        p,
    )
    if not (size or localities or facets):
        raise HTTPException(404, "no listing detail published for this city")
    return {"size": size, "localities": localities, "facets": facets, "count_kind": "listings",
            "note": "Asking prices from private sources, one capture day per source. Aggregates only; never blended across sources."}


@router.get("/cities/{state}/{city}/context")
def city_context(state: str, city: str, conn: Conn) -> dict:
    """Government and market context for a city page: metro, Smart Cities Mission, PMAY-Urban, RBI and NHB price indices, Knight Frank market figures
    and, for the state, stamp-duty revenue and housing-loan stock. One row per indicator and period, each with its source; nothing is estimated or
    blended. A fact is here only when the source's place name matched this city or state exactly or folded. Nothing published = 404."""
    p = {"state": slug(state), "city": slug(city)}
    cols = "dataset, scope, indicator, period, label, value::float8, value2::float8, unit, source"
    sw, cw = _SLUG_SQL.format(col="state") + " = %(state)s", _SLUG_SQL.format(col="city") + " = %(city)s"
    city_facts = q(conn, f"SELECT {cols} FROM published.context_fact WHERE scope = 'city' AND {sw} AND {cw} ORDER BY dataset, indicator, period", p)
    state_facts = q(conn, f"SELECT {cols} FROM published.context_fact WHERE scope = 'state' AND {sw} ORDER BY dataset, indicator, period", p)
    if not (city_facts or state_facts):
        raise HTTPException(404, "no context published for this city")
    return {"city": city_facts, "state": state_facts,
            "note": "Published government and market figures, each with its source and period. Context, not a price for any property."}


@router.get("/macro")
def macro(conn: Conn, dataset: Annotated[str | None, Query(max_length=400, pattern=r"^[a-z_,]+$")] = None) -> dict:
    """National and state housing-finance and economy points (policy rates, credit, inflation, GDP, housing loans, state finances), each with its source and period.
    `dataset` is a comma list; omitted = everything except the large state-finance series. Nothing published = 404."""
    want = [d for d in (dataset or "").split(",") if d]
    where, params = ("dataset = ANY(%(w)s)", {"w": want}) if want else ("dataset <> 'state_fiscal'", {})
    rows = q(conn, "SELECT dataset, series, grp, period, state, value::float8 AS value, value2::float8 AS value2, unit, note, source "
                   f"FROM published.macro_point WHERE {where} ORDER BY dataset, series, grp, state, period", params)
    if not rows:
        raise HTTPException(404, "no housing-finance data published")
    return {"rows": rows, "note": "Published national and state figures, each with its source and period. Context, not a price for any property."}


@router.get("/cities/{state}/{city}/market-rates")
def city_market_rates(state: str, city: str, conn: Conn) -> dict:
    """Asking-rate benchmarks for a city page, aggregated from public listing feeds that are never named: per locality, kind, segment and period the
    lowest low, the mean of the feeds' averages, the highest high, and how many feeds contributed. Rupees per sq ft unless `unit` says otherwise.
    Asking rates, not registered prices. Nothing published = 404."""
    p = {"state": slug(state), "city": slug(city)}
    where = _SLUG_SQL.format(col="state") + " = %(state)s AND " + _SLUG_SQL.format(col="city") + " = %(city)s"
    rows = q(conn, "SELECT locality, kind, segment, period, name, min(low)::float8 AS low, avg(avg)::float8 AS avg, max(high)::float8 AS high, "
                   "avg(change_pct)::float8 AS change_pct, sum(n)::int AS n, count(*)::int AS feeds, min(unit) AS unit "
                   f"FROM published.market_rate WHERE {where} GROUP BY locality, kind, segment, period, name ORDER BY kind, locality, segment, period", p)
    if not rows:
        raise HTTPException(404, "no asking-rate benchmarks published for this city")
    return {"rows": rows, "source": "Asking rates on public property-listing sources, aggregated; not registered prices",
            "note": "Asking rates are what sellers and agents ask, not what buyers paid. Aggregates only."}


_CIVIC_SRC = "State Election Commission Delhi, 2022 delimitation (population counts); Delhi Metro Rail Corporation public station list"


def _delhi_only(state: str, city: str) -> None:
    if (slug(state), slug(city)) != ("delhi", "delhi"):
        raise HTTPException(404, "no civic reference published for this city")


@router.get("/cities/{state}/{city}/civic")
@_memo
def city_civic(state: str, city: str, conn: Conn) -> dict:
    """Delhi civic reference for the city page: the 250 municipal wards with their 2022 delimitation population and assembly constituency, and the metro
    stations by line with the year each opened. Counts are the State Election Commission's 2022 delimitation figures, not a census. The station list has
    no coordinates. Nothing published, or any other city = 404."""
    _delhi_only(state, city)
    wards = q(conn, "WITH w AS MATERIALIZED (SELECT ward_no, ward_name, ac_no, ac_name, total_population, sc_population FROM published.delhi_ward) "
                    "SELECT * FROM w ORDER BY total_population DESC, ward_no")
    if not wards:
        raise HTTPException(404, "no civic reference published for this city")
    stations = q(conn, "WITH s AS MATERIALIZED (SELECT line, station_name, opened, opened_year, station_layout, ord FROM published.delhi_metro_station) "
                       "SELECT line, station_name, opened, opened_year, station_layout FROM s ORDER BY line, ord")
    colonies = q(conn, "SELECT count(*)::int AS n FROM published.delhi_colony")[0]["n"]
    return {"wards": wards, "stations": stations, "colonies": colonies, "source": _CIVIC_SRC,
            "note": "Population is the 2022 State Election Commission delimitation count. Reference context, not a price for any property."}


def _civic_colonies(conn) -> list[dict]:
    return _cached("civic_colonies", lambda: {"rows": q(
        conn, "WITH c AS MATERIALIZED (SELECT locality, ward_no, ward_name, ac_no, ac_name, census_ward_no, total_population, sc_population "
              "FROM published.delhi_colony) SELECT * FROM c ORDER BY ward_no, locality")})["rows"]


@router.get("/cities/{state}/{city}/civic-colonies")
def city_civic_colonies(state: str, city: str, conn: Conn, name: Annotated[str, Query(min_length=2, max_length=120)]) -> dict:
    """The MCD colonies whose name matches an area name, each with its ward and assembly constituency. The join is the shared place-name matcher: an exact
    or folded match is returned; a near ("review") match is never joined. No match = 404."""
    _delhi_only(state, city)
    hits = [{**r, "match": m} for r in _civic_colonies(conn) if (m := match_name(name, _colony_base(r["locality"]))) in ("exact", "folded")]
    if not hits:
        raise HTTPException(404, "no colony matches this area name")
    return {"colonies": hits[:40], "matched": len(hits), "source": _CIVIC_SRC,
            "note": "Colonies are matched to the area by name (exact or spelling-folded only). Population is the 2022 delimitation count for the colony's enumeration blocks."}


def _colony_base(locality: str) -> str:
    """'Kureni, Sec-A-10' lists several names; the first one is the colony's own name."""
    return locality.split(",")[0].strip()


@router.get("/cities/{city}/project-profile")
@_memo
def project_profile(city: str, conn: Conn, now: Annotated[int | None, Query(ge=2000, le=2100)] = None) -> dict:
    """Per area of a city, from the GujRERA register only: registered projects, projects that declared a start in the last 3 calendar years, the median
    DECLARED build time (months between the declared start and the declared completion; a plan on the register, not delivery) and the declared units
    with the projects they sit in. Plus, for the whole district, the same declared build time by declared start year. Counts are projects and
    declared units, never homes sold or finished; an area with no matched project is absent."""
    year = now or date.today().year
    months = "(extract(year FROM age(completion_date, start_date)) * 12 + extract(month FROM age(completion_date, start_date)))"
    where = _SLUG_SQL.format(col="city") + " = %(city)s AND locality_slug IS NOT NULL"
    rows = q(
        conn,
        "SELECT locality_slug AS slug, count(*) AS projects, "
        "count(*) FILTER (WHERE extract(year FROM start_date) BETWEEN %(y3)s AND %(y)s) AS started3, "
        "count(*) FILTER (WHERE completion_date > start_date) AS with_dates, "
        "count(*) FILTER (WHERE price_quality = 'ok') AS priced, "
        "percentile_cont(0.5) WITHIN GROUP (ORDER BY declared_unit_price_min) FILTER (WHERE price_quality = 'ok') AS dmin, "
        "percentile_cont(0.5) WITHIN GROUP (ORDER BY declared_unit_price_max) FILTER (WHERE price_quality = 'ok') AS dmax, "
        f"percentile_cont(0.5) WITHIN GROUP (ORDER BY {months}) FILTER (WHERE completion_date > start_date) AS median_months "
        f"FROM published.project_public WHERE {where} GROUP BY 1 ORDER BY 1",
        {"city": slug(city), "y": year, "y3": year - 2},
    )
    if not rows:
        raise HTTPException(404, "unknown city or no matched projects")
    units = {
        r["slug"]: r
        for r in q(
            conn,
            "SELECT split_part(scope_id, '/', 2) AS slug, sum(units)::bigint AS units, max(scope_projects) AS unit_projects "
            "FROM published.unit_mix WHERE scope_level = 'locality' AND split_part(scope_id, '/', 1) = %(city)s GROUP BY 1",
            {"city": slug(city)},
        )
    }
    booking = {
        r["slug"]: r
        for r in q(
            conn,
            "SELECT split_part(scope_id, '/', 2) AS slug, projects_valid, projects_none, booked, total "
            "FROM published.unit_booking WHERE scope_level = 'locality' AND split_part(scope_id, '/', 1) = %(city)s",
            {"city": slug(city)},
        )
    }
    by_year = q(
        conn,
        "SELECT extract(year FROM start_date)::int AS y, count(*) AS projects, "
        f"percentile_cont(0.5) WITHIN GROUP (ORDER BY {months}) AS median_months "
        "FROM published.project_public WHERE completion_date > start_date AND start_date IS NOT NULL AND "
        + _SLUG_SQL.format(col="city")
        + " = %(city)s GROUP BY 1 ORDER BY 1",
        {"city": slug(city)},
    )
    cov = q(conn, "SELECT * FROM published.export_coverage WHERE source = 'gujrera'")
    return {
        "city": slug(city),
        "now": year,
        "areas": [
            {
                "slug": r["slug"],
                "projects": r["projects"],
                "started_3y": r["started3"],
                "median_build_months": round(float(r["median_months"])) if r["median_months"] is not None and r["with_dates"] >= _MIN_BUILD_N else None,
                "units": int(units[r["slug"]]["units"]) if r["slug"] in units else None,
                "unit_projects": int(units[r["slug"]]["unit_projects"]) if r["slug"] in units else None,
                # developer-declared unit price (median of each project's own minimum and maximum), projects with a usable price only; what the register's
                # "unit price" covers is not stated, so it is never to be read as a market price
                "declared_price": {"min": round(float(r["dmin"])), "max": round(float(r["dmax"])), "projects": r["priced"]} if r["priced"] >= _MIN_BUILD_N and r["dmin"] is not None else None,
                # bookings as developers report them: units and projects of the REPORTING projects only; the projects that do not report are counted, not guessed
                "booking": {"booked": int(booking[r["slug"]]["booked"]), "units": int(booking[r["slug"]]["total"]), "reporting_projects": int(booking[r["slug"]]["projects_valid"]), "not_reporting_projects": int(booking[r["slug"]]["projects_none"])} if r["slug"] in booking else None,
            }
            for r in rows
        ],
        "build_time_by_start_year": [
            {"year": r["y"], "projects": r["projects"], "median_months": round(float(r["median_months"]))} for r in by_year if r["projects"] >= _MIN_BUILD_N
        ],
        "as_of": _export_coverage(cov[0] if cov else None)["as_of"],
        "count_kind": "projects",
        "build_time_kind": "declared plan, not delivery",
    }


@router.get("/cities/{city}/area-psf")
@_memo
def area_psf(city: str, conn: Conn) -> dict:
    """Per area of a city: typical flat asking price per sq ft for sale on each area basis (carpet, super built-up), the middle of the typical band, with its
    listing count (10+ listings only). The two bases come from DIFFERENT listings (a listing states one basis), so they are never one home's figures."""
    rows = q(
        conn,
        "SELECT slug, area_basis, (typical_low + typical_high) / 2 AS mid, n_listings, price_as_of FROM published.market_card "
        "WHERE level = 'locality' AND " + _SLUG_SQL.format(col="city") + " = %(city)s AND listing_type = 'sale' AND segment = 'residential' AND ptype = 'flat' "
        "AND price_unit = 'per_sqft' AND typical_low IS NOT NULL AND typical_high IS NOT NULL AND n_listings >= 10 AND area_basis IN ('carpet', 'super_built_up') "
        "ORDER BY slug, area_basis",
        {"city": slug(city)},
    )
    if not rows:
        raise HTTPException(404, "unknown city or no per sq ft ranges")
    by: dict[str, dict] = {}
    for r in rows:
        a = by.setdefault(r["slug"], {"slug": r["slug"]})
        a[r["area_basis"]] = {"per_sqft": round(float(r["mid"])), "n_listings": int(r["n_listings"]), "as_of": str(r["price_as_of"]) if r["price_as_of"] else None}
    return {"city": slug(city), "areas": list(by.values()), "unit": "inr_per_sqft", "note": "carpet and super built-up come from different listings"}


@router.get("/registry/area-cities")
@_memo
def area_cities(conn: Conn) -> dict:
    """Every city that has published areas, straight from the published area cards. The sitemap, the map and the page template read this list, so a city
    whose areas arrive in a delivery gets its pages with no code change (no per-city list lives in the web app)."""
    rows = q(
        conn,
        "SELECT state, city, count(DISTINCT slug) AS areas FROM published.locality_card GROUP BY state, city ORDER BY state, city",
        (),
    )
    return {"cities": [{"state": slug(r["state"]), "state_name": r["state"], "city": r["city"], "slug": slug(r["city"]), "areas": r["areas"]} for r in rows]}


@router.get("/states/{state}/cities")
@_memo
def state_cities(state: str, conn: Conn) -> dict:
    rows = q(
        conn,
        "SELECT DISTINCT ON (city, measure, base) * FROM published.city_index "
        "WHERE level = 'city' AND " + _SLUG_SQL.format(col="state") + " = %s "
        "ORDER BY city, measure, base, as_of DESC NULLS LAST",
        (slug(state),),
    )
    if not rows:
        raise HTTPException(404, "unknown state")
    cities: dict[str, dict] = {}
    for r in rows:
        entry = cities.setdefault(
            r["city"],
            {
                "city": r["city"],
                "indices": [],
                # a city price needs a blended tier; none exists at city level yet
                "price": PriceNumber(tier="coming_soon").model_dump(),
            },
        )
        entry["indices"].append(index_number(r))
    # a city with published localities but no RBI/NHB index (GIFT City) is still a city of this state: no indices, never a made-up series
    for r in q(
        conn,
        "SELECT DISTINCT city FROM published.locality_card WHERE "
        + _SLUG_SQL.format(col="state")
        + " = %s ORDER BY city",
        (slug(state),),
    ):
        cities.setdefault(
            r["city"],
            {
                "city": r["city"],
                "indices": [],
                "price": PriceNumber(tier="coming_soon").model_dump(),
            },
        )
    return {"state": rows[0]["state"], "cities": list(cities.values())}


_MARKET_COLS = (
    "listing_type, segment, ptype, area_basis, price_unit, tier, low, high, typical_low, typical_high, n_listings, n_families, confidence, price_as_of, date_basis, "
    "insufficient_consensus"
)


def _num_unit(value, unit: str):
    """Whole rupees, except a per-sqft-per-month rent which keeps its decimals."""
    return _float(value) if unit == "per_sqft_per_month" else _int(value)


def _market_card(r: dict) -> dict:
    """A public market card: a range with its sample size, date and confidence. Never a single figure, never a source name."""
    return {
        "listing_type": r["listing_type"],
        "segment": r["segment"],
        "ptype": r["ptype"],
        "area_basis": r["area_basis"],
        "price_unit": r["price_unit"],
        "tier": r["tier"],
        "low": _num_unit(r["low"], r["price_unit"]),
        "high": _num_unit(r["high"], r["price_unit"]),
        "typical_low": _num_unit(r["typical_low"], r["price_unit"]),
        "typical_high": _num_unit(r["typical_high"], r["price_unit"]),
        "n_listings": r["n_listings"],
        "confidence": r["confidence"],
        "price_as_of": r["price_as_of"].isoformat() if r["price_as_of"] else None,
        "date_basis": r["date_basis"],
        "wide_spread": bool(r["insufficient_consensus"]),
    }


@router.get("/localities/{slug_}/market")
def locality_market(
    slug_: str, conn: Conn, city: Annotated[str | None, Query(max_length=60)] = None
) -> dict:
    """Sale, rent and commercial price ranges for one locality (rent and commercial live apart from the sale residential cards)."""
    rows = q(
        conn,
        f"SELECT city, state, name, {_MARKET_COLS} FROM published.market_card WHERE level = 'locality' AND slug = %s "
        "ORDER BY listing_type, segment, ptype, price_unit, area_basis",
        (slug(slug_),),
    )
    if city:
        rows = [r for r in rows if slug(r["city"]) == slug(city)]
    head = rows[0] if rows else None
    return {
        "level": "locality",
        "slug": slug(slug_),
        "name": head["name"] if head else None,
        "city": head["city"] if head else None,
        "state": head["state"] if head else None,
        "cards": [_market_card(r) for r in rows],
    }


@router.get("/cities/{city}/market")
def city_market(city: str, conn: Conn) -> dict:
    rows = q(
        conn,
        f"SELECT city, state, name, {_MARKET_COLS} FROM published.market_card WHERE level = 'city' AND slug = %s "
        "ORDER BY listing_type, segment, ptype, price_unit, area_basis",
        (slug(city),),
    )
    head = rows[0] if rows else None
    area_rows = q(
        conn,
        f"SELECT slug, name, {_MARKET_COLS} FROM published.market_card WHERE level = 'locality' AND "
        + _SLUG_SQL.format(col="city")
        + " = %s ORDER BY name, listing_type, segment, ptype, price_unit, area_basis",
        (slug(city),),
    )
    areas: dict[str, dict] = {}
    for r in area_rows:
        a = areas.setdefault(
            r["slug"], {"slug": r["slug"], "name": r["name"], "sale": None, "rent": None}
        )
        is_flat_total = (
            r["segment"] == "residential"
            and r["ptype"] == "flat"
            and r["price_unit"] in ("total", "per_month")
        )
        if is_flat_total and r["low"] is not None:
            a[r["listing_type"]] = _market_card(
                r
            )  # residential flat, whole price: the ranking measure
    return {
        "level": "city",
        "slug": slug(city),
        "name": head["name"] if head else None,
        "state": head["state"] if head else None,
        "cards": [_market_card(r) for r in rows],
        # area level: every published range and how many areas carry one; per area the flat buy / rent range
        "area_ranges": {"ranges": len(area_rows), "areas": len({r["slug"] for r in area_rows})},
        "areas": list(areas.values()),
    }


@router.get("/market/cities")
def market_cities(
    conn: Conn,
    listing_type: Literal["sale", "rent"] = "sale",
    segment: Literal["residential", "commercial"] = "residential",
    ptype: str = "flat",
    price_unit: str | None = None,
) -> dict:
    """One total-price (or monthly-rent) range per city for the hero comparison; cities below the minimum sample are absent."""
    unit = price_unit or ("total" if listing_type == "sale" else "per_month")
    rows = q(
        conn,
        f"SELECT city, state, name, {_MARKET_COLS} FROM published.market_card WHERE level = 'city' AND listing_type = %s AND segment = %s "
        "AND ptype = %s AND price_unit = %s AND area_basis = 'unknown' AND tier = 'range' ORDER BY n_listings DESC",
        (listing_type, segment, ptype, unit),
    )
    return {
        "listing_type": listing_type,
        "segment": segment,
        "ptype": ptype,
        "price_unit": unit,
        "cities": [{"city": r["name"], "state": r["state"], **_market_card(r)} for r in rows],
    }


@router.get("/states/{state}/stats")
def state_stats(state: str, conn: Conn) -> dict:
    return _cached(f"stats:{slug(state)}", lambda: _state_stats(conn, state))


def _state_stats(conn: psycopg.Connection, state: str) -> dict:
    """Counts for the charts: property-type and BHK mix per city, and GujRERA projects by completion year. Groups under 5 are absent."""
    st = (slug(state),)
    mix = q(
        conn,
        "SELECT city, listing_type, segment, ptype, n FROM published.city_listing_mix WHERE "
        + _SLUG_SQL.format(col="state")
        + " = %s ORDER BY city, n DESC",
        st,
    )
    bhk = q(
        conn,
        "SELECT city, listing_type, bhk, n FROM published.city_bhk_mix WHERE "
        + _SLUG_SQL.format(col="state")
        + " = %s ORDER BY city, bhk",
        st,
    )
    years = q(
        conn,
        "SELECT year, sum(n)::int AS n FROM published.gujrera_completion_year WHERE year BETWEEN 2015 AND 2035 AND %s = 'gujarat' GROUP BY year ORDER BY year",
        st,
    )
    ranges = q(
        conn,
        "SELECT count(*)::int AS total, count(typical_low)::int AS typical, "
        "count(*) FILTER (WHERE level = 'city')::int AS city, count(*) FILTER (WHERE level = 'locality')::int AS area, "
        "count(DISTINCT city) FILTER (WHERE level = 'city')::int AS cities FROM published.market_card WHERE "
        + _SLUG_SQL.format(col="state")
        + " = %s",
        st,
    )[0]
    listings = q(
        conn,
        "SELECT listing_type, segment, n, usable FROM published.state_listing_totals WHERE "
        + _SLUG_SQL.format(col="state")
        + " = %s ORDER BY listing_type DESC, segment DESC",
        st,
    )
    city_totals = q(
        conn,
        "SELECT city, n, usable FROM published.city_listing_totals WHERE "
        + _SLUG_SQL.format(col="state")
        + " = %s ORDER BY usable DESC, city",
        st,
    )
    jantri = q(
        conn,
        "SELECT rows, villages, districts, as_of FROM published.jantri_coverage WHERE %s = 'gujarat'",
        st,
    )
    return {
        "state": state,
        # every distinct listing identity by type; usable = feeds the ranges
        "listings": [dict(r) for r in listings],
        # exact usable listings per city (not a sum of the suppressed mix groups)
        "city_totals": [dict(r) for r in city_totals],
        # government land rates: context only, never a market price
        "jantri": dict(jantri[0]) if jantri and jantri[0]["rows"] else None,
        # total = all published ranges; city / area split by level; cities = distinct cities with a city range
        "ranges": dict(ranges),
        "type_mix": [dict(r) for r in mix],
        "bhk_mix": [dict(r) for r in bhk],
        "completion_years": [dict(r) for r in years],
        "count_kind": "listings (type and BHK mix); projects, not units (completion years)",
        "min_group": 5,
    }


@router.get("/cities/{city}/localities")
def city_localities(
    city: str,
    conn: Conn,
    type: Ptype = "flat",
    sort: Literal["name", "projects", "pipeline"] = "name",
    q_: Annotated[str | None, Query(alias="q", max_length=60)] = None,
) -> dict:
    sql = _CARD_SQL + "WHERE " + _SLUG_SQL.format(col="c.city") + " = %(city)s"
    params: dict = {"city": slug(city), "ptype": type}
    if q_:
        sql += " AND c.name ILIKE %(like)s"
        params["like"] = _like(q_)
    order = {
        "name": "c.name",
        "projects": "c.projects_total DESC NULLS LAST, c.name",
        "pipeline": "c.projects_future_completion DESC NULLS LAST, c.name",
    }[sort]
    cards = q(conn, sql + " ORDER BY " + order, params)
    gate = _city_gate(conn, slug(city))
    if not cards and not q_:
        raise HTTPException(404, "unknown city")
    return {
        "city": cards[0]["city"] if cards else None,
        "type": type,
        "localities": [card_summary(c) for c in cards],
        "city_gate": gate,
    }


def _rows_by(conn, sql: str, params) -> list[dict]:
    return [{"key": r["k"], "projects": r["n"]} for r in q(conn, sql, params)]


@router.get("/localities/{locality_slug}")
def locality_page(
    locality_slug: str,
    conn: Conn,
    type: Ptype = "flat",
    city: Annotated[str | None, Query(max_length=60)] = None,
) -> dict:
    card = _cards(conn, [locality_slug], city, type)[0]
    where = "WHERE city = %s AND locality_slug = %s"
    keys = (card["city"], card["slug"])
    projects = q(
        conn,
        "SELECT * FROM published.project_public "
        + where
        + " ORDER BY start_date DESC NULLS LAST, entity_id LIMIT 20",
        keys,
    )
    series = q(
        conn,
        "SELECT * FROM published.city_index WHERE (city = %s OR level = 'country') "
        "AND measure IN ('rbi_hpi', 'nhb_residex') ORDER BY measure, base, level, as_of",
        (card["city"],),
    )
    body = card_summary(card)
    body.update(
        state=card["state"],
        rera_as_of=card["rera_as_of"],
        price_as_of=card["price_as_of"],
        # every property type's price card, so a locality whose only range is a house or plot range is not shown as "Tracking"
        price_by_type={
            t: price_number(_cards(conn, [locality_slug], city, t)[0])
            for t in ("flat", "house", "plot")
        },
        city_gate=_city_gate(conn, slug(card["city"])),
        series=[
            {"scope": "india" if r["level"] == "country" else "city", **index_number(r)}
            for r in series
        ],
        supply_by_start_year=_rows_by(
            conn,
            "SELECT extract(year FROM start_date)::int AS k, count(*) AS n "
            "FROM published.project_public "
            + where
            + " AND start_date IS NOT NULL GROUP BY 1 ORDER BY 1",
            keys,
        ),
        supply_by_completion_year=_rows_by(
            conn,
            "SELECT extract(year FROM completion_date)::int AS k, count(*) AS n "
            "FROM published.project_public "
            + where
            + " AND completion_date IS NOT NULL GROUP BY 1 ORDER BY 1",
            keys,
        ),
        types=_rows_by(
            conn,
            "SELECT ptype AS k, count(*) AS n FROM published.project_public "
            + where
            + " AND ptype IS NOT NULL GROUP BY 1 ORDER BY 2 DESC, 1",
            keys,
        ),
        new_projects=[_project_brief(p) for p in projects],
        count_kind="projects",
    )
    return body


DECLARED_LABEL = "promoter-declared unit-price bounds (verify in register)"
SWAPPED_NOTE = "source listed these in reverse order; reordered"


def _declared_unit_price(p: dict) -> dict:
    """Declared bounds, always with their quality. Never an asking price or a total cost."""
    out = {
        "declared_unit_price_min": _int(p["declared_unit_price_min"]),
        "declared_unit_price_max": _int(p["declared_unit_price_max"]),
        "label": DECLARED_LABEL,
        "price_quality": p["price_quality"],
        "bounds_swapped": p["bounds_swapped"],
    }
    if p["bounds_swapped"]:
        out["quality_note"] = SWAPPED_NOTE
    return out


def _project_brief(p: dict) -> dict:
    return {
        "entity_id": p["entity_id"],
        "name": p["name"],
        "reg_no": p["reg_no"],
        "ptype": p["ptype"],
        "start_date": p["start_date"],
        "completion_date": p["completion_date"],
        "declared_unit_price": _declared_unit_price(p),
    }


@router.get("/projects/{entity_id}")
def project(entity_id: int, conn: Conn) -> dict:
    rows = q(conn, "SELECT * FROM published.project_public WHERE entity_id = %s", (entity_id,))
    if not rows:
        raise HTTPException(404, "unknown project")
    p = rows[0]
    milestones = [
        {"date": p[k], "label": label, "source": "register"}
        for k, label in (
            ("start_date", "Declared start"),
            ("completion_date", "Declared completion"),
        )
        if p[k]
    ]
    return {
        **_project_brief(p),
        "address": p["address"],
        "district": p["district"],
        "taluka": p["taluka"],
        "pin_code": p["pin_code"],
        "city": p["city"],
        "locality_slug": p["locality_slug"],
        "milestones": milestones,
    }


@router.get("/compare")
def compare(
    conn: Conn,
    areas: Annotated[str, Query(min_length=1, max_length=200)],
    type: Ptype = "flat",
    city: Annotated[str | None, Query(max_length=60)] = None,
) -> dict:
    slugs = [s.strip() for s in areas.split(",") if s.strip()]
    if not 1 <= len(slugs) <= 3:
        raise HTTPException(422, "compare takes 1 to 3 areas")
    return {"type": type, "areas": [card_summary(c) for c in _cards(conn, slugs, city, type)]}


@router.get("/search")
def search(conn: Conn, q_: Annotated[str, Query(alias="q", min_length=2, max_length=60)]) -> dict:
    pattern = _like(q_)
    cities = q(
        conn,
        "SELECT name, state FROM ("
        "SELECT DISTINCT city AS name, state FROM published.city_index WHERE level = 'city' AND city ILIKE %s "
        "UNION SELECT DISTINCT city, state FROM published.locality_card WHERE city ILIKE %s"  # a city with localities but no index (GIFT City)
        ") t ORDER BY 1 LIMIT 10",
        (pattern, pattern),
    )
    places = q(
        conn,
        "SELECT DISTINCT name, slug, city, state FROM published.locality_card WHERE name ILIKE %s "
        "ORDER BY name LIMIT 10",
        (pattern,),
    )
    states = q(
        conn,
        "SELECT DISTINCT state AS name FROM published.city_index WHERE level = 'city' AND state ILIKE %s ORDER BY 1 LIMIT 10",
        (pattern,),
    )
    results = (
        (
            [{"type": "country", "name": "India", "url": "/"}]
            if len(q_.strip()) >= 3 and q_.strip().lower() in "india"
            else []
        )
        + [{"type": "state", "name": st["name"], "url": f"/{slug(st['name'])}"} for st in states]
        + [
            {"type": "city", "name": c["name"], "url": f"/{slug(c['state'])}/{slug(c['name'])}"}
            for c in cities
        ]
        + [
            {
                "type": "locality",
                "name": p["name"],
                "url": f"/{slug(p['state'])}/{slug(p['city'])}/{p['slug']}",
            }
            for p in places
        ]
    )
    if not results:
        results = _fuzzy_search(conn, q_)
    # exact name matches first, then the broader levels before the narrower ones (country, state, city, locality); order within a level is kept
    rank = {"country": 0, "state": 1, "city": 2, "locality": 3}
    want = q_.strip().lower()
    results.sort(key=lambda r: (0 if r["name"].lower() == want else 1, rank[r["type"]]))
    return {"results": results}


def _fuzzy_search(conn: Conn, text: str) -> list[dict]:
    """No substring hit: try spelling variants (Wadaj / Vadaj, Kubernagr / Kubernagar). Folded matches are the same name
    spelled differently; review matches are only suggestions and are flagged so the page lists them instead of jumping."""
    out: list[dict] = []
    for st in q(conn, "SELECT DISTINCT state AS name FROM published.city_index WHERE level = 'city'", ()):
        m = match_name(text, st["name"])
        if m != "none":
            out.append({"type": "state", "name": st["name"], "url": f"/{slug(st['name'])}", "match": m})
    for c in q(conn, "SELECT DISTINCT city AS name, state FROM published.locality_card", ()):
        m = match_name(text, c["name"])
        if m != "none":
            out.append({"type": "city", "name": c["name"], "url": f"/{slug(c['state'])}/{slug(c['name'])}", "match": m})
    for p in q(conn, "SELECT DISTINCT name, slug, city, state FROM published.locality_card", ()):
        m = match_name(text, p["name"])
        if m != "none":
            out.append({"type": "locality", "name": p["name"], "url": f"/{slug(p['state'])}/{slug(p['city'])}/{p['slug']}", "match": m})
    out.sort(key=lambda r: 0 if r["match"] == "folded" else 1)
    return out[:10]


def _lens_area(card: dict, budget: int) -> dict:
    card = as_range(card)
    base = {"slug": card["slug"], "name": card["name"]}
    if card["tier"] == "updating":
        return {**base, "status": "updating", "message": "Updating this area"}
    if card["tier"] == "coming_soon":
        return {**base, "status": "tracking", "message": "Tracking this area"}
    low, high = _int(card["low"]), _int(card["high"])
    if (
        not low or not high or low <= 0 or high <= 0
    ):  # a degenerate range can never size a budget (and must never divide by zero)
        return {**base, "status": "tracking", "message": "Tracking this area"}
    step = BUDGET_STEP
    return {
        **base,
        "status": card["tier"],
        "size_sqft_range": {
            "low": math.floor(budget / high / step) * step,
            "high": math.ceil(budget / low / step) * step,
        },
        "price_range": {"low": low, "high": high, "unit": "inr_per_sqft"},
        "evidence": EVIDENCE[card["tier"]],
        "area_basis": card[
            "area_basis"
        ],  # "unknown" = area measure not stated: an indicative range (never pooled with a known basis)
        "indicative": card["area_basis"] == "unknown" or (card.get("families_used") or 0) < 2,
        "as_of": card["price_as_of"],
        "date_basis": card["date_basis"],
    }


_SIZE_BASES = ("carpet", "built_up", "super_built_up")


def _typical_sizes(conn, slug_: str, city: str | None, ptype: str, budget: int) -> list[dict]:
    """Size the budget against each stated area measure's typical per-sqft band (middle 80 percent of listings, n >= 20).

    One line per basis: carpet, built-up and super built-up are never mixed or converted. Empty when no typical band exists,
    in which case the page keeps the full-range result above.
    """
    rows = q(
        conn,
        "SELECT area_basis, typical_low, typical_high, n_listings, price_as_of FROM published.market_card "
        "WHERE level = 'locality' AND slug = %s AND (%s::text IS NULL OR "
        + _SLUG_SQL.format(col="city")
        + " = %s) "
        "AND listing_type = 'sale' AND segment = 'residential' AND ptype = %s AND price_unit = 'per_sqft' "
        "AND area_basis = ANY(%s) AND typical_low > 0 AND typical_high > 0",
        (slug_, city, slug(city) if city else None, ptype, list(_SIZE_BASES)),
    )
    step = BUDGET_STEP
    out = [
        {
            "area_basis": r["area_basis"],
            "size_sqft": {
                "low": math.floor(budget / float(r["typical_high"]) / step) * step,
                "high": math.ceil(budget / float(r["typical_low"]) / step) * step,
            },
            "price_typical": {
                "low": _int(r["typical_low"]),
                "high": _int(r["typical_high"]),
                "unit": "inr_per_sqft",
            },
            "n_listings": r["n_listings"],
            "as_of": r["price_as_of"],
        }
        for r in rows
    ]
    return sorted(out, key=lambda x: _SIZE_BASES.index(x["area_basis"]))


def _lens_assumptions(ptype: str, bases: list[str | None]) -> list[str]:
    """Short and plain: no source or method talk (that lives on the method page)."""
    lines = [f"Based on asking prices for {ptype}s, shown as ranges."]
    if "unknown" in bases:
        lines.append("Indicative range where the area measure is not clear.")
    lines.append("No stamp duty, registration, GST, loan or forecast is included.")
    return lines


@router.get("/budget-lens")
def budget_lens(
    conn: Conn,
    budget_inr: Annotated[int, Query(gt=0, le=10**11)],
    areas: Annotated[str, Query(min_length=1, max_length=200)],
    type: Ptype = "flat",
    city: Annotated[str | None, Query(max_length=60)] = None,
) -> dict:
    slugs = [s.strip() for s in areas.split(",") if s.strip()]
    if not 1 <= len(slugs) <= 3:
        raise HTTPException(422, "the Budget lens takes 1 to 3 areas")
    cards = _cards(conn, slugs, city, type)
    return {
        "budget_inr": budget_inr,
        "type": type,
        "areas": [
            {
                **_lens_area(c, budget_inr),
                "typical_sizes": _typical_sizes(conn, c["slug"], city, type, budget_inr),
            }
            for c in cards
        ],
        "assumptions": _lens_assumptions(
            type, [c.get("area_basis") for c in map(as_range, cards) if c["tier"] == "range"]
        ),
    }


BOOKED_SHARE_MIN_PROJECTS = (
    5  # below this a booked share reads as more than it is; counts stay visible
)


def _utc(ts) -> str | None:
    return ts.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if ts else None


@router.get("/supply/units/{level}/{scope:path}")
@_memo
def unit_supply(level: Literal["district", "locality"], scope: str, conn: Conn) -> dict:
    """Units declared in GujRERA filings for a district ('ahmedabad') or a reviewed locality ('ahmedabad/bopal').

    Unknown is not zero: a scope with no filing lines returns empty lists and null coverage. Small groups come back
    with low_coverage = true; the booked share is withheld under BOOKED_SHARE_MIN_PROJECTS valid projects.
    The date is the source's collection finish (collected_through), never our load time.
    """
    sid = "/".join(slug(p) for p in scope.split("/"))
    key = (level, sid)
    mix = q(
        conn,
        "SELECT unit_class, projects, units, scope_projects, low_coverage, collected_through FROM published.unit_mix "
        "WHERE scope_level = %s AND scope_id = %s ORDER BY units DESC, unit_class",
        key,
    )
    if not mix:
        return {
            "level": level,
            "scope": sid,
            "collected_through": None,
            "low_coverage": None,
            "coverage": None,
            "mix": [],
            "due": [],
            "booking": None,
        }
    due = q(
        conn,
        "SELECT year, units, projects FROM published.unit_due_year WHERE scope_level = %s AND scope_id = %s "
        "ORDER BY year",
        key,
    )
    b = q(
        conn,
        "SELECT projects_valid, projects_zero, projects_over, projects_none, booked, total "
        "FROM published.unit_booking WHERE scope_level = %s AND scope_id = %s",
        key,
    )
    booking = dict(b[0]) if b else None
    if booking is not None:
        enough = booking["projects_valid"] >= BOOKED_SHARE_MIN_PROJECTS and booking["total"] > 0
        booking["share"] = booking["booked"] / booking["total"] if enough else None
    if level == "district":
        cov = q(
            conn,
            "SELECT projects_with_units, registry_projects, placed_projects FROM published.unit_coverage "
            "WHERE " + _SLUG_SQL.format(col="district") + " = %s",
            (sid,),
        )
        coverage = dict(cov[0]) if cov else None
    else:
        coverage = {"projects": mix[0]["scope_projects"]}
    return {
        "level": level,
        "scope": sid,
        "collected_through": _utc(
            max(r["collected_through"] for r in mix if r["collected_through"])
            if any(r["collected_through"] for r in mix)
            else None
        ),
        "low_coverage": mix[0]["low_coverage"],
        "coverage": coverage,
        "mix": [
            {"unit_class": r["unit_class"], "projects": r["projects"], "units": r["units"]}
            for r in mix
        ],
        "due": due,
        "booking": booking,
    }


PLANNING_NOTICE_CITIES = {"ahmedabad"}  # AUDA documents concern the Ahmedabad development area only


@router.get("/context/planning-notices")
def planning_notices(conn: Conn, city: Annotated[str, Query(max_length=60)]) -> dict:
    """Dated links to AUDA documents. No excerpt and no area claim: the PDF text extraction is not reliable."""
    if slug(city) not in PLANNING_NOTICE_CITIES:
        return {"items": []}
    rows = q(
        conn,
        "SELECT source, url, file_name, scheme, observed_at FROM published.planning_notice "
        "ORDER BY observed_at DESC, url",
    )
    return {"items": [{**r, "observed_at": _utc(r["observed_at"])} for r in rows]}


@router.get("/bhk/{level}/{scope:path}")
def bhk_bands(level: Literal["city", "locality"], scope: str, conn: Conn) -> dict:
    """Asking-price bands by BHK for flats and houses, scoped like the public URLs: city 'gujarat/ahmedabad', reviewed area
    'gujarat/ahmedabad/bopal'. State is always part of the match (two states may share a city or area name).

    Groups of 2-4 listings carry limited = true (exact n and observed min-max only); unknown scope = empty, never zero.
    """
    parts = [slug(p) for p in scope.split("/")]
    sid = "/".join(parts)
    want = 2 if level == "city" else 3
    rows = []
    if len(parts) == want:
        where = (
            "level = %s AND "
            + _SLUG_SQL.format(col="state")
            + " = %s AND "
            + _SLUG_SQL.format(col="city")
            + " = %s"
            + (" AND slug = %s" if level == "locality" else "")
        )
        rows = q(
            conn,
            "SELECT * FROM published.bhk_band WHERE "
            + where
            + " ORDER BY listing_type, ptype, bhk",
            (level, *parts),
        )
    out: dict = {"level": level, "scope": sid, "as_of": None, "sale": {}, "rent": {}}
    for r in rows:
        out[r["listing_type"]].setdefault(r["ptype"], []).append(
            {
                "bhk": r["bhk"],
                "n_listings": r["n_listings"],
                "limited": r["limited"],
                "low": float(r["low"]),
                "high": float(r["high"]),
                "typical_low": float(r["typical_low"]) if r["typical_low"] is not None else None,
                "typical_high": float(r["typical_high"]) if r["typical_high"] is not None else None,
                # each group's own collection date; the top-level as_of is page context only
                "price_as_of": r["price_as_of"].isoformat() if r["price_as_of"] else None,
            }
        )
        d = r["price_as_of"].isoformat() if r["price_as_of"] else None
        out["as_of"] = max(filter(None, [out["as_of"], d]), default=None)
    return out


@router.get("/datasets")
def datasets(conn: Conn) -> dict:
    """What datasets exist: the catalog written at publish time (no staging detail)."""
    return {
        "datasets": q(
            conn,
            "SELECT id, title, grain, geo_keys, fields, source, as_of, caveats FROM published.dataset_catalog ORDER BY id",
        )
    }


@router.get("/datasets/{dataset_id}")
def dataset(
    dataset_id: str,
    conn: Conn,
    state: str | None = None,
    city: str | None = None,
    district: str | None = None,
    limit: int = 2000,
    offset: int = 0,
) -> dict:
    """One catalogued dataset, read only through its published view. Optional state/city/district scope (matched on slugs); a filter the dataset
    does not support is a 400, never silently ignored. Rows come in a fixed order (the catalogued field order) and are paged with limit/offset."""
    meta = q(
        conn,
        "SELECT id, title, grain, geo_keys, fields, view_name, source, as_of, caveats FROM published.dataset_catalog WHERE id = %s",
        (dataset_id,),
    )
    if not meta or not re.fullmatch(r"[a-z_]+", meta[0]["view_name"]):
        raise HTTPException(404, "unknown dataset")
    m = meta[0]
    view = m.pop("view_name")
    where, params = [], []
    for col, val in (("state", state), ("city", city), ("district", district)):
        if not val:
            continue
        if col not in (m["geo_keys"] or []):
            raise HTTPException(400, f"dataset {dataset_id} cannot be filtered by {col}")
        where.append(f"regexp_replace(lower({col}), '[^a-z0-9]+', '-', 'g') = %s")
        params.append(slug(val))
    cond = (" WHERE " + " AND ".join(where)) if where else ""
    order = [
        f["name"]
        for f in (m["fields"] or [])
        if re.fullmatch(r"[a-z_0-9]+", str(f.get("name", "")))
    ]
    order_sql = (" ORDER BY " + ", ".join(order)) if order else " ORDER BY 1"
    lim, off = max(1, min(limit, 5000)), max(0, offset)
    total = q(conn, f"SELECT count(*) AS n FROM published.{view}{cond}", tuple(params))[0]["n"]
    rows = q(
        conn,
        f"SELECT * FROM published.{view}{cond}{order_sql} LIMIT %s OFFSET %s",
        (*params, lim, off),
    )
    out = {**m, "rows": rows, "returned": len(rows), "total": total, "offset": off, "limit": lim}
    cov_view = {
        "city_listing_summary": "city_listing_coverage",
        "gujarat_listing_summary": "gujarat_listing_coverage",
        "gujrera_pipeline_summary": "gujrera_pipeline_coverage",
        "jantri_village_rate": "jantri_village_coverage",
    }.get(view)
    if (
        cov_view
    ):  # the exclusion receipt travels with the summaries so n is never read as portal coverage
        order_cov = {
            "city_listing_summary": "source_platform, transaction_type, as_of",
            "gujrera_pipeline_summary": "district",
            "jantri_village_rate": "district",
        }.get(view, "source_platform, city, transaction_type, segment")
        out["coverage"] = q(
            conn, f"SELECT * FROM published.{cov_view}{cond} ORDER BY {order_cov}", tuple(params)
        )
    return out


@router.get("/developers/research")
def developer_research(
    conn: Conn,
    id: Annotated[str, Query(min_length=3, max_length=200)],
    district: Annotated[str, Query(min_length=2, max_length=80)],
) -> dict:
    """What MacPc has collected about one builder (website and group, past and planned projects, dated and linked mentions).

    Empty parts are returned empty, never a 404: the profile page says "not collected yet". Mentions come only from published.developer_mention, which
    withholds a builder with fewer than 5 mentions or fewer than 2 sources. No contact detail exists in these tables.
    """
    key = (id, district)
    web = q(conn, "SELECT website_url, founded_year, group_name, summary, source_url, fetched_at FROM published.developer_web WHERE developer_id = %s AND district = %s", key)
    projects = q(
        conn,
        "SELECT project_key, project_name, city, status, units_total, units_sold, units_built, area_planned_sqft, area_built_sqft, area_sold_sqft, source_url, as_of "
        "FROM published.developer_project_ext WHERE developer_id = %s AND district = %s ORDER BY as_of DESC, project_name LIMIT 200",
        key,
    )
    mentions = q(
        conn,
        "SELECT source_site, url, mentioned_on, excerpt, topic, polarity FROM published.developer_mention WHERE developer_id = %s AND district = %s "
        "ORDER BY mentioned_on DESC, url LIMIT 12",
        key,
    )
    return {"web": web[0] if web else None, "projects": projects, "mentions": mentions}
