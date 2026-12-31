"""Admin read reports over the analytics tables. Pure reads; bots are excluded everywhere.

Visitor counts: a "visitor" is a distinct DAILY anonymous id. DNT/GPC events carry no id, so they
count as events and page views only and are never in a visitor figure (`VISITORS_NOTE`). The cohort
report is the one place that follows people across days, and it uses consented ids only.
"""

from datetime import date, timedelta

import psycopg

from atlas_platform.analytics import identity

VISITORS_NOTE = (
    "visitors = distinct daily anonymous ids, summed over days (visit-days, not people). "
    "Do-Not-Track and Global-Privacy-Control events are aggregated at ingest and appear only "
    "in /dnt-events, as event counts."
)
_DIMENSIONS = {
    "page": "page_path",
    "area": "area_path",
    "source": "source",
    "device": "device",
}
# Weights of the locality interest index: what a signal says about intent to buy or rent there.
# A visitor-day contributes its strongest signal, capped at INDEX_CAP.
INDEX_CAP = 5  # the most one visitor-day can add to an area's score
INDEX_MIN_VISITOR_DAYS = 20  # below this an area's index is withheld (insufficient_data)
INDEX_WEIGHTS = {
    "page_view": 1, "map_open": 1, "locality_select": 3, "project_open": 3, "compare_add": 4,
    "save_area": 5, "alert_signup": 5, "lead_form_start": 8, "lead_form_submit": 10,
}  # fmt: skip
LIMIT = 50
DNT_MIN_CELL = 5  # DNT/GPC cells under this many events are hidden (small-cell guard)


def _since(days: int, today: date | None) -> date:
    return (today or identity.today_ist()) - timedelta(days=days - 1)


def traffic(conn: psycopg.Connection, by: str, days: int, today: date | None = None) -> list[dict]:
    """Page views by page, area, source or device, from the daily rollup."""
    col = _DIMENSIONS.get(by)
    if col is None:
        raise ValueError(f"unknown dimension {by!r}")
    rows = conn.execute(
        f"SELECT coalesce(nullif({col}, ''), '(none)') AS k, sum(events)::int, sum(visitors)::int "
        "FROM analytics.rollup_day WHERE event_type = 'page_view' AND day >= %s "
        f"GROUP BY k ORDER BY 2 DESC, k LIMIT {LIMIT}",
        (_since(days, today),),
    ).fetchall()
    return [{"key": k, "events": e, "visitors": v} for k, e, v in rows]


def searches(conn: psycopg.Connection, days: int, today: date | None = None) -> dict:
    """Top queries, and the queries that found nothing (a content-gap signal)."""
    since = _since(days, today)
    base = (
        "FROM analytics.event WHERE event_type = 'search' AND NOT is_bot AND day >= %s "
        "AND search_query IS NOT NULL"
    )
    top = conn.execute(
        f"SELECT search_query, count(*)::int {base} GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT {LIMIT}",
        (since,),
    ).fetchall()
    zero = conn.execute(
        "SELECT search_query, count(*)::int, count(*) FILTER (WHERE results = 0)::int "
        f"{base} GROUP BY 1 HAVING count(*) FILTER (WHERE results = 0) > 0 "
        f"ORDER BY 3 DESC, 2 DESC, 1 LIMIT {LIMIT}",
        (since,),
    ).fetchall()
    return {
        "top": [{"query": q, "searches": n} for q, n in top],
        "zero_results": [
            {"query": q, "searches": n, "zero_result_searches": z} for q, n, z in zero
        ],
    }


def funnel(conn: psycopg.Connection, days: int, today: date | None = None) -> list[dict]:
    """Visitors per stage, each stage requiring the one before: visit, area, project, lead form.
    Per day and daily id; a visitor with no id (DNT/GPC) is never counted."""
    row = conn.execute(
        """
        WITH v AS (
          SELECT day, anon_id,
                 bool_or(event_type = 'locality_select' OR area_path IS NOT NULL) AS area,
                 bool_or(event_type = 'project_open') AS project,
                 bool_or(event_type IN ('lead_form_start', 'lead_form_submit')) AS lead
          FROM analytics.event
          WHERE day >= %s AND NOT is_bot AND anon_id IS NOT NULL
          GROUP BY day, anon_id)
        SELECT count(*)::int,
               count(*) FILTER (WHERE area)::int,
               count(*) FILTER (WHERE area AND project)::int,
               count(*) FILTER (WHERE area AND project AND lead)::int
        FROM v
        """,
        (_since(days, today),),
    ).fetchone()
    return [
        {"stage": s, "visitors": n} for s, n in zip(("visit", "area", "project", "lead_form"), row)
    ]


