-- Count views for the site's charts: property-type mix and BHK mix per city, from usable fact listings (tiers A, B, C).
-- Counts only, never prices; any group under 5 listings is hidden (the same minimum sample as a price band).
CREATE VIEW published.city_listing_mix AS
SELECT c.name AS city, st.name AS state, f.listing_type, f.segment, f.ptype, count(*)::int AS n
FROM fact.listing f
JOIN area c ON c.id = f.city_area_id AND c.level = 'city'
LEFT JOIN area st ON st.id = c.parent_id
WHERE f.tier IN ('A', 'B', 'C') AND f.ptype IS NOT NULL
GROUP BY c.name, st.name, f.listing_type, f.segment, f.ptype
HAVING count(*) >= 5;

CREATE VIEW published.city_bhk_mix AS
WITH b AS (
  SELECT f.identity_key, f.city_area_id, f.listing_type, max(s.bhk) AS bhk
  FROM fact.listing f JOIN stage.listing_row s ON s.identity_key = f.identity_key
  WHERE f.tier IN ('A', 'B', 'C') AND f.segment = 'residential' AND f.ptype = 'flat' AND s.bhk ~ '^[1-9]$'
  GROUP BY f.identity_key, f.city_area_id, f.listing_type
)
SELECT c.name AS city, st.name AS state, b.listing_type, b.bhk, count(*)::int AS n
FROM b JOIN area c ON c.id = b.city_area_id AND c.level = 'city' LEFT JOIN area st ON st.id = c.parent_id
GROUP BY c.name, st.name, b.listing_type, b.bhk
HAVING count(*) >= 5;

-- GujRERA projects by declared completion year (a count of projects, not units), by district.
CREATE VIEW published.gujrera_completion_year AS
SELECT g.fields->>'district' AS district, extract(year FROM (g.fields->>'completion_date')::date)::int AS year, count(*)::int AS n
FROM gujrera_latest g
WHERE g.fields->>'completion_date' ~ '^\d{4}-\d{2}-\d{2}'
GROUP BY 1, 2;

GRANT SELECT ON published.city_listing_mix, published.city_bhk_mix, published.gujrera_completion_year TO atlas_public;
