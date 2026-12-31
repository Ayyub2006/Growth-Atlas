-- State-level totals for the State page (counts only, never prices).
-- Listings: every distinct listing identity by type and segment, and how many are usable for ranges (tiers A/B/C);
-- excluded rows (tier X) are kept in fact.listing and only counted here. Groups under 5 are hidden.
CREATE VIEW published.state_listing_totals AS
SELECT st.name AS state, f.listing_type, f.segment,
       count(*)::int AS n,
       count(*) FILTER (WHERE f.tier IN ('A', 'B', 'C'))::int AS usable
FROM fact.listing f
JOIN area c ON c.id = f.city_area_id AND c.level = 'city'
JOIN area st ON st.id = c.parent_id
GROUP BY st.name, f.listing_type, f.segment
HAVING count(*) >= 5;

-- Exact usable listings per city (every type and segment, tiers A/B/C): the city ranking's total, never a sum of the
-- suppressed mix groups. Cities under 5 usable listings are hidden.
CREATE VIEW published.city_listing_totals AS
SELECT c.name AS city, st.name AS state, count(*)::int AS n,
       count(*) FILTER (WHERE f.tier IN ('A', 'B', 'C'))::int AS usable
FROM fact.listing f
JOIN area c ON c.id = f.city_area_id AND c.level = 'city'
JOIN area st ON st.id = c.parent_id
GROUP BY c.name, st.name
HAVING count(*) FILTER (WHERE f.tier IN ('A', 'B', 'C')) >= 5;

-- Government land-rate (Jantri) coverage from the latest loaded rates file: context only, never a market price.
CREATE VIEW published.jantri_coverage AS
WITH latest AS (
  SELECT id, loaded_at FROM raw.file_batch WHERE file_name LIKE 'jantri\_rates\_%' ORDER BY id DESC LIMIT 1
)
SELECT count(*)::int AS rows,
       count(DISTINCT r.data->>'node_id')::int AS villages,  -- node_id: same-named villages in two talukas stay two
       count(DISTINCT r.data->>'district_name')::int AS districts,
       max(l.loaded_at) AS as_of
FROM latest l JOIN raw.row r ON r.batch_id = l.id;

GRANT SELECT ON published.state_listing_totals, published.city_listing_totals, published.jantri_coverage TO atlas_public;
