-- Staging layer for listing files: one typed row per raw row, with a source-specific identity key and flags. Nothing is dropped or merged here
-- (identity is applied only when the fact layer is built). ADMIN-ONLY like raw: the public API role has no grant.
CREATE SCHEMA stage;
REVOKE ALL ON SCHEMA stage FROM PUBLIC;

CREATE TABLE stage.listing_row (
  batch_id bigint NOT NULL,
  row_number integer NOT NULL,
  family text NOT NULL CHECK (family IN ('magicbricks', 'squareyards', 'proptiger', 'indiaproperty')),
  file_kind text NOT NULL CHECK (file_kind IN ('latest', 'observation')),
  identity_key text NOT NULL,
  identity_method text NOT NULL CHECK (identity_method IN ('native', 'link_project', 'link_resale', 'content_hash')),
  native_id text,
  listing_type text NOT NULL CHECK (listing_type IN ('sale', 'rent')),
  segment text NOT NULL CHECK (segment IN ('residential', 'commercial')),
  price_unit text NOT NULL CHECK (price_unit IN ('total', 'per_month')),
  ptype_src text,
  ptype_title text,  -- the type the title's own head says (text before "for Sale"/"for Rent"); a conflict is flagged, never auto-corrected
  city text,
  locality_text text,
  bhk text,
  price_inr numeric,
  area_card_sqft numeric,
  area_card_basis text,
  area_slug_sqft numeric,
  area_slug_unit text,
  observed_at timestamptz,
  parser_version text,
  adapter_version text,
  source_usable boolean,
  source_needs_review boolean,  -- the Mac's flag, kept for the record, NOT trusted (it flags monthly rent wrongly)
  link_quality text NOT NULL CHECK (link_quality IN ('direct', 'project', 'none')),  -- provenance of the listing link, separate from identity
  price_role text NOT NULL CHECK (price_role IN ('asking', 'rent', 'starting')),  -- starting = developer 'starting from' (PropTiger): never in a range
  stage_flags text[] NOT NULL DEFAULT '{}',
  rule_version integer NOT NULL DEFAULT 1,
  staged_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (batch_id, row_number),
  FOREIGN KEY (batch_id, row_number) REFERENCES raw.row(batch_id, row_number)
);
CREATE INDEX stage_listing_identity_idx ON stage.listing_row (identity_key);

REVOKE ALL ON ALL TABLES IN SCHEMA stage FROM PUBLIC;
GRANT USAGE ON SCHEMA stage TO atlas_admin;
GRANT SELECT, INSERT ON stage.listing_row TO atlas_admin;
