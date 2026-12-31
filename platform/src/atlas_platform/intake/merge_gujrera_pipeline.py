"""Gated merge of the v6 GujRERA projects + unit inventory into a district x status pipeline summary (aggregates only).

It sits NEXT TO the public register and replaces nothing. `months_delayed` is deliberately not summarised (0 on every project that carries it).
`completion_passed` compares two register fields (declared completion date vs the observation date, status not 'completed'): not a forecast.
Idempotent per drop; one transaction (psycopg connection or PsqlConn).
"""

import json

from atlas_platform.intake.merge import check_publishable
from atlas_platform.intake.stage import lit, staging_table_name

PROJECTS = "gujrera_projects_gujarat"
UNITS = "gujrera_units_gujarat"
INVENTORY = "gujrera_block_inventory_gujarat"  # optional: older drops have no booking table
CONTRACTS = {PROJECTS: "gujrera_projects", UNITS: "gujrera_units", INVENTORY: "gujrera_block_inventory"}
STATE = "Gujarat"

_BASE = """
CREATE TEMP TABLE _gp_proj ON COMMIT DROP AS
SELECT NULLIF(btrim(prj_reg_id), '') AS pid,
       NULLIF(initcap(replace(regexp_replace(btrim(district_id), '^GJ-', ''), '-', ' ')), '') AS district,
       CASE WHEN lower(btrim(status)) IN ('new', 'ongoing', 'completed') THEN lower(btrim(status)) END AS st,
       ext_macpc.safe_date(NULLIF(btrim(completion_date), '')) AS cdate,
       ext_macpc.safe_date(left(NULLIF(btrim(observed_at), ''), 10)) AS od
FROM "{schema}"."{projects}"
"""

_UNITS = """
CREATE TEMP TABLE _gp_units ON COMMIT DROP AS
SELECT NULLIF(btrim(prj_reg_id), '') AS pid,
       COALESCE(sum(CASE WHEN units_total ~ '^[0-9]{{1,12}}$' THEN units_total::bigint END) FILTER (WHERE lower(btrim(unit_class)) = 'residential'), 0) AS ur,
       COALESCE(sum(CASE WHEN units_total ~ '^[0-9]{{1,12}}$' THEN units_total::bigint END) FILTER (WHERE lower(btrim(unit_class)) = 'commercial'), 0) AS uc,
       COALESCE(sum(CASE WHEN units_total ~ '^[0-9]{{1,12}}$' THEN units_total::bigint END) FILTER (WHERE lower(btrim(unit_class)) NOT IN ('residential', 'commercial')), 0) AS uo
FROM "{schema}"."{units}" GROUP BY 1
"""

_BOOK = """
CREATE TEMP TABLE _gp_book ON COMMIT DROP AS
SELECT NULLIF(btrim(prj_reg_id), '') AS pid, sum(units_booked::bigint) AS bk, sum(units_unbooked::bigint) AS ub
FROM "{schema}"."{inventory}"
WHERE units_booked ~ '^[0-9]{{1,12}}$' AND units_unbooked ~ '^[0-9]{{1,12}}$'
GROUP BY 1
"""

_BOOK_NONE = "CREATE TEMP TABLE _gp_book ON COMMIT DROP AS SELECT NULL::text AS pid, 0::bigint AS bk, 0::bigint AS ub WHERE false"

_SUMMARY = f"""
INSERT INTO ext_macpc.gujrera_pipeline_summary (drop_id, state, district, status, projects, projects_with_units, completion_passed,
                                                units_residential, units_commercial, units_other, as_of_min, as_of,
                                                units_booked, units_unbooked, projects_with_booking)
SELECT %s, {lit(STATE)}, p.district, COALESCE(p.st, 'other'), count(*)::int, count(u.pid)::int,
       count(*) FILTER (WHERE p.st IS DISTINCT FROM 'completed' AND p.cdate IS NOT NULL AND p.od IS NOT NULL AND p.cdate < p.od)::int,
       COALESCE(sum(u.ur), 0), COALESCE(sum(u.uc), 0), COALESCE(sum(u.uo), 0), min(p.od), max(p.od),
       COALESCE(sum(b.bk), 0), COALESCE(sum(b.ub), 0), count(b.pid)::int
FROM _gp_proj p LEFT JOIN _gp_units u ON u.pid = p.pid LEFT JOIN _gp_book b ON b.pid = p.pid
WHERE p.district IS NOT NULL AND p.od IS NOT NULL AND p.pid IS NOT NULL
GROUP BY p.district, COALESCE(p.st, 'other')
"""

_COVERAGE = f"""
INSERT INTO ext_macpc.gujrera_pipeline_coverage (drop_id, state, district, projects_total, projects_with_status, projects_with_units, projects_with_booking)
SELECT %s, {lit(STATE)}, COALESCE(p.district, 'unknown'), count(*)::int, count(*) FILTER (WHERE p.st IS NOT NULL)::int, count(u.pid)::int, count(b.pid)::int
FROM _gp_proj p LEFT JOIN _gp_units u ON u.pid = p.pid LEFT JOIN _gp_book b ON b.pid = p.pid GROUP BY COALESCE(p.district, 'unknown')
"""


