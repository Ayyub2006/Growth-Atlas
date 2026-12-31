-- Second merged intake dataset: Gujarat portal listings (v6 `listings_*_latest`), deduplicated by source-native listing id.
-- Aggregates only. One row per source x city x transaction x property type x capture date (n >= 5); the coverage receipt is a PARTITION:
-- rows_total = duplicates_removed + listings; listings = used + out_of_bounds + invalid.
CREATE TABLE IF NOT EXISTS ext_macpc.gujarat_listing_summary (
    drop_id          text NOT NULL,
    source_platform  text NOT NULL,
    state            text NOT NULL,
    city             text NOT NULL,
    transaction_type text NOT NULL CHECK (transaction_type IN ('Sale', 'Rent')),
    segment          text NOT NULL,              -- residential | commercial (as the portal files the listing)
    property_type    text NOT NULL,              -- flat | house | plot | office | shop ... as the portal labels it; 'all' = a labelled mix
    as_of            date NOT NULL,              -- the capture date of each listing's newest observation
    n                integer NOT NULL CHECK (n >= 5),
    price_p10        numeric NOT NULL,
    price_median     numeric NOT NULL,
    price_p90        numeric NOT NULL,
    loaded_at        timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (drop_id, source_platform, state, city, transaction_type, segment, property_type, as_of)
);

CREATE TABLE IF NOT EXISTS ext_macpc.gujarat_listing_coverage (
    drop_id             text NOT NULL,
    source_platform     text NOT NULL,
    state               text NOT NULL,
    city                text NOT NULL,
    transaction_type    text NOT NULL,
    segment             text NOT NULL,           -- the SAME grain as the summary cards: a residential card never uses a commercial denominator
    rows_total          integer NOT NULL,        -- rows delivered (a listing can repeat across search pages and capture days)
    duplicates_removed  integer NOT NULL,        -- repeats of a listing id (the newest observation is kept)
    listings            integer NOT NULL,        -- distinct listings
    rows_used           integer NOT NULL,        -- listings that passed every check
    rows_out_of_bounds  integer NOT NULL,        -- a price outside the stated bounds
    rows_invalid        integer NOT NULL         -- unreadable price, date or transaction type
);
CREATE UNIQUE INDEX IF NOT EXISTS gujarat_listing_coverage_uq ON ext_macpc.gujarat_listing_coverage
    (drop_id, source_platform, state, city, transaction_type, segment);

CREATE OR REPLACE VIEW published.gujarat_listing_summary AS
SELECT source_platform, state, city, transaction_type, segment, property_type, as_of, n, price_p10, price_median, price_p90, drop_id
FROM ext_macpc.gujarat_listing_summary
WHERE drop_id = (SELECT drop_id FROM ext_macpc.gujarat_listing_summary GROUP BY drop_id ORDER BY max(as_of) DESC, drop_id DESC LIMIT 1);

CREATE OR REPLACE VIEW published.gujarat_listing_coverage AS
SELECT source_platform, state, city, transaction_type, segment, rows_total, duplicates_removed, listings, rows_used, rows_out_of_bounds, rows_invalid, drop_id
FROM ext_macpc.gujarat_listing_coverage
WHERE drop_id = (SELECT drop_id FROM ext_macpc.gujarat_listing_summary GROUP BY drop_id ORDER BY max(as_of) DESC, drop_id DESC LIMIT 1);

GRANT SELECT ON published.gujarat_listing_summary, published.gujarat_listing_coverage TO atlas_public;
