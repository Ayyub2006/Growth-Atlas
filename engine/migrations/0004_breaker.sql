CREATE TABLE breaker (
    host             text PRIMARY KEY,
    state            text        NOT NULL DEFAULT 'closed'
                     CHECK (state IN ('closed', 'open', 'probing')),
    streak           integer     NOT NULL DEFAULT 0,
    cooldown_seconds integer     NOT NULL DEFAULT 3600,
    opened_at        timestamptz,
    probing_since    timestamptz
);
