-- Rent and commercial price cards (Nash 2026-11-26): their OWN table, never mixed into the sale residential cards in locality_card_calc.
-- Rent never blends with sale; commercial never with residential; a card is never a single figure; a range needs a minimum number of
-- distinct listings; the unit (total, per sqft, per month, per sqft per month) is part of the key so a rent card cannot be read as a sale card.
-- Design: docs/platform/DATA_MODEL_PLAN_RENT_COMMERCIAL.md. The existing sale cards and their view are untouched.
CREATE TABLE market_card_calc (
  area_id bigint NOT NULL REFERENCES area(id),
  listing_type text NOT NULL CHECK (listing_type IN ('sale', 'rent')),
  segment text NOT NULL CHECK (segment IN ('residential', 'commercial')),
  ptype text NOT NULL,
  area_basis text NOT NULL CHECK (area_basis IN ('carpet', 'built_up', 'super_built_up', 'unknown')),
  price_unit text NOT NULL CHECK (price_unit IN ('total', 'per_sqft', 'per_month', 'per_sqft_per_month')),
  tier text NOT NULL CHECK (tier IN ('range', 'coming_soon', 'updating')),
  low numeric,
  high numeric,
  -- the TYPICAL band (middle 80 percent, p10 to p90) for a well-sampled bucket; low and high stay the full observed range widened 15 percent
  typical_low numeric,
  typical_high numeric,
  n_listings integer NOT NULL DEFAULT 0 CHECK (n_listings >= 0),  -- distinct native listing ids behind the card
  n_families integer NOT NULL DEFAULT 0 CHECK (n_families >= 0),  -- distinct source families
  families_used integer NOT NULL DEFAULT 0,
  -- single-source ranges are allowed and labelled; two or more families is a confidence UPGRADE ('corroborated'), never a display gate
  confidence text NOT NULL DEFAULT 'indicative' CHECK (confidence IN ('indicative', 'corroborated')),
  price_as_of date,
  date_basis text CHECK (date_basis IN ('source_observed', 'acquired_only')),
  insufficient_consensus boolean NOT NULL DEFAULT false,
  suppressed boolean NOT NULL DEFAULT false,
  computed_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (area_id, listing_type, segment, ptype, area_basis, price_unit),
  CHECK (confidence = 'indicative' OR n_families >= 2),
  CHECK ((typical_low IS NULL AND typical_high IS NULL)
      OR (tier = 'range' AND n_listings >= 20 AND typical_low > 0 AND low <= typical_low AND typical_low <= typical_high AND typical_high <= high)),
  CHECK ((segment = 'residential' AND ptype IN ('flat', 'house', 'plot'))
      OR (segment = 'commercial' AND ptype IN ('office', 'shop', 'showroom', 'warehouse', 'commercial_land', 'other_commercial'))),
  CHECK ((listing_type = 'sale' AND price_unit IN ('total', 'per_sqft'))
      OR (listing_type = 'rent' AND price_unit IN ('per_month', 'per_sqft_per_month'))),
  -- numbers only on a real range; a range needs low > 0, low <= high and at least 5 distinct listings
  CHECK ((tier = 'range' AND low IS NOT NULL AND high IS NOT NULL AND low > 0 AND low <= high AND n_listings >= 5)
      OR (tier <> 'range' AND low IS NULL AND high IS NULL))
);

-- Public view: aggregates only, same masking rule as published.locality_card (a suppressed card shows "updating" with no numbers).
-- It serves BOTH levels: a locality card and a city card (city x type x sale/rent, and the city-level fallback where a locality name is
-- ambiguous). A retired locality (0042, the old Ahmedabad GIFT City) never appears. No figure column, and no source name, URL or title.
CREATE VIEW published.market_card AS
SELECT a.level::text AS level,
       CASE WHEN a.level = 'city' THEN a.name ELSE c.name END AS city,
       st.name AS state,
       slugify(a.name) AS slug, a.name,
       k.listing_type, k.segment, k.ptype, k.area_basis, k.price_unit,
       CASE WHEN k.suppressed THEN 'updating' ELSE k.tier END AS tier,
       CASE WHEN NOT k.suppressed THEN k.low END AS low,
       CASE WHEN NOT k.suppressed THEN k.high END AS high,
       CASE WHEN NOT k.suppressed THEN k.typical_low END AS typical_low,
       CASE WHEN NOT k.suppressed THEN k.typical_high END AS typical_high,
       CASE WHEN NOT k.suppressed THEN k.n_listings END AS n_listings,
       CASE WHEN NOT k.suppressed THEN k.n_families END AS n_families,
       CASE WHEN NOT k.suppressed THEN k.confidence END AS confidence,
       CASE WHEN NOT k.suppressed THEN k.price_as_of END AS price_as_of,
       CASE WHEN NOT k.suppressed THEN k.date_basis END AS date_basis,
       CASE WHEN NOT k.suppressed THEN k.insufficient_consensus END AS insufficient_consensus,
       k.computed_at
FROM market_card_calc k
JOIN area a ON a.id = k.area_id AND a.level IN ('city', 'locality')
LEFT JOIN area c ON c.id = a.parent_id AND a.level = 'locality'
LEFT JOIN area st ON st.id = CASE WHEN a.level = 'city' THEN a.parent_id ELSE c.parent_id END
WHERE NOT EXISTS (SELECT 1 FROM retired_locality r WHERE r.area_id = a.id);

GRANT SELECT ON published.market_card TO atlas_public;
REVOKE ALL ON market_card_calc FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON market_card_calc TO atlas_admin;
