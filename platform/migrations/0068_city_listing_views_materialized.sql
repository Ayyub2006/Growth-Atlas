-- City listing views: compute the newest-delivery owner list ONCE per query. As an ordinary CTE, PostgreSQL inlined it and, for a request filtered by
-- state AND city (the city page), chose a nested loop that re-ran the sort-and-dedupe for every candidate row: 6 s for Lucknow and Jaipur, over the
-- API's 5 s statement timeout, so those city pages lost their asking-price blocks after the sixth batch. MATERIALIZED forces one evaluation (about 40 ms).
-- Same columns and meaning as migration 0060; CREATE OR REPLACE keeps the grants.

CREATE OR REPLACE VIEW published.city_listing_coverage AS
WITH own AS MATERIALIZED (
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
WITH own AS MATERIALIZED (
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

