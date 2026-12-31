-- Data intake platform control schema (docs/platform/INTAKE_PLATFORM_20261128.md). Control tables only: staging data lives in
-- per-drop schemas intake_<drop> created by the intake tool, and no role used by the site or the public API can read any of it.
CREATE SCHEMA IF NOT EXISTS intake;

CREATE TABLE IF NOT EXISTS intake.drop (
    id              text PRIMARY KEY,              -- the drop's own id, e.g. v6_20261127
    source          text NOT NULL,                 -- who delivered it (macpc, upload, ...)
    label           text,                          -- release / file label as delivered
    manifest_sha256 text,
    staging_schema  text NOT NULL,
    status          text NOT NULL DEFAULT 'received',  -- received | staged | merged | rejected
    received_at     timestamptz NOT NULL DEFAULT now(),
    staged_at       timestamptz
);

-- One immutable receipt per table per drop: what arrived, what was loaded, how it classified, what is private.
CREATE TABLE IF NOT EXISTS intake.receipt (
    id            bigserial PRIMARY KEY,
    drop_id       text NOT NULL REFERENCES intake.drop (id),
    table_name    text NOT NULL,                   -- the file's table name as profiled
    staging_table text NOT NULL,
    file_sha256   text NOT NULL,
    bytes         bigint NOT NULL,
    rows_expected bigint NOT NULL,                 -- from the profile (every row of the file)
    rows_loaded   bigint,                          -- count(*) of the staging table after the load
    classified_as text,                            -- contract id, NULL = unclassified (never merged without review)
    score         numeric,
    match_basis   text,                            -- shape (columns checked) | family (routed by name/path only: NOT validated)
    pii_columns   text[] NOT NULL DEFAULT '{}',
    pii_cleared   jsonb NOT NULL DEFAULT '[]',     -- advisory flags a contract reviewed and cleared: column, flag, reason (audit)
    columns       jsonb NOT NULL,                  -- name, inferred type, null %, unique flag per column
    status        text NOT NULL,                   -- ok | row_mismatch | failed
    note          text,
    loaded_at     timestamptz NOT NULL DEFAULT now(),
    UNIQUE (drop_id, table_name)
);

-- What the site may read: written at publish time from a contract, one row per published view.
CREATE TABLE IF NOT EXISTS intake.dataset_catalog (
    id          text PRIMARY KEY,
    title       text NOT NULL,
    grain       text,
    geo_keys    text[] NOT NULL DEFAULT '{}',
    fields      jsonb NOT NULL DEFAULT '[]',
    view_name   text NOT NULL,
    source      text,
    as_of       date,
    caveats     text,
    published_at timestamptz NOT NULL DEFAULT now()
);

REVOKE ALL ON SCHEMA intake FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA intake FROM PUBLIC;

-- idempotent for databases that created the table before match_basis existed
ALTER TABLE intake.receipt ADD COLUMN IF NOT EXISTS match_basis text;
ALTER TABLE intake.receipt ADD COLUMN IF NOT EXISTS pii_cleared jsonb NOT NULL DEFAULT '[]';
