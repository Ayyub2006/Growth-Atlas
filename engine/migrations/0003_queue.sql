CREATE TABLE queue (
    id               bigserial PRIMARY KEY,
    source_id        text        NOT NULL,
    url              text        NOT NULL,
    fingerprint      text        NOT NULL,
    priority         integer     NOT NULL DEFAULT 0,
    depth            integer     NOT NULL DEFAULT 0,
    state            text        NOT NULL DEFAULT 'pending'
                     CHECK (state IN ('pending', 'leased', 'done', 'failed', 'dead')),
    attempts         integer     NOT NULL DEFAULT 0,
    not_before       timestamptz NOT NULL,
    lease_expires_at timestamptz,
    leased_by        text,
    last_error       text,
    created_at       timestamptz NOT NULL,
    updated_at       timestamptz NOT NULL,
    UNIQUE (source_id, fingerprint)
);
CREATE INDEX queue_pending ON queue (source_id, priority DESC, id) WHERE state = 'pending';
CREATE INDEX queue_leased ON queue (lease_expires_at) WHERE state = 'leased';
