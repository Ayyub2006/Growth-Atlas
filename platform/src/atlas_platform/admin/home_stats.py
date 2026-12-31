"""Numbers for the admin home page: what is published, what arrived last, how many people looked. Aggregates only; no row of personal data is read.
Each figure is read on its own and a figure the admin's database role cannot read, or whose table does not exist yet, is None (shown as
"not available") so one missing grant never blanks the page."""

from __future__ import annotations

import psycopg

_COUNTS = {
    "areas with a market card": "SELECT count(*) FROM published.market_card WHERE level = 'locality'",
    "cities with a market card": "SELECT count(DISTINCT (state, city)) FROM published.market_card WHERE level = 'city'",
    "usable asking listings": "SELECT coalesce(sum(usable), 0) FROM published.city_listing_totals",
    "asking-rate benchmarks": "SELECT count(*) FROM ext_macpc.market_rate",
    "macro and housing-finance points": "SELECT count(*) FROM ext_macpc.macro_point",
    "government and market context facts": "SELECT count(*) FROM ext_macpc.context_fact",
}


def _one(conn: psycopg.Connection, query: str, params: tuple = ()):
    """First row of a read-only query, or None when it cannot run. The failed statement is rolled back so the next figure still works."""
    try:
        return conn.execute(query, params).fetchall()
    except psycopg.Error:
        conn.rollback()
        return None


def home_stats(conn: psycopg.Connection) -> dict:
    counts = []
    for label, query in _COUNTS.items():
        rows = _one(conn, query)
        counts.append({"label": label, "value": int(rows[0][0]) if rows else None})
    drops = _one(
        conn,
        "SELECT d.id, d.status, d.received_at, coalesce(sum(r.rows_loaded), 0)::bigint FROM intake.drop d "
        "LEFT JOIN intake.receipt r ON r.drop_id = d.id GROUP BY d.id, d.status, d.received_at ORDER BY d.received_at DESC LIMIT 6",
    )
    days = _one(
        conn,
        "SELECT day, count(*) AS events, count(*) FILTER (WHERE event_type = 'search') AS searches FROM analytics.event "
        "WHERE NOT is_bot AND day >= current_date - 6 GROUP BY day ORDER BY day DESC",
    )
    return {
        "counts": counts,
        "drops": None if drops is None else [{"id": r[0], "status": r[1], "at": r[2], "rows": int(r[3])} for r in drops],
        "days": None if days is None else [{"day": r[0], "events": int(r[1]), "searches": int(r[2])} for r in days],
    }
