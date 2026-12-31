-- Market price history (2026-11-26): one row per card per card date (price_as_of), written by market.build_cards after every
-- rebuild. The card's own date_basis is kept: today every card is 'acquired_only' (dated by OUR collection, not a listing's
-- own date), so a chart may say "asking prices as collected on <date>" and never "observed" or "sold". A card covers every
-- listing known up to that date, not only that day's crawl. Rebuilding the same data upserts the same rows (nothing invented);
-- a point is added only when a later collection arrives. The run day is never used as a date.
CREATE TABLE market_card_history (
  observed_on date NOT NULL,
  area_id bigint NOT NULL REFERENCES area(id),
  listing_type text NOT NULL,
  segment text NOT NULL,
  ptype text NOT NULL,
  area_basis text NOT NULL,
  price_unit text NOT NULL,
  low numeric NOT NULL,
  high numeric NOT NULL,
  typical_low numeric,
  typical_high numeric,
  n_listings integer NOT NULL,
  n_families integer NOT NULL,
  confidence text NOT NULL,
  date_basis text NOT NULL CHECK (date_basis IN ('source_observed', 'acquired_only')),
  recorded_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (observed_on, area_id, listing_type, segment, ptype, area_basis, price_unit)
);

CREATE VIEW published.market_trend AS
SELECT h.observed_on, a.level::text AS level,
       CASE WHEN a.level = 'city' THEN a.name ELSE c.name END AS city,
       st.name AS state, slugify(a.name) AS slug, a.name,
       h.listing_type, h.segment, h.ptype, h.area_basis, h.price_unit,
       h.low, h.high, h.typical_low, h.typical_high, h.n_listings, h.n_families, h.confidence, h.date_basis
FROM market_card_history h
JOIN area a ON a.id = h.area_id AND a.level IN ('city', 'locality')
LEFT JOIN area c ON c.id = a.parent_id AND a.level = 'locality'
LEFT JOIN area st ON st.id = CASE WHEN a.level = 'city' THEN a.parent_id ELSE c.parent_id END
WHERE NOT EXISTS (SELECT 1 FROM retired_locality r WHERE r.area_id = a.id);

GRANT SELECT ON published.market_trend TO atlas_public;
