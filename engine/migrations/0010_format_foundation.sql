ALTER TABLE snapshot ADD COLUMN decode jsonb NOT NULL DEFAULT '{}'::jsonb;

CREATE TABLE quarantine (
    id              bigserial PRIMARY KEY,
    source_id       text        NOT NULL,
    url             text        NOT NULL,
    url_fp          text        NOT NULL,
    snapshot_sha256 text,
    ordinal         integer     NOT NULL DEFAULT 0,
    stage           text        NOT NULL,
    error_code      text        NOT NULL,
    detail          text        NOT NULL DEFAULT '',
    raw_excerpt     text        NOT NULL DEFAULT '',
    parser_version  text        NOT NULL DEFAULT '',
    status          text        NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'fixed', 'ignored')),
    attempts        integer     NOT NULL DEFAULT 1,
    first_seen      timestamptz NOT NULL,
    last_seen       timestamptz NOT NULL
);
CREATE UNIQUE INDEX quarantine_key
    ON quarantine (url_fp, (coalesce(snapshot_sha256, '')), ordinal, stage);
CREATE INDEX quarantine_open ON quarantine (source_id, status);
