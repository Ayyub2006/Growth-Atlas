-- Core platform schema (spec §16a-g, Plan 1 Task 1)
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

DO $$ BEGIN
  CREATE TYPE measure_type AS ENUM ('asking_price','registered_txn_index',
    'lender_valuation_index','statutory_rate','supply','rent','context');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE area_level AS ENUM ('country','state','district','city','locality');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- Group roles (cluster-wide; created once)
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='atlas_public') THEN
    CREATE ROLE atlas_public NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='atlas_admin') THEN
    CREATE ROLE atlas_admin NOLOGIN; END IF;
END $$;

CREATE TABLE source_registry (
  id text PRIMARY KEY,
  origin_family text NOT NULL,
  measure_type measure_type NOT NULL,
  routes jsonb NOT NULL DEFAULT '{}'::jsonb,
  licence_note text,
  allowed_area_levels area_level[] NOT NULL CHECK (cardinality(allowed_area_levels) > 0),
  enabled boolean NOT NULL DEFAULT true
);

CREATE TABLE import_ledger (
  batch_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  source_id text REFERENCES source_registry(id),
  route text,
  file_sha256 text,
  as_of date,
  rows_in int NOT NULL DEFAULT 0,
  inserted int NOT NULL DEFAULT 0,
  versioned int NOT NULL DEFAULT 0,
  skipped int NOT NULL DEFAULT 0,
  held int NOT NULL DEFAULT 0,
  quarantined int NOT NULL DEFAULT 0,
  linked int NOT NULL DEFAULT 0,
  reobserved int NOT NULL DEFAULT 0,
  outcome text NOT NULL CHECK (outcome IN ('staged','committed','rolled_back','failed','blocked')),
  reason text,
  operator text NOT NULL DEFAULT session_user,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE staging_row (
  batch_id uuid NOT NULL REFERENCES import_ledger(batch_id) ON DELETE CASCADE,
  row_no int NOT NULL,
  raw jsonb NOT NULL,
  norm jsonb,
  verdict text,
  PRIMARY KEY (batch_id, row_no)
);

CREATE TABLE area (
  id bigserial PRIMARY KEY,
  level area_level NOT NULL,
  name text NOT NULL,
  parent_id bigint REFERENCES area(id),
  state_code text,
  geom geometry(Geometry, 4326),
  UNIQUE NULLS NOT DISTINCT (level, parent_id, name)
);

CREATE TABLE area_alias (
  alias text NOT NULL,
  area_id bigint NOT NULL REFERENCES area(id),
  source_id text REFERENCES source_registry(id),
  UNIQUE NULLS NOT DISTINCT (alias, source_id)
);

CREATE TABLE locality_review (
  raw_name text NOT NULL,
  city_area_id bigint REFERENCES area(id),
  source_id text REFERENCES source_registry(id),
  first_seen date NOT NULL DEFAULT current_date,
  UNIQUE NULLS NOT DISTINCT (raw_name, city_area_id, source_id)
);

CREATE TABLE entity (
  id bigserial PRIMARY KEY,
  source_id text NOT NULL REFERENCES source_registry(id),
  source_key text NOT NULL,
  area_id bigint REFERENCES area(id),
  first_batch uuid REFERENCES import_ledger(batch_id),
  first_seen date,
  last_seen date,
  UNIQUE (source_id, source_key)
);

CREATE TABLE observation (
  id bigserial PRIMARY KEY,
  entity_id bigint NOT NULL REFERENCES entity(id) ON DELETE CASCADE,
  batch_id uuid NOT NULL REFERENCES import_ledger(batch_id),
  as_of date NOT NULL,
  fields jsonb NOT NULL,
  fields_hash text NOT NULL,
  UNIQUE (entity_id, as_of, fields_hash)
);

CREATE TABLE entity_link (
  entity_a bigint NOT NULL REFERENCES entity(id) ON DELETE CASCADE,
  entity_b bigint NOT NULL REFERENCES entity(id) ON DELETE CASCADE,
  batch_id uuid REFERENCES import_ledger(batch_id),
  PRIMARY KEY (entity_a, entity_b)
);

CREATE TABLE series_point (
  source_id text NOT NULL REFERENCES source_registry(id),
  measure_type measure_type NOT NULL,
  area_id bigint NOT NULL REFERENCES area(id),
  source_label text NOT NULL,
  period text NOT NULL,
  base text NOT NULL DEFAULT '',
  value numeric NOT NULL,
  batch_id uuid REFERENCES import_ledger(batch_id),
  UNIQUE (source_id, area_id, period, base)
);

CREATE FUNCTION series_area_level_ok() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE lvl area_level; allowed area_level[]; src_measure measure_type;
BEGIN
  SELECT level INTO lvl FROM area WHERE id = NEW.area_id;
  SELECT allowed_area_levels, measure_type INTO allowed, src_measure
    FROM source_registry WHERE id = NEW.source_id;
  IF NEW.measure_type IS DISTINCT FROM src_measure THEN
    RAISE EXCEPTION 'measure % does not match source % (%)', NEW.measure_type, NEW.source_id, src_measure;
  END IF;
  IF NOT (lvl = ANY(allowed)) THEN
    RAISE EXCEPTION 'source % may not attach series to area level %', NEW.source_id, lvl;
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER series_area_level_ok BEFORE INSERT OR UPDATE ON series_point
  FOR EACH ROW EXECUTE FUNCTION series_area_level_ok();

CREATE SCHEMA published;
GRANT USAGE ON SCHEMA published TO atlas_public;
ALTER DEFAULT PRIVILEGES IN SCHEMA published GRANT SELECT ON TABLES TO atlas_public;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM atlas_public;
