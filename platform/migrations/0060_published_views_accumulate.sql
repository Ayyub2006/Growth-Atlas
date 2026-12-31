-- Published views ACCUMULATE: every import adds to what visitors see, nothing earlier is hidden because a newer drop exists.
-- (Nash, 2026-11-30: "we are adding data everyday so it should append ... every import makes our data denser".)
-- Before: each view read ONE drop (the newest capture date), so batch 2 (new cities) would have hidden batch 1, and a delta drop
-- (Jantri +427 rows) would have hidden every village it did not carry. Now each view reads, PER GRAIN KEY, the newest delivery of that key;
-- drops are ordered by when they were received (intake.drop.received_at, then drop id). A re-delivery of the same key replaces only that key;
-- a new capture date, a new city or a new village is simply added. Same columns as before, so CREATE OR REPLACE is enough.

-- ── city listings: key = source x state x city x transaction x capture date. The OWNER of a key is the newest drop that delivered it (a summary slice or a
--    coverage row); the summary slices and the coverage row shown for the key both come from that one drop, so they always agree.
CREATE OR REPLACE VIEW published.city_listing_coverage AS
WITH own AS (
  SELECT DISTINCT ON (k.source_platform, k.state, k.city, k.transaction_type, k.as_of) k.source_platform, k.state, k.city, k.transaction_type, k.as_of, k.drop_id
  FROM (SELECT source_platform, state, city, transaction_type, COALESCE(as_of, DATE '1900-01-01') AS as_of, drop_id FROM ext_macpc.city_listing_coverage
        UNION ALL SELECT source_platform, state, city, transaction_type, as_of, drop_id FROM ext_macpc.city_listing_summary) k
  LEFT JOIN intake.drop d ON d.id = k.drop_id
  ORDER BY k.source_platform, k.state, k.city, k.transaction_type, k.as_of, COALESCE(d.received_at, 'epoch'::timestamptz) DESC, k.drop_id DESC)
SELECT c.source_platform, c.state, c.city, c.transaction_type, c.as_of, c.rows_total, c.rows_used, c.rows_out_of_bounds, c.rows_invalid, c.drop_id
FROM ext_macpc.city_listing_coverage c
JOIN own o ON o.drop_id = c.drop_id AND o.source_platform = c.source_platform AND o.state = c.state AND o.city = c.city
          AND o.transaction_type = c.transaction_type AND o.as_of = COALESCE(c.as_of, DATE '1900-01-01');

CREATE OR REPLACE VIEW published.city_listing_summary AS
WITH own AS (
  SELECT DISTINCT ON (k.source_platform, k.state, k.city, k.transaction_type, k.as_of) k.source_platform, k.state, k.city, k.transaction_type, k.as_of, k.drop_id
  FROM (SELECT source_platform, state, city, transaction_type, COALESCE(as_of, DATE '1900-01-01') AS as_of, drop_id FROM ext_macpc.city_listing_coverage
        UNION ALL SELECT source_platform, state, city, transaction_type, as_of, drop_id FROM ext_macpc.city_listing_summary) k
  LEFT JOIN intake.drop d ON d.id = k.drop_id
  ORDER BY k.source_platform, k.state, k.city, k.transaction_type, k.as_of, COALESCE(d.received_at, 'epoch'::timestamptz) DESC, k.drop_id DESC)
SELECT s.source_platform, s.state, s.city, s.transaction_type, s.property_type, s.sub_type, s.bedrooms, s.as_of, s.n,
       s.price_p10, s.price_median, s.price_p90, s.drop_id
FROM ext_macpc.city_listing_summary s
JOIN own o ON o.drop_id = s.drop_id AND o.source_platform = s.source_platform AND o.state = s.state AND o.city = s.city
          AND o.transaction_type = s.transaction_type AND o.as_of = s.as_of;

-- ── Gujarat listings: summary key = source x city x transaction x segment x type x capture date; coverage key = source x city x transaction x segment
CREATE OR REPLACE VIEW published.gujarat_listing_summary AS
SELECT DISTINCT ON (s.source_platform, s.state, s.city, s.transaction_type, s.segment, s.property_type, s.as_of)
       s.source_platform, s.state, s.city, s.transaction_type, s.segment, s.property_type, s.as_of, s.n, s.price_p10, s.price_median, s.price_p90, s.drop_id
FROM ext_macpc.gujarat_listing_summary s
LEFT JOIN intake.drop d ON d.id = s.drop_id
ORDER BY s.source_platform, s.state, s.city, s.transaction_type, s.segment, s.property_type, s.as_of, COALESCE(d.received_at, 'epoch'::timestamptz) DESC, s.drop_id DESC;

CREATE OR REPLACE VIEW published.gujarat_listing_coverage AS
SELECT DISTINCT ON (c.source_platform, c.state, c.city, c.transaction_type, c.segment)
       c.source_platform, c.state, c.city, c.transaction_type, c.segment, c.rows_total, c.duplicates_removed, c.listings, c.rows_used,
       c.rows_out_of_bounds, c.rows_invalid, c.drop_id
FROM ext_macpc.gujarat_listing_coverage c
LEFT JOIN intake.drop d ON d.id = c.drop_id
ORDER BY c.source_platform, c.state, c.city, c.transaction_type, c.segment, COALESCE(d.received_at, 'epoch'::timestamptz) DESC, c.drop_id DESC;

-- ── Jantri: key = village x land type (a delta drop adds or updates only the villages it carries); coverage counts follow the published rows
CREATE OR REPLACE VIEW published.jantri_village_rate AS
SELECT DISTINCT ON (s.state, s.district, s.taluka, s.village, s.land_type)
       s.state, s.district, s.taluka, s.village, s.land_type, s.survey_rows, s.j1_min, s.j1_median, s.j1_max, s.j2_median, s.as_of_min, s.as_of, s.drop_id
FROM ext_macpc.jantri_village_rate s
LEFT JOIN intake.drop d ON d.id = s.drop_id
ORDER BY s.state, s.district, s.taluka, s.village, s.land_type, COALESCE(d.received_at, 'epoch'::timestamptz) DESC, s.drop_id DESC;

CREATE OR REPLACE VIEW published.jantri_village_coverage AS
SELECT p.state, p.district,
       GREATEST(COALESCE(l.rows_total, 0), p.rows_with_rate)::integer AS rows_total,
       p.rows_with_rate::integer AS rows_with_rate,
       GREATEST(COALESCE(l.villages_total, 0), p.villages_with_rate)::integer AS villages_total,
       p.villages_with_rate::integer AS villages_with_rate,
       l.drop_id
FROM (SELECT state, district, sum(survey_rows) AS rows_with_rate, count(DISTINCT village) AS villages_with_rate
      FROM published.jantri_village_rate GROUP BY state, district) p
LEFT JOIN LATERAL (SELECT c.rows_total, c.villages_total, c.drop_id FROM ext_macpc.jantri_coverage_district c LEFT JOIN intake.drop d ON d.id = c.drop_id
                   WHERE c.state = p.state AND c.district = p.district ORDER BY COALESCE(d.received_at, 'epoch'::timestamptz) DESC, c.drop_id DESC LIMIT 1) l ON true;

-- GujRERA pipeline is deliberately NOT changed: its rows are COUNTS of projects per district and status, so a newer full recount of a district
-- supersedes the older recount (adding the two would double-count the same projects); a partial later drop already leaves other districts alone (0058).

GRANT SELECT ON published.city_listing_summary, published.city_listing_coverage, published.gujarat_listing_summary, published.gujarat_listing_coverage,
      published.jantri_village_rate, published.jantri_village_coverage TO atlas_public;