def cohorts(conn: psycopg.Connection, weeks: int, today: date | None = None) -> list[dict]:
    """Return-visit cohorts of CONSENTED persistent ids only: first-seen week, then how many came
    back 1, 2, ... weeks later. First-seen is within the window, so the oldest cohort is a floor."""
    today = today or identity.today_ist()
    start = today - timedelta(weeks=weeks)
    rows = conn.execute(
        """
        WITH v AS (
          SELECT visitor_hash, date_trunc('week', day::timestamp)::date AS wk
          FROM analytics.event
          WHERE visitor_hash IS NOT NULL AND consent = 'granted' AND NOT is_bot AND day >= %s
          GROUP BY 1, 2),
        f AS (SELECT visitor_hash, min(wk) AS c FROM v GROUP BY 1)
        SELECT f.c, (v.wk - f.c) / 7 AS n, count(*)::int
        FROM f JOIN v USING (visitor_hash) GROUP BY 1, 2 ORDER BY 1, 2
        """,
        (start,),
    ).fetchall()
    out: dict[date, dict] = {}
    for cohort, n, count in rows:
        entry = out.setdefault(cohort, {"cohort_week": cohort.isoformat(), "visitors": 0,
                                        "returned": {}})  # fmt: skip
        if n == 0:
            entry["visitors"] = count
        else:
            entry["returned"][str(n)] = count
    return list(out.values())


def vitals(conn: psycopg.Connection, days: int, today: date | None = None) -> list[dict]:
    """Real-user Web Vitals per page: sample count and the 75th percentile (the Core Web Vitals
    pass/fail statistic)."""
    rows = conn.execute(
        "SELECT page_path, vital, count(*)::int, "
        "percentile_cont(0.75) WITHIN GROUP (ORDER BY metric) "
        "FROM analytics.event WHERE event_type = 'web_vital' AND NOT is_bot AND day >= %s "
        f"AND vital IS NOT NULL AND metric IS NOT NULL GROUP BY 1, 2 ORDER BY 3 DESC, 1, 2 "
        f"LIMIT {LIMIT * 3}",
        (_since(days, today),),
    ).fetchall()
    return [{"page": p, "vital": v, "samples": n, "p75": float(p75)} for p, v, n, p75 in rows]


def locality_index(conn: psycopg.Connection, days: int, today: date | None = None) -> list[dict]:
    """EXPERIMENTAL Realty Atlas interest index, hardened against one visitor moving it:
    - the unit is a VISITOR-DAY (one daily anonymous id, or one consented persistent id, per day);
      repeated events of the same type in an area count once, and a visitor-day contributes the
      weight of its strongest signal, capped at INDEX_CAP;
    - the area must match the event's page path (/<area> or below), else the claim is ignored;
    - an area with fewer than INDEX_MIN_VISITOR_DAYS is `insufficient_data` (score and index null);
    - DNT/GPC counts live in another table and never reach this query; bots are excluded.
    Published rows come first, scaled so the top published area is 100."""
    weights = " ".join(f"WHEN '{t}' THEN {w}" for t, w in INDEX_WEIGHTS.items())
    types = ", ".join(f"'{t}'" for t in INDEX_WEIGHTS)
    rows = conn.execute(
        f"""
        WITH vd AS (
          SELECT area_path, day, coalesce(encode(visitor_hash, 'hex'), anon_id) AS vid,
                 least(max(CASE event_type {weights} ELSE 0 END), {INDEX_CAP}) AS contribution
          FROM analytics.event
          WHERE area_path IS NOT NULL AND NOT is_bot AND anon_id IS NOT NULL AND day >= %s
            AND event_type IN ({types})
            AND (page_path = '/' || area_path
                 OR left(page_path, length(area_path) + 2) = '/' || area_path || '/')
          GROUP BY 1, 2, 3)
        SELECT area_path, sum(contribution)::int, count(*)::int FROM vd
        GROUP BY 1 ORDER BY 3 DESC, 1 LIMIT {LIMIT * 4}
        """,
        (_since(days, today),),
    ).fetchall()
    ok = sorted((r for r in rows if r[2] >= INDEX_MIN_VISITOR_DAYS), key=lambda r: (-r[1], r[0]))
    top = ok[0][1] if ok else 1
    out = [
        {"area": a, "index": round(100 * s / top), "score": s, "visitor_days": n,
         "insufficient_data": False}
        for a, s, n in ok
    ]  # fmt: skip
    out += [
        {"area": a, "index": None, "score": None, "visitor_days": n, "insufficient_data": True}
        for a, _s, n in rows
        if n < INDEX_MIN_VISITOR_DAYS
    ]
    return out


def dnt_events(conn: psycopg.Connection, days: int, today: date | None = None) -> dict:
    """Do-Not-Track / Global-Privacy-Control tier: EVENT counts per page and event type, aggregated
    at ingest. Not visitors. Cells under DNT_MIN_CELL events are hidden (and counted)."""
    since = _since(days, today)
    rows = conn.execute(
        "SELECT page_path, event_type, sum(events)::int FROM analytics.dnt_hour "
        "WHERE hour >= (%s::timestamp AT TIME ZONE 'Asia/Kolkata') GROUP BY 1, 2 ORDER BY 3 DESC, 1, 2",
        (since,),
    ).fetchall()
    shown = [r for r in rows if r[2] >= DNT_MIN_CELL]
    return {
        "unit": "events (not visitors)",
        "min_cell": DNT_MIN_CELL,
        "hidden_cells": len(rows) - len(shown),
        "rows": [{"page": p, "event_type": t, "events": n} for p, t, n in shown[:LIMIT]],
    }
