CREATE TABLE listing_observation (
    id                 bigserial PRIMARY KEY,
    record_id          bigint      NOT NULL UNIQUE REFERENCES record (id) ON DELETE CASCADE,
    run_id             bigint,
    source_id          text        NOT NULL,
    url                text        NOT NULL,
    observed_at        timestamptz NOT NULL,
    snapshot_sha256    text        NOT NULL,
    title              text,
    price_inr          numeric,
    price_low          numeric,
    price_high         numeric,
    price_basis        text,
    price_per_sqft     numeric,
    area_sqft          numeric,
    area_kind          text,
    areas              jsonb       NOT NULL DEFAULT '[]'::jsonb,
    bhk                numeric,
    bhk_kind           text,
    listed_date        date,
    listed_granularity text,
    locality_key       text,
    locality_score     real,
    raw                jsonb       NOT NULL DEFAULT '{}'::jsonb,
    meta               jsonb       NOT NULL DEFAULT '{}'::jsonb,
    extra              jsonb       NOT NULL DEFAULT '{}'::jsonb,
    issues             jsonb       NOT NULL DEFAULT '[]'::jsonb,
    needs_review       boolean     NOT NULL DEFAULT false,
    usable             boolean     NOT NULL DEFAULT true,
    parser_version     integer     NOT NULL,
    projected_at       timestamptz NOT NULL
);
CREATE INDEX listing_observation_source ON listing_observation (source_id, observed_at DESC);
CREATE INDEX listing_observation_locality ON listing_observation (locality_key, observed_at DESC);
CREATE INDEX listing_observation_run ON listing_observation (run_id);

CREATE TABLE drift_observation (
    id          bigserial PRIMARY KEY,
    source_id   text        NOT NULL,
    run_id      bigint      NOT NULL,
    observed_at timestamptz NOT NULL,
    cards       integer     NOT NULL,
    fill_rates  jsonb       NOT NULL,
    winners     jsonb       NOT NULL DEFAULT '{}'::jsonb,
    warnings    jsonb       NOT NULL DEFAULT '[]'::jsonb
);
CREATE INDEX drift_by_source ON drift_observation (source_id, observed_at DESC);

ALTER TABLE run ADD COLUMN projected integer NOT NULL DEFAULT 0;
ALTER TABLE run ADD COLUMN drift_warnings integer NOT NULL DEFAULT 0;
