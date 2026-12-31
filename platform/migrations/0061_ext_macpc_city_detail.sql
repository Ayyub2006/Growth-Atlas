-- City listing DETAIL (2026-12-01): the listing-level fields MacPc delivered (area, locality, coordinates, seller type, resale or new, possession,
-- furnishing) summarised into three aggregate-only datasets. No listing id, seller name, contact, URL, title, address or description is stored.
-- Same rules as city_listing_summary: a slice needs n >= 5, every portal and every capture date is its own row, nothing is blended, and the
-- published views accumulate per key (migration 0060): a re-delivery of the same source x city x transaction x day replaces that slice only.

CREATE TABLE IF NOT EXISTS ext_macpc.city_size_summary (
    drop_id text NOT NULL, source_platform text NOT NULL, state text NOT NULL, city text NOT NULL,
    transaction_type text NOT NULL CHECK (transaction_type IN ('Sale', 'Rent')),
    property_type text NOT NULL, sub_type text NOT NULL, bedrooms text NOT NULL, as_of date NOT NULL,
    n integer NOT NULL CHECK (n >= 5),                 -- listings with a usable price AND a plausible area
    area_p10 numeric NOT NULL, area_median numeric NOT NULL, area_p90 numeric NOT NULL,          -- sq ft
    psf_p10 numeric NOT NULL, psf_median numeric NOT NULL, psf_p90 numeric NOT NULL,             -- rupees per sq ft (rent: per month)
    loaded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (drop_id, source_platform, state, city, transaction_type, property_type, sub_type, bedrooms, as_of)
);

CREATE TABLE IF NOT EXISTS ext_macpc.city_locality_summary (
    drop_id text NOT NULL, source_platform text NOT NULL, state text NOT NULL, city text NOT NULL,
    transaction_type text NOT NULL CHECK (transaction_type IN ('Sale', 'Rent')),
    locality_key text NOT NULL,                        -- folded name: lower case, no punctuation, trailing I/II/III as 1/2/3, trailing " New" removed
    locality text NOT NULL,                            -- the most common spelling of the key
    as_of date NOT NULL,
    n integer NOT NULL CHECK (n >= 5),                 -- residential listings with a usable price and a plausible area
    psf_p10 numeric NOT NULL, psf_median numeric NOT NULL, psf_p90 numeric NOT NULL,
    price_median numeric NOT NULL, area_median numeric NOT NULL,
    lat numeric, lon numeric, geo_n integer NOT NULL DEFAULT 0,   -- median point of listings that carry coordinates; set only when geo_n >= 5
    loaded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (drop_id, source_platform, state, city, transaction_type, locality_key, as_of)
);

CREATE TABLE IF NOT EXISTS ext_macpc.city_facet (
    drop_id text NOT NULL, source_platform text NOT NULL, state text NOT NULL, city text NOT NULL,
    transaction_type text NOT NULL CHECK (transaction_type IN ('Sale', 'Rent')),
    scope text NOT NULL,                               -- all (residential) | 2bhk_apartment
    facet text NOT NULL CHECK (facet IN ('seller', 'nature', 'possession', 'furnishing')),
    value text NOT NULL, as_of date NOT NULL,
    n integer NOT NULL CHECK (n >= 5),
    price_median numeric NOT NULL, psf_median numeric,
    loaded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (drop_id, source_platform, state, city, transaction_type, scope, facet, value, as_of)
);

-- Ownership of a key = the newest drop that delivered ANY detail row for source x state x city x transaction x capture date.
CREATE OR REPLACE VIEW published.city_detail_owner AS
SELECT DISTINCT ON (k.source_platform, k.state, k.city, k.transaction_type, k.as_of) k.source_platform, k.state, k.city, k.transaction_type, k.as_of, k.drop_id
FROM (SELECT source_platform, state, city, transaction_type, as_of, drop_id FROM ext_macpc.city_size_summary
      UNION ALL SELECT source_platform, state, city, transaction_type, as_of, drop_id FROM ext_macpc.city_locality_summary
      UNION ALL SELECT source_platform, state, city, transaction_type, as_of, drop_id FROM ext_macpc.city_facet) k
LEFT JOIN intake.drop d ON d.id = k.drop_id
ORDER BY k.source_platform, k.state, k.city, k.transaction_type, k.as_of, COALESCE(d.received_at, 'epoch'::timestamptz) DESC, k.drop_id DESC;

CREATE OR REPLACE VIEW published.city_size_summary AS
SELECT s.source_platform, s.state, s.city, s.transaction_type, s.property_type, s.sub_type, s.bedrooms, s.as_of, s.n,
       s.area_p10, s.area_median, s.area_p90, s.psf_p10, s.psf_median, s.psf_p90, s.drop_id
FROM ext_macpc.city_size_summary s
JOIN published.city_detail_owner o ON o.drop_id = s.drop_id AND o.source_platform = s.source_platform AND o.state = s.state AND o.city = s.city
 AND o.transaction_type = s.transaction_type AND o.as_of = s.as_of;

CREATE OR REPLACE VIEW published.city_locality_summary AS
SELECT s.source_platform, s.state, s.city, s.transaction_type, s.locality_key, s.locality, s.as_of, s.n, s.psf_p10, s.psf_median, s.psf_p90,
       s.price_median, s.area_median, s.lat, s.lon, s.geo_n, s.drop_id
FROM ext_macpc.city_locality_summary s
JOIN published.city_detail_owner o ON o.drop_id = s.drop_id AND o.source_platform = s.source_platform AND o.state = s.state AND o.city = s.city
 AND o.transaction_type = s.transaction_type AND o.as_of = s.as_of;

CREATE OR REPLACE VIEW published.city_facet AS
SELECT s.source_platform, s.state, s.city, s.transaction_type, s.scope, s.facet, s.value, s.as_of, s.n, s.price_median, s.psf_median, s.drop_id
FROM ext_macpc.city_facet s
JOIN published.city_detail_owner o ON o.drop_id = s.drop_id AND o.source_platform = s.source_platform AND o.state = s.state AND o.city = s.city
 AND o.transaction_type = s.transaction_type AND o.as_of = s.as_of;

GRANT SELECT ON published.city_size_summary, published.city_locality_summary, published.city_facet TO atlas_public;
