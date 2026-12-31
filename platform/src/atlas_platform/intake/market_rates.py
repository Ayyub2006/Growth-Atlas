"""Asking-rate benchmarks for city pages, from two public listing feeds delivered as reference tables. One tidy row per feed x place x kind x segment x
period (ext_macpc.market_rate). Pure: no I/O. Anonymous by design: no row, label or source line carries a feed or site name or a feed URL.
Rules: a place attaches only on an exact/folded name match (never "review"); an identical repeated row collapses to one; a figure that cannot be a real
rate (a rent per sq ft that is the same on every row, a "project rate" under Rs 1,000 per sq ft) is dropped and counted, never shown."""

from __future__ import annotations

import re
from dataclasses import dataclass

from atlas_platform.intake.merge_context import _Canon, _num

FEED_MB = "A"  # the feed whose tables are already tidy (city, locality, quarter, low/avg/high)
MIN_PROJECT_RATE = 1000.0  # Rs per sq ft: below this a "project rate" is another metric under the same heading


@dataclass(frozen=True)
class Rate:
    feed: str
    state: str
    city: str
    locality: str
    kind: str  # locality_rate | locality_series | city_rate | micro_rate | type_rate | status_rate | project_rate | rent_unit | rent_sqft
    segment: str
    period: str
    low: float | None
    avg: float | None
    high: float | None
    change_pct: float | None
    n: int | None
    name: str
    unit: str


def _quarter(q: str) -> str:
    m = re.match(r"^([A-Za-z]{3}-[A-Za-z]{3})'(\d{2})$", (q or "").strip())
    return f"{m.group(1)} 20{m.group(2)}" if m else (q or "").strip()


def sy_rows(triples: list[dict]) -> list[tuple[int, str, dict]]:
    """Staged (table_index, table_title, row_number, column, value) triples -> one dict per row, in table then row order."""
    by: dict = {}
    for t in triples:
        by.setdefault((int(t["table_index"]), t["table_title"], int(t["row_number"])), {})[t["column"]] = t["value"]
    return [(ti, title, row) for (ti, title, _), row in sorted(by.items(), key=lambda kv: (kv[0][0], kv[0][2]))]


def _title_city(title: str) -> str:
    if "gift city" in title.lower():
        return "GIFT City"
    if " in " in title:
        return title.rsplit(" in ", 1)[-1].strip()
    return title.split(" Property")[0].strip()


def _mk(feed, place, kind, locality="", segment="", period="", low=None, avg=None, high=None, change=None, n=None, name="", unit="Rs/sq ft") -> Rate:
    return Rate(feed, place[0], place[1], locality, kind, segment, period, low, avg, high, change, n, name, unit)


def _mb(c, mb: dict) -> list[Rate]:
    out, period = [], {}
    for r in mb.get("cards", []):
        place = c.city(r.get("city", ""))
        if place and r.get("period"):
            period[(place[1], r.get("locality", ""))] = r["period"].strip()
    for r in mb.get("types", []):
        place, avg = c.city(r.get("city", "")), _num(r.get("avg"))
        if place and r.get("locality") and avg is not None:
            loc = r["locality"].strip()
            out.append(_mk(FEED_MB, place, "locality_rate", loc, (r.get("property_type") or "").strip(), period.get((place[1], loc), ""),
                           _num(r.get("low")), avg, _num(r.get("high")), _num(r.get("qoq_pct"))))
    for r in mb.get("series", []):
        place, avg = c.city(r.get("city", "")), _num(r.get("avg"))
        if place and r.get("locality") and avg is not None:
            out.append(_mk(FEED_MB, place, "locality_series", r["locality"].strip(), (r.get("page_type") or "").strip(), _quarter(r.get("quarter", "")),
                           _num(r.get("low")), avg, _num(r.get("high"))))
    return out


