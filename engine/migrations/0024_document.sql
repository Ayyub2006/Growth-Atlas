-- Original files downloaded as reference data (PDFs, spreadsheets, archives, pages), stored on disk by content hash.
CREATE TABLE document (
    id           bigserial PRIMARY KEY,
    source       text        NOT NULL,
    url          text        NOT NULL,
    sha256       text        NOT NULL,
    bytes        bigint      NOT NULL,
    content_type text        NOT NULL DEFAULT '',
    path         text        NOT NULL,
    route        text        NOT NULL,           -- direct | vpn
    status       integer     NOT NULL,
    fetched_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (url, sha256)
);
CREATE INDEX document_source ON document (source, fetched_at DESC);
