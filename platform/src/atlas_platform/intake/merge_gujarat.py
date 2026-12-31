"""Gated merge of the v6 Gujarat `listings_*_latest` tables into deduplicated, source- and date-separated asking-price summaries.

`latest` is the latest row per internal search-page key, not one row per advert: the same source listing id repeats across pages and
capture days. This merge keeps ONE row per (source, transaction, listing id) - the newest `observed_at`, ties broken by `listing_key` -
and counts every removed repeat. Aggregates only; idempotent per drop; one transaction (psycopg connection or PsqlConn).
"""

import json

from atlas_platform.intake.merge import MIN_N, PRICE_MAX, RENT_MIN, SALE_MIN, check_publishable
from atlas_platform.intake.stage import lit, staging_table_name

CONTRACT = "listings_latest"
STATE = "Gujarat"
# project-level tables (squareyards/proptiger "projects") carry a price range per PROJECT, not per advert: not summarised here
TABLES = (
    "listings_magicbricks_sale_gujarat_latest",
    "listings_magicbricks_rent_gujarat_latest",
    "listings_magicbricks_commercial_gujarat_latest",
    "listings_squareyards_sale_gujarat_latest",
    "listings_squareyards_rent_gujarat_latest",
    "listings_houssed_sale_gujarat_latest",
    "listings_indiaproperty_sale_gujarat_latest",
)


def _union(tables: tuple[str, ...]) -> str:
    return " UNION ALL ".join('SELECT * FROM "{schema}"."%s"' % t for t in tables)  # noqa: UP031


_BASE_HEAD = (
    """
CREATE TEMP TABLE _gl_base ON COMMIT DROP AS
SELECT NULLIF(btrim(source_id), '') AS source_raw,
       CASE split_part(btrim(source_id), '_', 1) WHEN 'magicbricks' THEN 'MagicBricks' WHEN 'squareyards' THEN 'SquareYards'
            WHEN 'houssed' THEN 'Houssed' WHEN 'indiaproperty' THEN 'IndiaProperty' WHEN '' THEN NULL ELSE initcap(split_part(btrim(source_id), '_', 1)) END AS source,
       -- commercial_sale (the MagicBricks commercial table) is a sale; the property type and segment stay explicit
       CASE WHEN listing_type IN ('sale', 'commercial_sale') THEN 'sale' WHEN listing_type = 'rent' THEN 'rent' END AS tx,
       NULLIF(btrim(listing_id_native), '') AS lid, listing_key, NULLIF(btrim(city), '') AS city,
       COALESCE(NULLIF(btrim(segment), ''), 'unspecified') AS seg,
       COALESCE(NULLIF(btrim(property_type), ''), 'unspecified') AS pt,
       CASE WHEN price_inr ~ '^[0-9]{{1,15}}(\\.[0-9]+)?$' THEN price_inr::numeric END AS price,
       ext_macpc.safe_date(left(NULLIF(btrim(observed_at), ''), 10)) AS as_of, observed_at
FROM ("""
)
_BASE_TAIL = """) t
"""

_DEDUP = """
CREATE TEMP TABLE _gl_dedup ON COMMIT DROP AS
-- a row with no listing id is its own advert (tagged by its listing_key): it must not collapse into one "duplicate" group; it is counted invalid below
SELECT *, row_number() OVER (PARTITION BY source_raw, tx, COALESCE(lid, 'nokey:' || listing_key) ORDER BY observed_at DESC NULLS LAST, listing_key DESC) AS rn FROM _gl_base
"""

# reasons are a PARTITION with priority (invalid first, then out of bounds, else used); a row with both defects counts once
_INVALID = (
    "source IS NULL OR tx IS NULL OR city IS NULL OR lid IS NULL OR price IS NULL OR as_of IS NULL"
)
_BOUNDS = f"price BETWEEN CASE WHEN tx = 'sale' THEN {SALE_MIN} ELSE {RENT_MIN} END AND {PRICE_MAX}"
_USABLE = f"NOT ({_INVALID}) AND {_BOUNDS}"

_SUMMARY = f"""
INSERT INTO ext_macpc.gujarat_listing_summary (drop_id, source_platform, state, city, transaction_type, segment, property_type, as_of, n,
                                               price_p10, price_median, price_p90)
WITH u AS (SELECT * FROM _gl_dedup WHERE rn = 1 AND {_USABLE}), grp AS (
  SELECT source, city, tx, seg, pt, as_of, price FROM u
  UNION ALL SELECT source, city, tx, seg, 'all', as_of, price FROM u
)
SELECT %s, source, {lit(STATE)}, initcap(replace(city, '-', ' ')), initcap(tx), seg, pt, as_of, count(*)::int,
       percentile_cont(0.1) WITHIN GROUP (ORDER BY price), percentile_cont(0.5) WITHIN GROUP (ORDER BY price),
       percentile_cont(0.9) WITHIN GROUP (ORDER BY price)
FROM grp GROUP BY source, city, tx, seg, pt, as_of HAVING count(*) >= {MIN_N}
"""

_COVERAGE = f"""
INSERT INTO ext_macpc.gujarat_listing_coverage (drop_id, source_platform, state, city, transaction_type, segment, rows_total, duplicates_removed,
                                                listings, rows_used, rows_out_of_bounds, rows_invalid)
SELECT %s, COALESCE(source, 'unknown'), {lit(STATE)}, initcap(replace(COALESCE(city, 'unknown'), '-', ' ')), initcap(COALESCE(tx, 'other')), seg,
       count(*)::int, count(*) FILTER (WHERE rn > 1)::int, count(*) FILTER (WHERE rn = 1)::int,
       count(*) FILTER (WHERE rn = 1 AND {_USABLE})::int,
       count(*) FILTER (WHERE rn = 1 AND NOT ({_INVALID}) AND NOT ({_BOUNDS}))::int,
       count(*) FILTER (WHERE rn = 1 AND ({_INVALID}))::int
FROM _gl_dedup GROUP BY 1, 2, 3, 4, 5, 6
"""