def _sy(c, feed: str, triples: list[dict]) -> list[Rate]:
    rows = sy_rows(triples)
    rental_sqft: dict = {}
    for ti, title, r in rows:
        if "rental" in title.lower() and r.get("Rate (₹/Sq.Ft)") not in (None, "-") and not r.get("Unit Type"):
            rental_sqft.setdefault((ti, title), set()).add(r["Rate (₹/Sq.Ft)"])
    out = []
    for ti, title, r in rows:
        place = c.city(_title_city(title))
        if not place:
            continue
        rate, chg = _num(r.get("Rate (₹/Sq.Ft)")), _num(r.get("Change %"))
        rental = "rental" in title.lower()
        if "Quarter" in r and "City Rate" in r and _num(r["City Rate"]) is not None:
            out.append(_mk(feed, place, "city_rate", "", "", r["Quarter"].strip(), avg=_num(r["City Rate"])))
        elif "Unit Type" in r and _num(r.get("Rate (₹)")) is not None:
            out.append(_mk(feed, place, "rent_unit", "", r["Unit Type"].strip(), "", avg=_num(r["Rate (₹)"]), unit="Rs/month"))
        elif rate is None:
            continue
        elif rental:
            if len(rental_sqft.get((ti, title), ())) > 1:  # one value on every row is a placeholder, not a rent
                out.append(_mk(feed, place, "rent_sqft", (r.get("MicroMarket") or r.get("Locality") or "").strip(),
                               (r.get("Property Type") or "").strip(), "", avg=rate, change=chg, unit="Rs/sq ft/month"))
        elif "Project Name" in r:
            if rate >= MIN_PROJECT_RATE:
                name, _, loc = r["Project Name"].rpartition(", ")
                out.append(_mk(feed, place, "project_rate", loc.strip(), "", "", avg=rate, change=chg, name=(name or loc).strip()))
        elif "Micro Market" in r or "Location" in r:
            out.append(_mk(feed, place, "micro_rate", (r.get("Micro Market") or r.get("Location")).strip(), "", "", avg=rate, change=chg))
        elif "Type" in r:
            out.append(_mk(feed, place, "type_rate", "", r["Type"].strip(), "", avg=rate, change=chg))
        elif "Status" in r:
            out.append(_mk(feed, place, "status_rate", "", r["Status"].strip(), "", avg=rate, change=chg, n=int(_num(r.get("No of Project")) or 0) or None))
    return out


FEED_LISTINGS = "L"  # rates computed here from delivered listing extracts (not read from a published rate table)
MIN_LISTINGS = 5  # fewer listings than this is an anecdote, not a rate
_SEGMENTS = (("Plot or land", ("plot", "land")), ("Villa or bungalow", ("villa", "bungalow")), ("Farmhouse", ("farm",)), ("Warehouse or industrial", ("warehouse", "industrial", "godown")),
             ("Office", ("office",)), ("Shop or showroom", ("shop", "showroom", "retail")), ("Other commercial", ("commercial",)), ("Apartment", ("apartment", "flat", "bhk", "residential")))


def segment(property_type: str, sub_type: str) -> str:
    """One property class from the two descriptive columns: the first rule whose word appears in either wins; none = 'Other'."""
    t = f"{property_type} {sub_type}".lower()
    return next((name for name, words in _SEGMENTS if any(w in t for w in words)), "Other")


