"""Hourly and daily rollups by page, area, source, device and event type (bots excluded)."""

from datetime import date

import psycopg


def run(conn: psycopg.Connection, day: date) -> int:
    """Recompute one IST day; returns the rollup rows written. Idempotent."""
    return conn.execute("SELECT analytics.rollup_for_day(%s)", (day,)).fetchone()[0]