_FIELDS = [
    {"name": "source_platform", "type": "text"}, {"name": "state", "type": "text"}, {"name": "city", "type": "text"},
    {"name": "transaction_type", "type": "text"}, {"name": "segment", "type": "text"}, {"name": "property_type", "type": "text"}, {"name": "as_of", "type": "date"},
    {"name": "n", "type": "integer"}, {"name": "price_p10", "type": "numeric", "unit": "INR"},
    {"name": "price_median", "type": "numeric", "unit": "INR"}, {"name": "price_p90", "type": "numeric", "unit": "INR"},
]  # fmt: skip


def merge_gujarat_listings(conn, schema: str, drop_id: str) -> int:
    """Rebuild this drop's Gujarat summaries and coverage receipt, refresh the catalog from the published drop, note the count on the receipts."""
    # a drop carries the tables its source delivered (a delta can hold only MagicBricks): every listing table PRESENT in this drop is merged and
    # checked, none is required (imports accumulate: the published views take the newest delivery per key, so a partial drop adds to the rest)
    present = tuple(
        t for t in TABLES if conn.execute("SELECT 1 FROM intake.receipt WHERE drop_id = %s AND staging_table = %s", (drop_id, staging_table_name(t))).fetchone()
    )
    if not present:
        raise ValueError(f"refusing to publish: drop {drop_id} has none of the Gujarat listing tables")
    check_publishable(conn, schema, drop_id, present, CONTRACT)
    cav = (
        "Asking prices from portal listings, not sale prices. One row per listing id: the same advert repeats across search pages and "
        f"capture days, so only its newest observation is counted. Each source and capture date is its own row; property type 'all' mixes "
        f"every type. A slice needs at least {MIN_N} listings. Of "
    )
    mid = " delivered rows, "
    tail = (
        f" source-deduplicated listings passed the checks (sale prices under Rs {SALE_MIN:,}, rents under Rs {RENT_MIN:,} and anything over "
        f"Rs {PRICE_MAX:,} are excluded as data errors); n is the listings in the slice, not portal coverage; counts are listing records, not unique properties (the same home can appear on several portals). The exclusion counts are in the coverage view."
    )
    catalog = (
        "INSERT INTO intake.dataset_catalog (id, title, grain, geo_keys, fields, view_name, source, as_of, caveats) "
        "SELECT 'gujarat_listing_summary', %s, 'city x source x transaction x segment x property type x capture date', %s, %s::jsonb, 'gujarat_listing_summary', "
        "'MacPc Gujarat listings (' || a.drops || '): ' || a.sources, a.as_of, "
        "%s || to_char(c.t, 'FM999999999') || %s || to_char(c.u, 'FM999999999') || %s "
        "FROM (SELECT max(as_of) AS as_of, string_agg(DISTINCT drop_id, ', ' ORDER BY drop_id) AS drops, "
        "string_agg(DISTINCT source_platform, ', ' ORDER BY source_platform) AS sources FROM published.gujarat_listing_summary) a "
        "CROSS JOIN LATERAL (SELECT COALESCE(sum(rows_total), 0) AS t, COALESCE(sum(rows_used), 0) AS u FROM published.gujarat_listing_coverage) c "
        "ON CONFLICT (id) DO UPDATE SET title = EXCLUDED.title, grain = EXCLUDED.grain, geo_keys = EXCLUDED.geo_keys, fields = EXCLUDED.fields, "
        "source = EXCLUDED.source, as_of = EXCLUDED.as_of, caveats = EXCLUDED.caveats, published_at = now()"
    )
    steps = [
        ("DROP TABLE IF EXISTS _gl_base", ()),
        ("DROP TABLE IF EXISTS _gl_dedup", ()),
        ((_BASE_HEAD + _union(present) + _BASE_TAIL).format(schema=schema), ()),
        (_DEDUP, ()),
        ("DELETE FROM ext_macpc.gujarat_listing_summary WHERE drop_id = %s", (drop_id,)),
        ("DELETE FROM ext_macpc.gujarat_listing_coverage WHERE drop_id = %s", (drop_id,)),
        (_SUMMARY, (drop_id,)),
        (_COVERAGE, (drop_id,)),
        (
            catalog,
            (
                "Asking-price summaries from Gujarat portal listings",
                ["state", "city"],
                json.dumps(_FIELDS),
                cav,
                mid,
                tail,
            ),
        ),
        ("UPDATE intake.drop SET status = 'merged' WHERE id = %s", (drop_id,)),
        (
            (
                "UPDATE intake.receipt SET note = 'merged gujarat_listing_summary: ' || (SELECT count(*) FROM ext_macpc.gujarat_listing_summary WHERE drop_id = %s) "
                "|| ' summary rows; published drops: ' || COALESCE((SELECT string_agg(DISTINCT drop_id, ', ') FROM published.gujarat_listing_summary), 'none') WHERE drop_id = %s AND staging_table = ANY (%s)"
            ),
            (drop_id, drop_id, [staging_table_name(t) for t in present]),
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
            "SELECT count(*) FROM ext_macpc.gujarat_listing_summary WHERE drop_id = %s", (drop_id,)
        ).fetchone()[0]
    )
