CREATE TABLE robots_cache (
    host_key   text PRIMARY KEY,
    status     integer,
    body       text        NOT NULL DEFAULT '',
    outcome    text        NOT NULL
               CHECK (outcome IN ('rules', 'allow_all', 'deny_all', 'unavailable', 'unparseable')),
    fetched_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL
);
