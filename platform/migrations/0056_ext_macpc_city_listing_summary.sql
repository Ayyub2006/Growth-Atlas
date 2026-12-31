-- First merged intake dataset: aggregated asking-price summaries from MacPc city-listing drops.
-- Aggregates only (no listing rows, no contacts). A slice needs n >= 5. Each source platform and each capture date is its own row
-- (sources are never pooled; a 26 Nov capture is never labelled 27 Nov). sub_type = 'all' is an explicitly labelled mix.
CREATE SCHEMA IF NOT EXISTS ext_macpc;
REVOKE ALL ON SCHEMA ext_macpc FROM PUBLIC;

-- a malformed date in a delivered file must exclude that row, never abort the merge
CREATE OR REPLACE FUNCTION ext_macpc.safe_date(t text) RETURNS date LANGUAGE plpgsql IMMUTABLE AS $$
BEGIN
  RETURN t::date;
EXCEPTION WHEN others THEN
  RETURN NULL;
END;
$$;

CREATE TABLE IF NOT EXISTS ext_macpc.city_listing_summary (
    drop_id          text NOT NULL,
    source_platform  text NOT NULL,
    state            text NOT NULL,
    city             text NOT NULL,
    transaction_type text NOT NULL CHECK (transaction_type IN ('Sale', 'Rent')),
    property_type    text NOT NULL,              -- Residential | Commercial | Plot
    sub_type         text NOT NULL,              -- Apartment, Villa, ... | all (a labelled mix of every type)
    bedrooms         text NOT NULL,              -- 1 | 2 | 3 | 4 | 5+ | all
    as_of            date NOT NULL,              -- capture date of the listings in this row
    n                integer NOT NULL CHECK (n >= 5),
    price_p10        numeric NOT NULL,
    price_median     numeric NOT NULL,
    price_p90        numeric NOT NULL,
    loaded_at        timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (drop_id, source_platform, state, city, transaction_type, property_type, sub_type, bedrooms, as_of)
);

-- Exclusion receipt: rows delivered vs rows that could be summarised, so n is never read as full portal coverage.
CREATE TABLE IF NOT EXISTS ext_macpc.city_listing_coverage (
    drop_id          text NOT NULL,
    source_platform  text NOT NULL,
    state            text NOT NULL,
    city             text NOT NULL,
    transaction_type text NOT NULL,              -- Sale | Rent | other
    as_of            date,                       -- NULL = the delivered date was unusable
    rows_total       integer NOT NULL,
    rows_used        integer NOT NULL,           -- passed every check (may still sit in a slice under the n >= 5 floor)
    rows_out_of_bounds integer NOT NULL,         -- a price outside the stated bounds
    rows_invalid     integer NOT NULL            -- unreadable price, date or transaction type
);
-- as_of may be NULL (unusable date), so uniqueness goes through an expression index instead of a PK
CREATE UNIQUE INDEX IF NOT EXISTS city_listing_coverage_uq ON ext_macpc.city_listing_coverage
    (drop_id, source_platform, state, city, transaction_type, COALESCE(as_of, DATE '1900-01-01'));

-- The site reads ONE drop: the one with the newest capture date (deterministic tie-break on the drop id), so replaying an older
-- snapshot never changes what is public.
CREATE OR REPLACE VIEW published.city_listing_summary AS
SELECT source_platform, state, city, transaction_type, property_type, sub_type, bedrooms, as_of, n,
       price_p10, price_median, price_p90, drop_id
FROM ext_macpc.city_listing_summary
WHERE drop_id = (SELECT drop_id FROM ext_macpc.city_listing_summary GROUP BY drop_id ORDER BY max(as_of) DESC, drop_id DESC LIMIT 1);

CREATE OR REPLACE VIEW published.city_listing_coverage AS
SELECT source_platform, state, city, transaction_type, as_of, rows_total, rows_used, rows_out_of_bounds, rows_invalid, drop_id
FROM ext_macpc.city_listing_coverage
WHERE drop_id = (SELECT drop_id FROM ext_macpc.city_listing_summary GROUP BY drop_id ORDER BY max(as_of) DESC, drop_id DESC LIMIT 1);

-- what datasets exist (a view over the catalog only; no staging detail leaks)
CREATE OR REPLACE VIEW published.dataset_catalog AS
SELECT id, title, grain, geo_keys, fields, view_name, source, as_of, caveats, published_at FROM intake.dataset_catalog;

GRANT SELECT ON published.city_listing_summary, published.city_listing_coverage, published.dataset_catalog TO atlas_public;
