"""Gated merge of a staged MacPc city-listings drop into aggregated, source- and date-separated summaries (ext_macpc) + catalog row.

Publication is gated on the RECORDED drop and receipt (not only the schema name). Reads only that staged table; writes aggregates only;
idempotent per drop (delete + insert in one transaction). Every guard cast is inside a CASE, so one malformed value excludes its row
instead of aborting the merge, and every excluded row is counted in the coverage receipt.
"""

import json

from atlas_platform.intake.stage import array_lit, lit, staging_table_name, validate_schema

MIN_N = 5  # a slice with fewer listings has no summary
SALE_MIN, RENT_MIN, PRICE_MAX = (
    100_000,
    1_000,
    5_000_000_000,
)  # rupees; outside is a data error, not a market price
CONTRACT = "city_listings"
TABLE = "listings_other_cities"
TABLES = ("listings_other_cities", "listings_second_cities", "listings_third_cities", "listings_fourth_cities", "listings_fifth_cities", "listings_sixth_cities")  # one staged table per hand-supplied city batch; each drop holds exactly one

_BASE = """
CREATE TEMP TABLE _cl_base ON COMMIT DROP AS
SELECT NULLIF(btrim(source_platform), '') AS source_platform, NULLIF(btrim(state), '') AS state, NULLIF(btrim(city), '') AS city,
       CASE WHEN transaction_type IN ('Sale', 'Rent') THEN transaction_type END AS tx, transaction_type AS tx_raw,
       COALESCE(NULLIF(btrim(property_type), ''), 'unspecified') AS pt, COALESCE(NULLIF(btrim(sub_type), ''), 'unspecified') AS st,
       CASE WHEN bedrooms ~ '^[0-9]+(\\.[0-9]+)?$' THEN CASE WHEN bedrooms::numeric >= 5 THEN '5+' WHEN bedrooms::numeric >= 1
            THEN round(bedrooms::numeric)::int::text END END AS bhk,
       CASE WHEN price_inr ~ '^[0-9]{{1,15}}(\\.[0-9]+)?$' THEN price_inr::numeric END AS price,
       ext_macpc.safe_date(NULLIF(btrim(as_of_date), '')) AS as_of,
       {extra}
FROM "{schema}"."{table}"
"""

# listing-level columns (area, coordinates, locality, facets), present in the staged batches since 2026-11-27; a table without them still merges its price summaries
_DETAIL_COLS = ("area_sqft", "latitude", "longitude", "locality", "seller_type", "transaction_nature", "possession_status", "furnishing_status")
_EXTRA_DETAIL = r"""CASE WHEN area_sqft ~ '^[0-9]{1,9}(\.[0-9]+)?$' THEN area_sqft::numeric END AS area,
       CASE WHEN latitude ~ '^-?[0-9]{1,3}(\.[0-9]+)?$' THEN latitude::numeric END AS lat,
       CASE WHEN longitude ~ '^-?[0-9]{1,3}(\.[0-9]+)?$' THEN longitude::numeric END AS lon,
       btrim(regexp_replace(regexp_replace(COALESCE(locality, ''), '\s+New$', '', 'i'), '\s+', ' ', 'g')) AS loc_clean,
       CASE WHEN btrim(seller_type) IN ('Owner', 'Broker') THEN btrim(seller_type) END AS seller,
       CASE WHEN btrim(transaction_nature) IN ('Resale', 'New Property') THEN btrim(transaction_nature) END AS nature,
       CASE WHEN lower(btrim(possession_status)) IN ('ready to move', 'immediately', 'immediately available') THEN 'Ready to move'
            WHEN lower(btrim(possession_status)) ~ '^(under construction|from |poss\. by )' THEN 'Under construction' END AS poss,
       CASE WHEN btrim(furnishing_status) IN ('Furnished', 'Semi-Furnished', 'Unfurnished') THEN btrim(furnishing_status) END AS furn"""
_EXTRA_NONE = """NULL::numeric AS area, NULL::numeric AS lat, NULL::numeric AS lon, NULL::text AS loc_clean, NULL::text AS seller, NULL::text AS nature,
       NULL::text AS poss, NULL::text AS furn"""

# reasons are a PARTITION with priority: invalid first, then out of bounds, else used (a row with both defects counts once, as invalid)
_INVALID = "price IS NULL OR tx IS NULL OR as_of IS NULL OR source_platform IS NULL OR state IS NULL OR city IS NULL"
_USABLE = (
    "source_platform IS NOT NULL AND state IS NOT NULL AND city IS NOT NULL AND tx IS NOT NULL AND as_of IS NOT NULL AND price IS NOT NULL"
    f" AND price BETWEEN CASE WHEN tx = 'Sale' THEN {SALE_MIN} ELSE {RENT_MIN} END AND {PRICE_MAX}"
)

