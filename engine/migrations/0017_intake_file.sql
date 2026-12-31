-- One row per intake file: what it looked like, so the next file of the same producer is compared against it.
CREATE TABLE intake_file (
    file_sha256  text        PRIMARY KEY,
    producer     text        NOT NULL,
    as_of        date        NOT NULL,
    rows         integer     NOT NULL,
    profile      jsonb       NOT NULL,
    held         boolean     NOT NULL,
    hold_reasons text[]      NOT NULL DEFAULT '{}',
    created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX intake_file_producer_idx ON intake_file (producer, as_of DESC);
