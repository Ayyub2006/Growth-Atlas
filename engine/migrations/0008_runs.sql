CREATE TABLE run (
    id             bigserial PRIMARY KEY,
    source_id      text        NOT NULL,
    mode           text        NOT NULL,
    started_at     timestamptz NOT NULL,
    ended_at       timestamptz,
    status         text        NOT NULL DEFAULT 'running'
                   CHECK (status IN ('running', 'finished', 'crashed')),
    stopped_reason text,
    records_saved  integer     NOT NULL DEFAULT 0,
    parse_errors   integer     NOT NULL DEFAULT 0
);
CREATE INDEX run_by_source ON run (source_id, started_at DESC);

CREATE TABLE request_log (
    id       bigserial PRIMARY KEY,
    run_id   bigint      NOT NULL REFERENCES run (id) ON DELETE CASCADE,
    source_id text       NOT NULL,
    host     text        NOT NULL,
    url_fp   text        NOT NULL,
    path     text        NOT NULL,
    status   integer,
    kind     text        NOT NULL,
    wait_ms  double precision NOT NULL DEFAULT 0,
    ttfb_ms  double precision NOT NULL DEFAULT 0,
    total_ms double precision NOT NULL DEFAULT 0,
    bytes    integer     NOT NULL DEFAULT 0,
    error    text,
    at       timestamptz NOT NULL
);
CREATE INDEX request_log_by_run ON request_log (run_id);
CREATE INDEX request_log_by_time ON request_log (at);
