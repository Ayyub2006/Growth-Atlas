-- Plan 2 Task 1: the only surface the public API may read (schema `published`).
-- Views run with the owner's rights, so atlas_public needs no access to public.* or pii.*.
-- Nothing here carries a contact field. A figure is never invented: a locality with no stored
-- calculation is `coming_soon` with NULL numbers; a district with no export rows is NULL, not 0.

CREATE FUNCTION slugify(t text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT btrim(regexp_replace(lower(t), '[^a-z0-9]+', '-', 'g'), '-');
$$;

-- End date of a source period: 'Q1.2026-27' (RBI fiscal quarter) or 'Mar-2025' (NHB). NULL if unknown.
CREATE FUNCTION period_end(p text) RETURNS date LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE
    WHEN p ~ '^Q[1-4]\.[0-9]{4}-[0-9]{2}$' THEN
      CASE substr(p, 2, 1)
        WHEN '1' THEN make_date(substr(p, 4, 4)::int, 6, 30)
        WHEN '2' THEN make_date(substr(p, 4, 4)::int, 9, 30)
        WHEN '3' THEN make_date(substr(p, 4, 4)::int, 12, 31)
        ELSE make_date(substr(p, 4, 4)::int + 1, 3, 31) END
    WHEN p ~ '^(Mar|Jun|Sep|Dec)-[0-9]{4}$' THEN
      CASE substr(p, 1, 3)
        WHEN 'Mar' THEN make_date(substr(p, 5, 4)::int, 3, 31)
        WHEN 'Jun' THEN make_date(substr(p, 5, 4)::int, 6, 30)
        WHEN 'Sep' THEN make_date(substr(p, 5, 4)::int, 9, 30)
        ELSE make_date(substr(p, 5, 4)::int, 12, 31) END
  END;
$$;

-- District master spellings and the export-coverage config (seeded from seeds/gazetteer).
CREATE TABLE district_alias (
  norm text PRIMARY KEY,
  area_id bigint NOT NULL REFERENCES area(id)
);
CREATE TABLE export_coverage_cfg (
  source_id text PRIMARY KEY REFERENCES source_registry(id),
  site_reported int NOT NULL CHECK (site_reported > 0)
);

-- Written only by publish(): the stored result of blend_area() and the supply counts per locality.
CREATE TABLE locality_card_calc (
  area_id bigint PRIMARY KEY REFERENCES area(id),
  tier text NOT NULL CHECK (tier IN ('figure','range','coming_soon')),
  low numeric, high numeric, figure numeric,
  families_used int NOT NULL DEFAULT 0,
  projects_total int,
  projects_future_completion int,
  rera_as_of date,
  price_as_of date,
  date_basis text CHECK (date_basis IN ('source_observed','acquired_only')),
  computed_at timestamptz NOT NULL DEFAULT now(),
  CHECK ((tier = 'coming_soon' AND low IS NULL AND high IS NULL AND figure IS NULL)
      OR (tier = 'range' AND low IS NOT NULL AND high IS NOT NULL AND figure IS NULL)
      OR (tier = 'figure' AND figure IS NOT NULL AND low IS NULL AND high IS NULL))
);
CREATE TABLE project_locality (
  entity_id bigint PRIMARY KEY REFERENCES entity(id) ON DELETE CASCADE,
  area_id bigint NOT NULL REFERENCES area(id)
);
CREATE INDEX project_locality_area_idx ON project_locality(area_id);
CREATE TABLE city_gate_calc (
  city_area_id bigint PRIMARY KEY REFERENCES area(id),
  localities_known int NOT NULL,
  localities_range_or_better int NOT NULL,
  share numeric NOT NULL,
  gate_share numeric NOT NULL,
  gate_passed boolean NOT NULL,
  computed_at timestamptz NOT NULL DEFAULT now()
);
-- One row per public page path; changed_at moves only when the page's numbers change.
CREATE TABLE page_state (
  path text PRIMARY KEY,
  content_hash text NOT NULL,
  changed_at timestamptz NOT NULL DEFAULT now(),
  data_updated date
);

-- Latest observation per GujRERA project from an ENABLED source (shared by the views below).
CREATE VIEW gujrera_latest AS
SELECT e.id AS entity_id, o.fields
FROM entity e
JOIN source_registry s ON s.id = e.source_id AND s.enabled AND s.id = 'gujrera'
JOIN LATERAL (SELECT fields FROM observation WHERE entity_id = e.id
              ORDER BY as_of DESC, id DESC LIMIT 1) o ON true;

CREATE VIEW published.city_index AS
SELECT a.name AS city, st.name AS state, a.level::text AS level,
       sp.source_id AS measure, sp.measure_type::text AS measure_type,
       sp.base, sp.period, sp.provisional, sp.value,
       CASE WHEN prev.value > 0 THEN round((sp.value / prev.value - 1) * 100, 2) END AS yoy_pct,
       period_end(sp.period) AS as_of
FROM series_point sp
JOIN source_registry s ON s.id = sp.source_id AND s.enabled
JOIN area a ON a.id = sp.area_id AND a.level IN ('city', 'country')
LEFT JOIN area st ON st.id = a.parent_id AND a.level = 'city'
LEFT JOIN series_point prev
  ON prev.source_id = sp.source_id AND prev.area_id = sp.area_id AND prev.base = sp.base
 AND period_end(prev.period) = (period_end(sp.period) - interval '1 year')::date;

CREATE VIEW published.locality_card AS
SELECT c.name AS city, st.name AS state, slugify(l.name) AS slug, l.name,
       coalesce(k.tier, 'coming_soon') AS tier, k.low, k.high, k.figure,
       coalesce(k.families_used, 0) AS families_used,
       k.projects_total, k.projects_future_completion,
       k.rera_as_of, k.price_as_of, k.date_basis, k.computed_at
FROM area l
JOIN area c ON c.id = l.parent_id AND c.level = 'city'
LEFT JOIN area st ON st.id = c.parent_id
LEFT JOIN locality_card_calc k ON k.area_id = l.id
WHERE l.level = 'locality';

CREATE VIEW published.district_pipeline AS
WITH asof AS (
  SELECT max(as_of)::date AS as_of_date FROM import_ledger
  WHERE source_id = 'gujrera' AND outcome = 'committed' AND date_basis = 'source_observed'),
agg AS (
  SELECT da.area_id, count(*) AS total,
         count(*) FILTER (WHERE (g.fields->>'completion_date')::date > (SELECT as_of_date FROM asof))
           AS future_completion
  FROM gujrera_latest g
  JOIN district_alias da ON da.norm = g.fields->>'district_norm'
  GROUP BY da.area_id)
SELECT st.name AS state, d.name AS district,
       agg.total::int AS projects_total,
       agg.future_completion::int AS future_completion,
       CASE WHEN agg.total IS NULL THEN 'no_records_in_export' ELSE 'ok' END AS status
FROM area d
JOIN area st ON st.id = d.parent_id AND st.level = 'state'
LEFT JOIN agg ON agg.area_id = d.id
WHERE d.level = 'district';

CREATE VIEW published.export_coverage AS
SELECT cfg.source_id AS source,
       (SELECT count(*) FROM gujrera_latest)::int AS rows_in_export,
       cfg.site_reported,
       (SELECT max(as_of) FROM import_ledger WHERE source_id = cfg.source_id
          AND outcome = 'committed' AND date_basis = 'source_observed') AS as_of,
       (SELECT count(*) FROM gujrera_latest g
         WHERE NOT EXISTS (SELECT 1 FROM district_alias da
                           WHERE da.norm = g.fields->>'district_norm'))::int AS unmatched_district_rows
FROM export_coverage_cfg cfg;

CREATE VIEW published.project_public AS
SELECT g.entity_id,
       g.fields->>'title' AS name,
       g.fields->>'reg_no' AS reg_no,
       g.fields->>'ptype' AS ptype,
       g.fields->>'district' AS district,
       g.fields->>'taluka' AS taluka,
       g.fields->>'address' AS address,
       g.fields->>'pin_code' AS pin_code,
       (g.fields->>'start_date')::date AS start_date,
       (g.fields->>'completion_date')::date AS completion_date,
       CASE WHEN g.fields->>'price_quality' = 'ok' THEN (g.fields->>'min_cost')::numeric END AS cost_low,
       CASE WHEN g.fields->>'price_quality' = 'ok' THEN (g.fields->>'max_cost')::numeric END AS cost_high,
       coalesce((g.fields->>'bounds_swapped')::boolean, false) AS bounds_swapped,
       g.fields->>'price_quality' AS price_quality,
       c.name AS city,
       slugify(l.name) AS locality_slug
FROM gujrera_latest g
LEFT JOIN project_locality pl ON pl.entity_id = g.entity_id
LEFT JOIN area l ON l.id = pl.area_id
LEFT JOIN area c ON c.id = l.parent_id;

-- City gate (spec 16b.5), written by publish(); the web decides indexing from it.
CREATE VIEW published.city_gate AS
SELECT c.name AS city, k.localities_known, k.localities_range_or_better, k.share,
       k.gate_share, k.gate_passed, k.computed_at
FROM city_gate_calc k JOIN area c ON c.id = k.city_area_id;

CREATE VIEW published.page_lastmod AS
SELECT path, changed_at AS lastmod, data_updated FROM page_state;

GRANT SELECT ON ALL TABLES IN SCHEMA published TO atlas_public;
REVOKE ALL ON gujrera_latest, district_alias, export_coverage_cfg, locality_card_calc,
  project_locality, city_gate_calc, page_state FROM atlas_public;
