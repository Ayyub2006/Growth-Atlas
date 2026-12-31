"""Gated merge of the v6 Jantri rates export into village x land-type aggregates (statutory rates: context, never a market price).

Survey-level rows are not republished. Only rows with status 'ok' and a numeric j1 above zero are used; every excluded row is counted in the coverage receipt.
The export labels its rate columns j1 / j2 without a unit, so they keep those names. Idempotent per drop; one transaction (psycopg connection or PsqlConn).
"""

import json

from atlas_platform.intake.merge import check_publishable
from atlas_platform.intake.stage import lit

RATES = "jantri_rates_gujarat"
CONTRACTS = {RATES: "jantri"}
STATE = "Gujarat"

# village name as published carries a draft / town-planning-scheme suffix ("NIKOL - DRAFT SUBMITTED T.P.S. NO.-101", "KHADIA - 1 - WALL CITY AREA", "MOTERA -")
_BASE = """
CREATE TEMP TABLE _jr_base ON COMMIT DROP AS
SELECT NULLIF(initcap(btrim(district_name)), '') AS district, NULLIF(initcap(btrim(taluka_name)), '') AS taluka,
       NULLIF(initcap(btrim(regexp_replace(regexp_replace(btrim(village_name), '\\s+DRAFT.*$', '', 'i'), '\\s*-.*$', ''))), '') AS village,
       NULLIF(btrim(landtype_text), '') AS land_type,
       CASE WHEN lower(btrim(status)) = 'ok' AND j1 ~ '^[0-9]{{1,9}}(\\.[0-9]+)?$' AND j1::numeric > 0 THEN j1::numeric END AS j1,
       CASE WHEN j2 ~ '^[0-9]{{1,9}}(\\.[0-9]+)?$' THEN j2::numeric END AS j2,
       ext_macpc.safe_date(left(NULLIF(btrim(observed_at), ''), 10)) AS od
FROM "{schema}"."{rates}"
"""

_SUMMARY = f"""
INSERT INTO ext_macpc.jantri_village_rate (drop_id, state, district, taluka, village, land_type, survey_rows, j1_min, j1_median, j1_max, j2_median, as_of_min, as_of)
SELECT %s, {lit(STATE)}, district, taluka, village, land_type, count(*)::int, min(j1), percentile_cont(0.5) WITHIN GROUP (ORDER BY j1), max(j1),
       percentile_cont(0.5) WITHIN GROUP (ORDER BY j2), min(od), max(od)
FROM _jr_base
WHERE district IS NOT NULL AND taluka IS NOT NULL AND village IS NOT NULL AND land_type IS NOT NULL AND j1 IS NOT NULL AND od IS NOT NULL
GROUP BY district, taluka, village, land_type
"""

_COVERAGE = f"""
INSERT INTO ext_macpc.jantri_coverage_district (drop_id, state, district, rows_total, rows_with_rate, villages_total, villages_with_rate)
SELECT %s, {lit(STATE)}, COALESCE(district, 'unknown'), count(*)::int, count(*) FILTER (WHERE j1 IS NOT NULL)::int,
       count(DISTINCT village)::int, count(DISTINCT village) FILTER (WHERE j1 IS NOT NULL)::int
FROM _jr_base GROUP BY COALESCE(district, 'unknown')
"""

_FIELDS = [
    {"name": "state", "type": "text"}, {"name": "district", "type": "text"}, {"name": "taluka", "type": "text"}, {"name": "village", "type": "text"},
    {"name": "land_type", "type": "text"}, {"name": "survey_rows", "type": "integer"}, {"name": "j1_min", "type": "numeric"}, {"name": "j1_median", "type": "numeric"},
    {"name": "j1_max", "type": "numeric"}, {"name": "j2_median", "type": "numeric"}, {"name": "as_of_min", "type": "date"}, {"name": "as_of", "type": "date"},
]  # fmt: skip

CAVEAT = (
    "Jantri is the Gujarat statutory (government) land-rate list: context only, never a market price, and never blended with asking prices or registered deals. "
    "Aggregated from survey-level rows to village x land type (minimum, median and maximum of the first rate column). "
    "The export names its rate columns j1 and j2 and states no unit; the statutory convention is rupees per square metre, which this export does not confirm. "
    "Four districts only (Ahmedabad, Bhavnagar, Gandhinagar, Kheda); many survey rows carry no rate yet (see coverage). "
    "Village names have draft / town-planning-scheme suffixes removed. A village is shown on an Atlas area page only on an exact name match."
)


def merge_jantri(conn, schema: str, drop_id: str) -> int:
    """Rebuild this drop's village aggregates + coverage, refresh the catalog row from the published view, note the counts on the receipt."""
    check_publishable(conn, schema, drop_id, (RATES,), CONTRACTS)
    catalog = (
        "INSERT INTO intake.dataset_catalog (id, title, grain, geo_keys, fields, view_name, source, as_of, caveats) "
        "SELECT 'jantri_village_rate', %s, 'district x taluka x village x land type', %s, %s::jsonb, 'jantri_village_rate', "
        "'Gujarat Jantri statutory rates via MacPc: latest available drop per district (drops: ' || a.drops || '); see each row''s drop_id and as_of', a.as_of, %s "
        "FROM (SELECT max(as_of) AS as_of, string_agg(DISTINCT drop_id, ', ' ORDER BY drop_id) AS drops FROM published.jantri_village_rate) a "
        "ON CONFLICT (id) DO UPDATE SET title = EXCLUDED.title, grain = EXCLUDED.grain, geo_keys = EXCLUDED.geo_keys, fields = EXCLUDED.fields, "
        "source = EXCLUDED.source, as_of = EXCLUDED.as_of, caveats = EXCLUDED.caveats, published_at = now()"
    )
    steps = [
        ("DROP TABLE IF EXISTS _jr_base", ()),
        (_BASE.format(schema=schema, rates=RATES), ()),
        ("DELETE FROM ext_macpc.jantri_village_rate WHERE drop_id = %s", (drop_id,)),
        ("DELETE FROM ext_macpc.jantri_coverage_district WHERE drop_id = %s", (drop_id,)),
        (_SUMMARY, (drop_id,)),
        (_COVERAGE, (drop_id,)),
        (
            catalog,
            (
                "Jantri statutory land rates by village (Gujarat, four districts)",
                ["state", "district"],
                json.dumps(_FIELDS),
                CAVEAT,
            ),
        ),
        ("UPDATE intake.drop SET status = 'merged' WHERE id = %s", (drop_id,)),
        (
            (
                "UPDATE intake.receipt SET note = 'merged jantri_village_rate: ' || (SELECT count(*) FROM ext_macpc.jantri_village_rate WHERE drop_id = %s) "
                "|| ' village x land type rows in this drop' WHERE drop_id = %s AND table_name = ANY(%s)"
            ),
            (drop_id, drop_id, [RATES]),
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
            "SELECT count(*) FROM ext_macpc.jantri_village_rate WHERE drop_id = %s", (drop_id,)
        ).fetchone()[0]
    )
