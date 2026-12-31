CREATE TABLE gate_usage (
    source_id   text    NOT NULL,
    day         date    NOT NULL,
    probe_count integer NOT NULL DEFAULT 0,
    fetch_count integer NOT NULL DEFAULT 0,
    PRIMARY KEY (source_id, day)
);

CREATE TABLE source_state (
    source_id      text PRIMARY KEY,
    blocked_at     timestamptz,
    blocked_reason text,
    cleared_by     text,
    cleared_at     timestamptz,
    clear_reason   text
);
