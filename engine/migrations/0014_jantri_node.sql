-- Tracker for the Gujarat Jantri (garvi) hierarchy: what has been listed and what is still pending.
-- `status` says whether this node's children have been listed; `rates_status` is for villages only.
CREATE TABLE jantri_node (
    node_id       text        PRIMARY KEY,
    level         text        NOT NULL CHECK (level IN ('district', 'taluka', 'village')),
    parent_id     text,
    code          text        NOT NULL,
    name          text        NOT NULL,
    status        text        NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'done', 'failed')),
    rates_status  text        NOT NULL DEFAULT 'pending' CHECK (rates_status IN ('pending', 'done', 'blocked')),
    children      integer,
    fetched_at    timestamptz,
    note          text
);
CREATE INDEX jantri_node_parent_idx ON jantri_node (parent_id);
