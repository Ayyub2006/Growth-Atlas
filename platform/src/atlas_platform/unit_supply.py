"""Unit supply model (migration 0049): one materialized join of the newest GujRERA units/projects raw batches."""

import psycopg


def refresh(conn: psycopg.Connection) -> None:
    """Rebuild model.unit_line. Call after any raw ingest and after publish (project_locality changes)."""
    conn.execute(
        "SELECT model.refresh_unit_line()"
    )  # owner-run (0053): atlas_admin may refresh, not own


def page_digests(conn: psycopg.Connection) -> dict[int, tuple[str, object]]:
    """Per placed locality: a digest of every unit line the area page shows, and the source collection date."""
    rows = conn.execute(
        "SELECT area_id, md5(string_agg(concat_ws('|', prj, unit_class, units_total, units_booked, due_year), ',' "
        "ORDER BY prj, unit_class, units_total, units_booked, due_year)), max(collected_through)::date "
        "FROM model.unit_line WHERE area_id IS NOT NULL GROUP BY area_id"
    ).fetchall()
    return {r[0]: (r[1], r[2]) for r in rows}
