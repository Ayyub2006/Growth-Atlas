CREATE TABLE snapshot (
    id               bigserial PRIMARY KEY,
    source_id        text        NOT NULL,
    url              text        NOT NULL,
    fingerprint      text        NOT NULL,
    status           integer     NOT NULL,
    sha256           text        NOT NULL,
    byte_length      integer     NOT NULL,
    content_type     text,
    charset_original text,
    redaction_count  integer     NOT NULL DEFAULT 0,
    headers          jsonb       NOT NULL DEFAULT '{}'::jsonb,
    timings          jsonb       NOT NULL DEFAULT '{}'::jsonb,
    evidence_only    boolean     NOT NULL DEFAULT false,
    fetched_at       timestamptz NOT NULL
);
CREATE INDEX snapshot_by_url ON snapshot (source_id, fingerprint, fetched_at DESC);
CREATE INDEX snapshot_by_sha ON snapshot (sha256);