_SUMMARY = f"""
INSERT INTO ext_macpc.city_listing_summary (drop_id, source_platform, state, city, transaction_type, property_type, sub_type, bedrooms, as_of,
                                            n, price_p10, price_median, price_p90)
WITH u AS (SELECT * FROM _cl_base WHERE {_USABLE}), grp AS (
  SELECT source_platform, state, city, tx, pt, st, COALESCE(bhk, 'all') AS bhk, as_of, price FROM u
  UNION ALL SELECT source_platform, state, city, tx, pt, st, 'all', as_of, price FROM u WHERE bhk IS NOT NULL
  UNION ALL SELECT source_platform, state, city, tx, pt, 'all', COALESCE(bhk, 'all'), as_of, price FROM u
  UNION ALL SELECT source_platform, state, city, tx, pt, 'all', 'all', as_of, price FROM u WHERE bhk IS NOT NULL
)
SELECT %s, source_platform, state, city, tx, pt, st, bhk, as_of, count(*)::int,
       percentile_cont(0.1) WITHIN GROUP (ORDER BY price), percentile_cont(0.5) WITHIN GROUP (ORDER BY price),
       percentile_cont(0.9) WITHIN GROUP (ORDER BY price)
FROM grp GROUP BY source_platform, state, city, tx, pt, st, bhk, as_of HAVING count(*) >= {MIN_N}
"""

_COVERAGE = f"""
INSERT INTO ext_macpc.city_listing_coverage (drop_id, source_platform, state, city, transaction_type, as_of, rows_total, rows_used,
                                             rows_out_of_bounds, rows_invalid)
SELECT %s, COALESCE(source_platform, 'unknown'), COALESCE(state, 'unknown'), COALESCE(city, 'unknown'), COALESCE(tx, 'other'), as_of,
       count(*)::int, count(*) FILTER (WHERE {_USABLE})::int,
       count(*) FILTER (WHERE NOT ({_INVALID}) AND price NOT BETWEEN CASE WHEN tx = 'Sale' THEN {SALE_MIN} ELSE {RENT_MIN} END AND {PRICE_MAX})::int,
       count(*) FILTER (WHERE {_INVALID})::int
FROM _cl_base GROUP BY 1, 2, 3, 4, 5, 6
"""


# price per sq ft: a usable price over a plausible area; outside these bounds the listing leaves the per-sq-ft figures only (its price still counts above)
_PSF = (
    "CASE WHEN area BETWEEN 50 AND 100000 THEN CASE WHEN price / area BETWEEN CASE WHEN tx = 'Sale' THEN 500 ELSE 1 END "
    "AND CASE WHEN tx = 'Sale' THEN 1000000 ELSE 2000 END THEN price / area END END"
)
_LKEY = (
    "CASE WHEN k0 ~ ' iii$' THEN regexp_replace(k0, ' iii$', ' 3') WHEN k0 ~ ' ii$' THEN regexp_replace(k0, ' ii$', ' 2') "
    "WHEN k0 ~ ' i$' THEN regexp_replace(k0, ' i$', ' 1') ELSE k0 END"
)

_SIZE = f"""
INSERT INTO ext_macpc.city_size_summary (drop_id, source_platform, state, city, transaction_type, property_type, sub_type, bedrooms, as_of, n,
                                         area_p10, area_median, area_p90, psf_p10, psf_median, psf_p90)
WITH u AS (SELECT source_platform, state, city, tx, pt, st, bhk, as_of, area, {_PSF} AS psf FROM _cl_base WHERE {_USABLE}),
     v AS (SELECT * FROM u WHERE psf IS NOT NULL), grp AS (
  SELECT source_platform, state, city, tx, pt, st, COALESCE(bhk, 'all') AS bhk, as_of, area, psf FROM v
  UNION ALL SELECT source_platform, state, city, tx, pt, st, 'all', as_of, area, psf FROM v WHERE bhk IS NOT NULL
  UNION ALL SELECT source_platform, state, city, tx, pt, 'all', COALESCE(bhk, 'all'), as_of, area, psf FROM v
  UNION ALL SELECT source_platform, state, city, tx, pt, 'all', 'all', as_of, area, psf FROM v WHERE bhk IS NOT NULL
)
SELECT %s, source_platform, state, city, tx, pt, st, bhk, as_of, count(*)::int,
       percentile_cont(0.1) WITHIN GROUP (ORDER BY area), percentile_cont(0.5) WITHIN GROUP (ORDER BY area), percentile_cont(0.9) WITHIN GROUP (ORDER BY area),
       percentile_cont(0.1) WITHIN GROUP (ORDER BY psf), percentile_cont(0.5) WITHIN GROUP (ORDER BY psf), percentile_cont(0.9) WITHIN GROUP (ORDER BY psf)
FROM grp GROUP BY source_platform, state, city, tx, pt, st, bhk, as_of HAVING count(*) >= {MIN_N}
"""