_FIELDS = [
    {"name": "state", "type": "text"}, {"name": "district", "type": "text"}, {"name": "status", "type": "text"},
    {"name": "projects", "type": "integer"}, {"name": "projects_with_units", "type": "integer"}, {"name": "completion_passed", "type": "integer"},
    {"name": "units_residential", "type": "bigint"}, {"name": "units_commercial", "type": "bigint"}, {"name": "units_other", "type": "bigint"},
    {"name": "as_of_min", "type": "date"}, {"name": "as_of", "type": "date"},
    {"name": "units_booked", "type": "bigint"}, {"name": "units_unbooked", "type": "bigint"}, {"name": "projects_with_booking", "type": "integer"},
]  # fmt: skip


def merge_gujrera_pipeline(conn, schema: str, drop_id: str) -> int:
    """Rebuild this drop's pipeline summary + coverage, refresh the catalog from the published view (latest drop per district), note the count on the receipts."""
    has_inventory = conn.execute(
        "SELECT 1 FROM intake.receipt WHERE drop_id = %s AND staging_table = %s", (drop_id, staging_table_name(INVENTORY))
    ).fetchone()
    tables = (PROJECTS, UNITS, INVENTORY) if has_inventory else (PROJECTS, UNITS)
    check_publishable(conn, schema, drop_id, tables, CONTRACTS)
    caveat = (
        "GujRERA register export via MacPc; it enriches, and does not replace, the full Gujarat register. A district appears here once a drop carries it. Status is the register's recorded registration status (new, ongoing, completed), not construction progress. "
        "Units are as declared by promoters in the unit inventory: not homes sold or finished. "
        "Booked and unbooked units are the counts each promoter declares per project block on the register: not verified sales, and only projects with a readable block line are counted (see projects_with_booking). "
        "'Declared completion date passed' means the declared completion date has passed while the recorded status is not 'completed': two register fields compared, "
        "not verified late delivery and not a forecast (the register may simply not have been updated). "
        "The export's months_delayed field is 0 on every project that carries it, so no delay is shown. "
        "Projects were observed on different days: each row carries the oldest and newest observation date. Each district shows its latest drop, so a district can be newer or older than another."
    )
    catalog = (
        "INSERT INTO intake.dataset_catalog (id, title, grain, geo_keys, fields, view_name, source, as_of, caveats) "
        "SELECT 'gujrera_pipeline_summary', %s, 'district x status', %s, %s::jsonb, 'gujrera_pipeline_summary', "
        "'GujRERA register export via MacPc: latest available drop per district (drops: ' || a.drops || '); see each row''s drop_id and as_of', a.as_of, %s "
        "FROM (SELECT max(as_of) AS as_of, string_agg(DISTINCT drop_id, ', ' ORDER BY drop_id) AS drops FROM published.gujrera_pipeline_summary) a "
        "ON CONFLICT (id) DO UPDATE SET title = EXCLUDED.title, grain = EXCLUDED.grain, geo_keys = EXCLUDED.geo_keys, fields = EXCLUDED.fields, "
        "source = EXCLUDED.source, as_of = EXCLUDED.as_of, caveats = EXCLUDED.caveats, published_at = now()"
    )
    steps = [
        ("DROP TABLE IF EXISTS _gp_proj", ()),
        ("DROP TABLE IF EXISTS _gp_units", ()),
        (_BASE.format(schema=schema, projects=PROJECTS), ()),
        (_UNITS.format(schema=schema, units=UNITS), ()),
        ("DROP TABLE IF EXISTS _gp_book", ()),
        (_BOOK.format(schema=schema, inventory=INVENTORY) if has_inventory else _BOOK_NONE, ()),
        ("DELETE FROM ext_macpc.gujrera_pipeline_summary WHERE drop_id = %s", (drop_id,)),
        ("DELETE FROM ext_macpc.gujrera_pipeline_coverage WHERE drop_id = %s", (drop_id,)),
        (_SUMMARY, (drop_id,)),
        (_COVERAGE, (drop_id,)),
        (
            catalog,
            (
                "GujRERA project pipeline (status, declared units, booked and unbooked units) by Gujarat district",
                ["state", "district"],
                json.dumps(_FIELDS),
                caveat,
            ),
        ),
        ("UPDATE intake.drop SET status = 'merged' WHERE id = %s", (drop_id,)),
        (
            (
                "UPDATE intake.receipt SET note = 'merged gujrera_pipeline_summary: ' || (SELECT count(*) FROM ext_macpc.gujrera_pipeline_summary WHERE drop_id = %s) "
                "|| ' summary rows in this drop; ' || (SELECT count(DISTINCT district) FROM published.gujrera_pipeline_summary WHERE drop_id = %s) || ' district(s) currently published from it' WHERE drop_id = %s AND staging_table = ANY (%s)"
            ),
            (drop_id, drop_id, drop_id, list(tables)),
        ),
    ]
    if hasattr(conn, "script"):
        conn.script(steps)
    else:
        with conn.transaction():
            for sql, params in steps:
                conn.execute(sql, params)
    return int(
        conn.execute(
            "SELECT count(*) FROM ext_macpc.gujrera_pipeline_summary WHERE drop_id = %s", (drop_id,)
        ).fetchone()[0]
    )
