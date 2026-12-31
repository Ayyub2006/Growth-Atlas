-- Fact layer: one row per listing IDENTITY built from staging (latest sighting wins), with a quality tier and the reason for any exclusion.
-- Nothing is deleted: tier X rows stay (with x_reason) and are simply never aggregated into cards. ADMIN-ONLY like raw and stage.
CREATE SCHEMA fact;
REVOKE ALL ON SCHEMA fact FROM PUBLIC;

CREATE TABLE fact.listing (
  identity_key text PRIMARY KEY,
  family text NOT NULL,
  listing_type text NOT NULL CHECK (listing_type IN ('sale', 'rent')),
  segment text NOT NULL CHECK (segment IN ('residential', 'commercial')),
  ptype text,  -- the card type: flat | house | plot | office | shop | showroom | warehouse | commercial_land | other_commercial (NULL = unsupported)
  city text,
  city_area_id bigint REFERENCES area(id),
  locality_text text,
  area_id bigint REFERENCES area(id),  -- the matched locality; NULL = city-level evidence only
  tier text NOT NULL CHECK (tier IN ('A', 'B', 'C', 'X')),
  x_reason text,
  price_inr numeric,
  price_unit text NOT NULL CHECK (price_unit IN ('total', 'per_month')),
  area_card_sqft numeric,
  area_basis text,
  n_sightings integer NOT NULL CHECK (n_sightings >= 1),
  first_seen timestamptz,
  last_seen timestamptz,
  link_quality text NOT NULL CHECK (link_quality IN ('direct', 'project', 'none')),
  stage_flags text[] NOT NULL DEFAULT '{}',
  rule_version integer NOT NULL DEFAULT 1,
  built_at timestamptz NOT NULL DEFAULT now(),
  CHECK ((tier = 'X') = (x_reason IS NOT NULL))
);
CREATE INDEX fact_listing_area_idx ON fact.listing (area_id) WHERE tier IN ('A', 'B');
CREATE INDEX fact_listing_city_idx ON fact.listing (city_area_id) WHERE tier IN ('A', 'B', 'C');

REVOKE ALL ON ALL TABLES IN SCHEMA fact FROM PUBLIC;
GRANT USAGE ON SCHEMA fact TO atlas_admin;
GRANT SELECT, INSERT, UPDATE, DELETE ON fact.listing TO atlas_admin;