_LOCALITY = f"""
INSERT INTO ext_macpc.city_locality_summary (drop_id, source_platform, state, city, transaction_type, locality_key, locality, as_of, n,
                                              psf_p10, psf_median, psf_p90, price_median, area_median, lat, lon, geo_n)
WITH u AS (SELECT source_platform, state, city, tx, as_of, price, area, loc_clean, lat, lon,
                  lower(btrim(regexp_replace(regexp_replace(loc_clean, '[^A-Za-z0-9 ]', ' ', 'g'), '\\s+', ' ', 'g'))) AS k0, {_PSF} AS psf
           FROM _cl_base WHERE pt = 'Residential' AND {_USABLE}),
     v AS (SELECT *, {_LKEY} AS lkey, (lat BETWEEN 6 AND 37 AND lon BETWEEN 68 AND 98) AS geo_ok FROM u WHERE psf IS NOT NULL)
SELECT %s, source_platform, state, city, tx, lkey, mode() WITHIN GROUP (ORDER BY loc_clean), as_of, count(*)::int,
       percentile_cont(0.1) WITHIN GROUP (ORDER BY psf), percentile_cont(0.5) WITHIN GROUP (ORDER BY psf), percentile_cont(0.9) WITHIN GROUP (ORDER BY psf),
       percentile_cont(0.5) WITHIN GROUP (ORDER BY price), percentile_cont(0.5) WITHIN GROUP (ORDER BY area),
       CASE WHEN count(*) FILTER (WHERE geo_ok) >= {MIN_N} THEN percentile_cont(0.5) WITHIN GROUP (ORDER BY lat) FILTER (WHERE geo_ok) END,
       CASE WHEN count(*) FILTER (WHERE geo_ok) >= {MIN_N} THEN percentile_cont(0.5) WITHIN GROUP (ORDER BY lon) FILTER (WHERE geo_ok) END,
       count(*) FILTER (WHERE geo_ok)::int
FROM v WHERE length(lkey) >= 3 AND lkey NOT IN ('new', 'na', 'n a', 'unspecified', 'other', 'unknown', 'not stated') AND lkey <> lower(city)
GROUP BY source_platform, state, city, tx, lkey, as_of HAVING count(*) >= {MIN_N}
"""

_FACET = f"""
INSERT INTO ext_macpc.city_facet (drop_id, source_platform, state, city, transaction_type, scope, facet, value, as_of, n, price_median, psf_median)
WITH u AS (SELECT source_platform, state, city, tx, st, bhk, as_of, price, seller, nature, poss, furn, {_PSF} AS psf
           FROM _cl_base WHERE pt = 'Residential' AND {_USABLE}), f AS (
  SELECT *, 'all' AS scope FROM u
  UNION ALL SELECT *, '2bhk_apartment' FROM u WHERE st = 'Apartment' AND bhk = '2'
), p AS (
  SELECT source_platform, state, city, tx, scope, 'seller' AS facet, seller AS value, as_of, price, psf FROM f WHERE seller IS NOT NULL
  UNION ALL SELECT source_platform, state, city, tx, scope, 'nature', nature, as_of, price, psf FROM f WHERE nature IS NOT NULL AND tx = 'Sale'
  UNION ALL SELECT source_platform, state, city, tx, scope, 'possession', poss, as_of, price, psf FROM f WHERE poss IS NOT NULL AND tx = 'Sale'
  UNION ALL SELECT source_platform, state, city, tx, scope, 'furnishing', furn, as_of, price, psf FROM f WHERE furn IS NOT NULL
)
SELECT %s, source_platform, state, city, tx, scope, facet, value, as_of, count(*)::int, percentile_cont(0.5) WITHIN GROUP (ORDER BY price),
       percentile_cont(0.5) WITHIN GROUP (ORDER BY psf)
FROM p GROUP BY source_platform, state, city, tx, scope, facet, value, as_of HAVING count(*) >= {MIN_N}
"""


