-- BHK (bedrooms) carried from the identity's chosen staged row into fact.listing (2026-11-26). Kept as given: 2.5 stays 2.5,
-- never folded into 2; values outside 1..10 or non-numeric are unknown (NULL), never guessed.
ALTER TABLE fact.listing ADD COLUMN bhk numeric(3, 1) CHECK (bhk IS NULL OR (bhk >= 1 AND bhk <= 10));

-- Price bands by BHK for flats and houses (plots excluded), buy and rent apart, city level (tiers A/B/C) and reviewed
-- locality level (tiers A/B) as for the market cards. A group of 5+ listings is a range; 2-4 is published as LIMITED evidence
-- (exact n, observed min-max, flagged); a single listing is never shown (it would expose one listing's price). The typical
-- band (p10-p90) only from 20. low/high are the observed min/max of those listings.
CREATE VIEW published.bhk_band AS
WITH f AS (
  SELECT l.*, CASE WHEN l.bhk >= 5 THEN '5+' ELSE trim(trailing '.' from trim(trailing '0' from l.bhk::text)) END AS grp
  FROM fact.listing l
  WHERE l.bhk IS NOT NULL AND l.ptype IN ('flat', 'house') AND l.tier IN ('A', 'B', 'C') AND l.price_inr > 0
), scoped AS (
  SELECT 'city'::text AS level, city_area_id AS scope_id, f.* FROM f WHERE city_area_id IS NOT NULL
  UNION ALL
  SELECT 'locality', area_id, f.* FROM f WHERE area_id IS NOT NULL AND tier IN ('A', 'B')
), agg AS (
  SELECT level, scope_id, listing_type, ptype, grp AS bhk, count(*)::int AS n_listings, count(*) < 5 AS limited,
         min(price_inr) AS low, max(price_inr) AS high,
         CASE WHEN count(*) >= 20 THEN percentile_cont(0.1) WITHIN GROUP (ORDER BY price_inr) END AS typical_low,
         CASE WHEN count(*) >= 20 THEN percentile_cont(0.9) WITHIN GROUP (ORDER BY price_inr) END AS typical_high,
         max(last_seen)::date AS price_as_of
  FROM scoped GROUP BY 1, 2, 3, 4, 5 HAVING count(*) >= 2
)
SELECT g.level, CASE WHEN a.level = 'city' THEN a.name ELSE c.name END AS city, st.name AS state, slugify(a.name) AS slug,
       a.name, g.listing_type, g.ptype, g.bhk, g.n_listings, g.limited, g.low, g.high, g.typical_low, g.typical_high, g.price_as_of
FROM agg g
JOIN area a ON a.id = g.scope_id
LEFT JOIN area c ON c.id = a.parent_id AND a.level = 'locality'
LEFT JOIN area st ON st.id = CASE WHEN a.level = 'city' THEN a.parent_id ELSE c.parent_id END
WHERE NOT EXISTS (SELECT 1 FROM retired_locality r WHERE r.area_id = a.id);

GRANT SELECT ON published.bhk_band TO atlas_public;
