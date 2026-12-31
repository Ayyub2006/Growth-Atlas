-- Raw landing layer for delivered data drops (Nash 2026-11-26: nothing is lost). Every source row lands verbatim (all columns, as jsonb) with
-- its file sha256, row number and batch. ADMIN-ONLY: the public API role has no grant on this schema, the public views stay aggregates-only,
-- and contact columns are refused before landing (the contacts vault is the only place personal data may live).
CREATE SCHEMA raw;
REVOKE ALL ON SCHEMA raw FROM PUBLIC;

CREATE TABLE raw.file_batch (
  id bigserial PRIMARY KEY,
  drop_day text,
  file_name text NOT NULL,
  file_sha256 text NOT NULL UNIQUE CHECK (file_sha256 ~ '^[0-9a-f]{64}$'),  -- re-delivering the same file is a no-op
  bytes bigint NOT NULL,
  rows_declared integer NOT NULL,
  rows_loaded integer NOT NULL,
  row_grain text,
  key_column text,
  source_site text,
  parser_version text,
  collection_started text,
  collection_finished text,
  manifest jsonb NOT NULL,  -- the manifest entry for this file, verbatim
  loaded_by text NOT NULL,
  loaded_at timestamptz NOT NULL DEFAULT now(),
  CHECK (rows_loaded = rows_declared)
);

CREATE TABLE raw.row (
  batch_id bigint NOT NULL REFERENCES raw.file_batch(id) ON DELETE RESTRICT,
  row_number integer NOT NULL CHECK (row_number >= 1),
  data jsonb NOT NULL,  -- every source column, verbatim strings
  PRIMARY KEY (batch_id, row_number)
);

REVOKE ALL ON ALL TABLES IN SCHEMA raw FROM PUBLIC;
GRANT USAGE ON SCHEMA raw TO atlas_admin;
GRANT SELECT, INSERT ON raw.file_batch, raw.row TO atlas_admin;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA raw TO atlas_admin;