_FIELDS = [
    {"name": "source_platform", "type": "text"}, {"name": "state", "type": "text"}, {"name": "city", "type": "text"},
    {"name": "transaction_type", "type": "text"}, {"name": "property_type", "type": "text"}, {"name": "sub_type", "type": "text"},
    {"name": "bedrooms", "type": "text"}, {"name": "as_of", "type": "date"}, {"name": "n", "type": "integer"},
    {"name": "price_p10", "type": "numeric", "unit": "INR"}, {"name": "price_median", "type": "numeric", "unit": "INR"},
    {"name": "price_p90", "type": "numeric", "unit": "INR"},
]  # fmt: skip


def check_publishable(
    conn,
    schema: str,
    drop_id: str,
    tables: tuple[str, ...] = (TABLE,),
    contract: str | dict[str, str] = CONTRACT,
) -> None:
    """Fail closed unless the recorded drop owns this schema, is staged, and the receipt of EVERY named table is clean and complete."""
    validate_schema(schema)
    row = conn.execute(
        "SELECT status, staging_schema FROM intake.drop WHERE id = %s", (drop_id,)
    ).fetchone()
    if not row:
        raise ValueError(f"refusing to publish: no recorded drop {drop_id}")
    if row[1] != schema:
        raise ValueError(f"refusing to publish: drop {drop_id} owns schema {row[1]}, not {schema}")
    if row[0] not in ("staged", "merged"):
        raise ValueError(f"refusing to publish: drop {drop_id} is {row[0]}, not staged")
    for table in tables:
        want = contract[table] if isinstance(contract, dict) else contract
        r = conn.execute(
            "SELECT status, classified_as, match_basis, pii_columns, rows_expected, rows_loaded, file_sha256 FROM intake.receipt "
            "WHERE drop_id = %s AND staging_table = %s",
            (drop_id, staging_table_name(table)),
        ).fetchone()
        if not r:
            raise ValueError(f"refusing to publish: no receipt for {table} in drop {drop_id}")
        status, cls, basis, pii, expected, loaded, sha = r
        if isinstance(pii, str):  # psql text form of a text[]: "{}" or "{a,b}"
            pii = [x for x in pii.strip("{}").split(",") if x]
        expected, loaded = int(expected), int(loaded)
        problems = [
            m
            for ok, m in (
                (status == "ok", f"receipt status is {status}"),
                (cls == want, f"classified as {cls}, not {want}"),
                (basis == "shape", f"match basis is {basis}, not shape"),
                (not pii, f"uncleared privacy flags {list(pii or [])}"),
                (expected == loaded, f"rows loaded {loaded} differ from rows expected {expected}"),
                (bool(sha), "receipt has no source hash"),
            )
            if not ok
        ]
        if problems:
            raise ValueError("refusing to publish: " + f"{table}: " + "; ".join(problems))
        (n,) = conn.execute(f'SELECT count(*) FROM "{schema}"."{table}"').fetchone()
        if int(n) != loaded:
            raise ValueError(
                f"refusing to publish: staged table holds {n} rows, the receipt says {loaded}"
            )


def _staged_table(conn, drop_id: str) -> str:
    """The one city-listings table this drop staged (a drop is exactly one hand-supplied batch)."""
    found = [t for t in TABLES if conn.execute(
        "SELECT 1 FROM intake.receipt WHERE drop_id = %s AND staging_table = %s", (drop_id, staging_table_name(t))).fetchone()]
    if len(found) != 1:
        raise ValueError(f"refusing to publish: drop {drop_id} must stage exactly one of {TABLES}, found {found}")
    return found[0]


