"""Daily funnel rollup per page x slot x ad (IST calendar day). Idempotent."""

from datetime import date

import psycopg


def rollup_day(conn: psycopg.Connection, day: date) -> int:
    """Recompute one day from raw events; returns the number of (page, slot, ad) rows written."""
    return conn.execute("SELECT ads.rollup_day(%s)", (day,)).fetchone()[0]


def funnel(conn: psycopg.Connection, day: date) -> list[dict]:
    """Rollup rows for one IST day. Every row carries pilot_client_reported_viewability=True:
    visibility is still measured in the visitor's browser (signed token, but self-reported)."""
    cols = ("day", "page_path", "slot", "ad_id", "impressions", "opens", "form_starts", "leads",
            "pilot_client_reported_viewability")  # fmt: skip
    rows = conn.execute(
        f"SELECT {', '.join(cols)} FROM ads.ad_daily_rollup WHERE day = %s "
        "ORDER BY page_path, slot, ad_id",
        (day,),
    ).fetchall()
    return [dict(zip(cols, r, strict=True)) for r in rows]
