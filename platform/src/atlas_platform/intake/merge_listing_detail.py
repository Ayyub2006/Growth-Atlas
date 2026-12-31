"""Load every individual Gujarat portal listing (newest capture per advert) and its price history into ext_macpc.listing_detail / listing_observation
for the admin listing explorer. One row per (source, transaction, source-native listing id); a row with no native id is skipped (it cannot be told
apart from another advert). Admin-only data: nothing here is published or shown on a public page. Idempotent per drop; one transaction."""

from atlas_platform.intake.merge_gujarat import TABLES
from atlas_platform.intake.stage import staging_table_name

_NUM = "'^[0-9]{1,15}(\\.[0-9]+)?$'"


def _union(schema: str, tables: tuple[str, ...]) -> str:
    return " UNION ALL ".join(f'SELECT * FROM "{schema}"."{t}"' for t in tables)


def merge_listing_detail(conn, schema: str, drop_id: str) -> int:
    present = tuple(
        t
        for t in TABLES
        if conn.execute(
            "SELECT 1 FROM intake.receipt WHERE drop_id = %s AND staging_table = %s",
            (drop_id, staging_table_name(t)),
        ).fetchone()
    )
    if not present:
        raise ValueError(f"drop {drop_id} has none of the Gujarat listing tables")
    obs = tuple(
        t.replace("_latest", "_observations")
        for t in present
        if conn.execute(
            "SELECT 1 FROM intake.receipt WHERE drop_id = %s AND staging_table = %s",
            (drop_id, staging_table_name(t.replace("_latest", "_observations"))),
        ).fetchone()
    )
    base = f"""
CREATE TEMP TABLE _ld ON COMMIT DROP AS
SELECT DISTINCT ON (lkey) * FROM (
  SELECT btrim(source_id) || ':' || CASE WHEN listing_type = 'commercial_sale' THEN 'sale' ELSE btrim(listing_type) END || ':' || btrim(listing_id_native) AS lkey,
         btrim(source_id) AS source_id, listing_type, NULLIF(btrim(city), '') AS city, NULLIF(btrim(locality), '') AS locality, NULLIF(btrim(locality_key), '') AS locality_key,
         NULLIF(btrim(property_type), '') AS property_type, NULLIF(btrim(segment), '') AS segment, NULLIF(btrim(title), '') AS title,
         CASE WHEN price_inr ~ {_NUM} THEN price_inr::numeric END AS price_inr, CASE WHEN price_low ~ {_NUM} THEN price_low::numeric END AS price_low,
         CASE WHEN price_high ~ {_NUM} THEN price_high::numeric END AS price_high, NULLIF(btrim(price_basis), '') AS price_basis,
         CASE WHEN price_per_sqft ~ {_NUM} THEN price_per_sqft::numeric END AS price_per_sqft, CASE WHEN area_sqft ~ {_NUM} THEN area_sqft::numeric END AS area_sqft,
         NULLIF(btrim(area_kind), '') AS area_kind, NULLIF(btrim(bhk), '') AS bhk, NULLIF(btrim(listed_date), '') AS listed_date,
         COALESCE(NULLIF(raw::jsonb ->> 'link', ''), NULLIF(btrim(url), '')) AS link, btrim(listing_id_native) AS native_id,
         lower(btrim(usable)) IN ('true', 't', '1') AS usable, NULLIF(btrim(issues), '') AS issues, lower(btrim(needs_review)) IN ('true', 't', '1') AS needs_review,
         jsonb_strip_nulls(jsonb_build_object('raw', raw::jsonb, 'meta', meta::jsonb, 'extra', extra::jsonb, 'search_page', NULLIF(btrim(url), ''),
             'areas', areas::jsonb, 'locality_score', NULLIF(btrim(locality_score), ''), 'parser_version', NULLIF(btrim(parser_version), ''))) AS extra,
         ext_macpc.safe_date(left(NULLIF(btrim(observed_at), ''), 10))::timestamptz AS seen
  FROM ({_union(schema, present)}) t WHERE NULLIF(btrim(listing_id_native), '') IS NOT NULL AND NULLIF(btrim(source_id), '') IS NOT NULL
) x ORDER BY lkey, seen DESC NULLS LAST
"""
    steps = [("DROP TABLE IF EXISTS _ld", ()), (base, ())]
    steps.append(
        (
            """INSERT INTO ext_macpc.listing_detail (lkey, source_id, listing_type, city, locality, locality_key, property_type, segment, title, price_inr, price_low,
  price_high, price_basis, price_per_sqft, area_sqft, area_kind, bhk, listed_date, link, native_id, usable, issues, needs_review, extra, first_seen, last_seen, drop_id)
SELECT lkey, source_id, listing_type, city, locality, locality_key, property_type, segment, title, price_inr, price_low, price_high, price_basis, price_per_sqft,
  area_sqft, area_kind, bhk, listed_date, link, native_id, usable, issues, needs_review, extra, seen, seen, %s FROM _ld
ON CONFLICT (lkey) DO UPDATE SET city = EXCLUDED.city, locality = EXCLUDED.locality, locality_key = EXCLUDED.locality_key, property_type = EXCLUDED.property_type,
  segment = EXCLUDED.segment, title = EXCLUDED.title, price_inr = EXCLUDED.price_inr, price_low = EXCLUDED.price_low, price_high = EXCLUDED.price_high,
  price_basis = EXCLUDED.price_basis, price_per_sqft = EXCLUDED.price_per_sqft, area_sqft = EXCLUDED.area_sqft, area_kind = EXCLUDED.area_kind, bhk = EXCLUDED.bhk,
  listed_date = EXCLUDED.listed_date, link = EXCLUDED.link, usable = EXCLUDED.usable, issues = EXCLUDED.issues, needs_review = EXCLUDED.needs_review,
  extra = EXCLUDED.extra, first_seen = LEAST(ext_macpc.listing_detail.first_seen, EXCLUDED.first_seen), last_seen = GREATEST(ext_macpc.listing_detail.last_seen, EXCLUDED.last_seen), drop_id = EXCLUDED.drop_id, loaded_at = now()""",
            (drop_id,),
        )
    )
    for t in obs:
        steps.append(
            (
                f"""INSERT INTO ext_macpc.listing_observation (lkey, observed_on, price_inr, area_sqft)
SELECT DISTINCT ON (k, d) k, d, p, a FROM (
  SELECT btrim(source_id) || ':' || CASE WHEN listing_type = 'commercial_sale' THEN 'sale' ELSE btrim(listing_type) END || ':' || btrim(listing_id_native) AS k,
         ext_macpc.safe_date(left(NULLIF(btrim(observed_at), ''), 10)) AS d, CASE WHEN price_inr ~ {_NUM} THEN price_inr::numeric END AS p,
         CASE WHEN area_sqft ~ {_NUM} THEN area_sqft::numeric END AS a
  FROM "{schema}"."{t}" WHERE NULLIF(btrim(listing_id_native), '') IS NOT NULL) o WHERE d IS NOT NULL AND k IN (SELECT lkey FROM _ld)
ON CONFLICT (lkey, observed_on) DO UPDATE SET price_inr = EXCLUDED.price_inr, area_sqft = EXCLUDED.area_sqft""",
                (),
            )
        )
    conn.script(steps)  # one transaction: the temp table lives inside it
    return int(
        conn.execute(
            "SELECT count(*) FROM ext_macpc.listing_detail WHERE drop_id = %s", (drop_id,)
        ).fetchone()[0]
    )