def merge_city_listings(conn, schema: str, drop_id: str) -> int:
    """Rebuild this drop's summaries + coverage receipt, write the catalog from whichever drop is currently published, and record the
    count on the receipt. One transaction; safe to rerun. `conn` is a psycopg connection or a PsqlConn."""
    check_publishable(conn, schema, drop_id, tables=())  # the recorded drop, its schema and status first
    table = _staged_table(conn, drop_id)
    check_publishable(conn, schema, drop_id, tables=(table,))
    part1 = (
        "Asking prices from portal listings, not sale prices. Each source and each capture date is its own row; sub_type 'all' mixes every "
        f"property type. A slice needs at least {MIN_N} listings. Of "
    )
    part2 = " listings delivered, "
    part3 = (
        f" passed the checks (sale prices under Rs {SALE_MIN:,}, rents under Rs {RENT_MIN:,}, and anything over Rs {PRICE_MAX:,} are excluded as "
        "data errors); n is the listings in the slice, not portal coverage. The exclusion counts are in the coverage view."
    )
    catalog = (
        "INSERT INTO intake.dataset_catalog (id, title, grain, geo_keys, fields, view_name, source, as_of, caveats) "
        "SELECT 'city_listing_summary', 'Asking-price summaries from portal listings (' || a.cities || ' cities)', "
        "'city x source x capture date x type x bedrooms', %s, %s::jsonb, 'city_listing_summary', "
        "'MacPc city listings (' || a.drops || '): ' || a.sources, a.as_of, "
        "%s || to_char(c.t, 'FM999999999') || %s || to_char(c.u, 'FM999999999') || %s "
        "FROM (SELECT max(as_of) AS as_of, count(DISTINCT city) AS cities, string_agg(DISTINCT drop_id, ', ' ORDER BY drop_id) AS drops, "
        "string_agg(DISTINCT source_platform, ', ' ORDER BY source_platform) AS sources FROM published.city_listing_summary) a "
        "CROSS JOIN LATERAL (SELECT COALESCE(sum(rows_total), 0) AS t, COALESCE(sum(rows_used), 0) AS u FROM published.city_listing_coverage) c "
        "ON CONFLICT (id) DO UPDATE SET title = EXCLUDED.title, grain = EXCLUDED.grain, geo_keys = EXCLUDED.geo_keys, fields = EXCLUDED.fields, "
        "source = EXCLUDED.source, as_of = EXCLUDED.as_of, caveats = EXCLUDED.caveats, published_at = now()"
    )
    have = {r[0] for r in conn.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = %s AND table_name = %s", (schema, table)).fetchall()}
    extra = _EXTRA_DETAIL if all(c in have for c in _DETAIL_COLS) else _EXTRA_NONE
    steps = [
        ("DROP TABLE IF EXISTS _cl_base", ()),
        (_BASE.format(schema=schema, table=table, extra=extra), ()),
        ("DELETE FROM ext_macpc.city_listing_summary WHERE drop_id = %s", (drop_id,)),
        ("DELETE FROM ext_macpc.city_listing_coverage WHERE drop_id = %s", (drop_id,)),
        ("DELETE FROM ext_macpc.city_size_summary WHERE drop_id = %s", (drop_id,)),
        ("DELETE FROM ext_macpc.city_locality_summary WHERE drop_id = %s", (drop_id,)),
        ("DELETE FROM ext_macpc.city_facet WHERE drop_id = %s", (drop_id,)),
        (_SUMMARY, (drop_id,)),
        (_COVERAGE, (drop_id,)),
        (_SIZE, (drop_id,)),
        (_LOCALITY, (drop_id,)),
        (_FACET, (drop_id,)),
        (
            catalog,
            (
                ["state", "city"],
                json.dumps(_FIELDS),
                part1,
                part2,
                part3,
            ),
        ),
        ("UPDATE intake.drop SET status = 'merged' WHERE id = %s", (drop_id,)),
        (
            (
                "UPDATE intake.receipt SET note = 'merged city_listing_summary: ' || (SELECT count(*) FROM ext_macpc.city_listing_summary WHERE drop_id = %s)"
                " || ' summary rows; published drops: ' || COALESCE((SELECT string_agg(DISTINCT drop_id, ', ') FROM published.city_listing_summary), 'none') WHERE drop_id = %s AND staging_table = %s"
            ),
            (drop_id, drop_id, staging_table_name(table)),
        ),
    ]
    if hasattr(
        conn, "script"
    ):  # production: one psql run, one transaction (BEGIN ... COMMIT, ON_ERROR_STOP)
        conn.script(steps)
    else:
        with conn.transaction():
            for sql, params in steps:
                conn.execute(sql, params)
    return int(
        conn.execute(
            "SELECT count(*) FROM ext_macpc.city_listing_summary WHERE drop_id = %s", (drop_id,)
        ).fetchone()[0]
    )


class _Rows:
    def __init__(self, text: str):
        self.rows = [tuple(line.split("|")) for line in text.splitlines() if line != ""]

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


def _fill(sql: str, params) -> str:
    parts = sql.split("%s")
    if len(parts) - 1 != len(params):
        raise ValueError("parameter count mismatch")
    out = parts[0]
    for v, tail in zip(params, parts[1:], strict=True):
        out += (array_lit(v) if isinstance(v, list) else lit(v)) + tail
    return out


class PsqlConn:
    """The few psycopg calls merge needs, over DockerPsql (production has no direct database port). Values are quoted client-side with lit()."""

    def __init__(self, db):
        self.db = db

    def execute(self, sql: str, params=()):
        return _Rows(self.db.run(_fill(sql, params)))

    def script(self, steps) -> None:
        self.db.run("BEGIN;\n" + "\n".join(_fill(s, p) + ";" for s, p in steps) + "\nCOMMIT;")
