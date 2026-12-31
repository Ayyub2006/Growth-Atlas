-- What has been handed to the Atlas platform: one row per delivered file, with a per-dataset watermark so the next drop contains only newer rows.
CREATE TABLE delivery (
    id           bigserial PRIMARY KEY,
    drop_name    text        NOT NULL,
    dataset      text        NOT NULL,
    watermark    text        NOT NULL,
    rows         integer     NOT NULL,
    sha256       text        NOT NULL,
    file_name    text        NOT NULL,
    delivered_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (drop_name, dataset, file_name)
);
CREATE INDEX delivery_dataset ON delivery (dataset, delivered_at DESC);