def _pct(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    i = (len(xs) - 1) * q
    lo = int(i)
    return xs[lo] + (xs[min(lo + 1, len(xs) - 1)] - xs[lo]) * (i - lo)


def _listings(c, rows: list[dict]) -> list[Rate]:
    """Asking rate per sq ft by property class, per locality and per city (locality ''), from delivered listing rows: p25, median, p75 and the count.
    Only the price per sq ft is read (never a seller, URL, title or contact); a row with no usable rate (below Rs 50 or above Rs 500,000 per sq ft) is skipped."""
    by: dict = {}
    for r in rows:
        place, v = c.city(r.get("city", "")), _num(r.get("price_per_sqft"))
        if not place or v is None or not 50 <= v <= 500_000:
            continue
        seg = segment(r.get("property_type", ""), r.get("sub_type", ""))
        loc = (r.get("locality") or "").strip()
        by.setdefault((place, "", seg), []).append(v)
        if loc:
            by.setdefault((place, loc, seg), []).append(v)
    return [_mk(FEED_LISTINGS, place, "listing_rate", loc, seg, "latest", _pct(v, 0.25), _pct(v, 0.5), _pct(v, 0.75), n=len(v))
            for (place, loc, seg), v in by.items() if len(v) >= MIN_LISTINGS]


def build_rates(canon, mb: dict, sy: dict[str, list[dict]], listings: list[dict] | None = None) -> list[Rate]:
    """canon = [(state, city)] of pages that exist; mb = {cards, types, series: [row dict]}; sy = {feed key: staged triples}. First row per key wins."""
    c, out, seen = _Canon(canon), [], set()
    rows = _mb(c, mb)
    for feed, triples in sy.items():
        rows += _sy(c, feed, triples)
    rows += _listings(c, listings or [])
    for r in rows:
        k = (r.feed, r.state, r.city, r.locality, r.kind, r.segment, r.period, r.name)
        if k not in seen:
            seen.add(k)
            out.append(r)
    return out


# ---- merge (the only I/O): staged reference tables of one drop -> ext_macpc.market_rate -------------------------------------------------------------
_MB_TABLES = {"cards": ("reference_magicbricks_rates_city_locality_rate_cards", ("city", "locality", "avg", "qoq_pct", "low", "high", "period")),
              "types": ("reference_magicbricks_rates_locality_type_rates", ("city", "locality", "property_type", "avg", "qoq_pct", "low", "high")),
              "series": ("reference_magicbricks_rates_locality_quarter_series", ("city", "locality", "page_type", "quarter", "avg", "low", "high"))}
_SY_PREFIX = "reference_squareyards_rates_"
_LISTING_TABLES = ("reference_provided_atlas_complete_gujarat_listings", "reference_provided_new_platforms_gujarat_listings")
_LISTING_COLS = ("city", "locality", "property_type", "sub_type", "price_per_sqft")
_SY_COLS = ("table_index", "table_title", "row_number", "column", "value")


def merge_market_rates(conn, schema: str, drop_id: str) -> int:
    """Rebuild this drop's asking-rate rows from the rate reference tables it staged. Returns the row count. Idempotent per drop; one transaction."""
    from atlas_platform.intake.merge_context import _check_reference, _rows
    from atlas_platform.intake.stage import validate_schema

    validate_schema(schema)
    staged = [r[0] for r in conn.execute("SELECT staging_table FROM intake.receipt WHERE drop_id = %s", (drop_id,)).fetchall()]
    mb_have = {k: t for k, (t, _) in _MB_TABLES.items() if t in staged}
    sy_have = sorted(t for t in staged if t.startswith(_SY_PREFIX))
    lst_have = [t for t in _LISTING_TABLES if t in staged]
    if not mb_have and not sy_have and not lst_have:
        raise ValueError(f"refusing to publish: drop {drop_id} staged none of the rate reference tables")
    _check_reference(conn, schema, drop_id, [*mb_have.values(), *sy_have, *lst_have])
    canon = [(r[0], r[1]) for r in conn.execute("SELECT DISTINCT st.name, c.name FROM area c JOIN area st ON st.id = c.parent_id "
                                               "WHERE c.level = 'city' AND st.level = 'state'").fetchall()]
    mb = {k: _rows(conn, schema, t, _MB_TABLES[k][1]) for k, t in mb_have.items()}
    listings = [r for t in lst_have for r in _rows(conn, schema, t, _LISTING_COLS)]
    sy = {f"B{i}": _rows(conn, schema, t, _SY_COLS) for i, t in enumerate(sy_have, 1)}
    rates = build_rates(canon, mb, sy, listings)

    def lit(x):
        return "NULL" if x is None else repr(float(x))

    steps = [("DELETE FROM ext_macpc.market_rate WHERE drop_id = %s", (drop_id,))]
    for r in rates:
        steps.append(("INSERT INTO ext_macpc.market_rate (drop_id, feed, state, city, locality, kind, segment, period, name, low, avg, high, change_pct, n, unit) "
                      "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, " + ", ".join([lit(r.low), lit(r.avg), lit(r.high), lit(r.change_pct), "NULL" if r.n is None else str(int(r.n))]) + ", %s)",
                      (drop_id, r.feed, r.state, r.city, r.locality, r.kind, r.segment, r.period, r.name, r.unit)))
    first = next(iter([*mb_have.values(), *sy_have, *lst_have]))
    steps.append(("UPDATE intake.receipt SET note = COALESCE(note || '; ', '') || %s WHERE drop_id = %s AND staging_table = %s",
                  (f"market rates: {len(rates)} rows", drop_id, first)))
    if hasattr(conn, "script"):
        conn.script(steps)
    else:
        with conn.transaction():
            for sql, params in steps:
                conn.execute(sql, params)
    return len(rates)
