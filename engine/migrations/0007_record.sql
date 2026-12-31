CREATE TABLE record (
    id              bigserial PRIMARY KEY,
    source_id       text        NOT NULL,
    url             text        NOT NULL,
    kind            text        NOT NULL,
    fields          jsonb       NOT NULL,
    observed_at     timestamptz NOT NULL,
    snapshot_sha256 text        NOT NULL,
    adapter_version text        NOT NULL,
    ordinal         integer     NOT NULL,
    UNIQUE (source_id, url, snapshot_sha256, adapter_version, ordinal)
);
CREATE INDEX record_by_source_kind ON record (source_id, kind, observed_at DESC);
CREATE INDEX record_fields_gin ON record USING gin (fields);
