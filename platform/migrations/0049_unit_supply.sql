-- Unit supply from GujRERA filings (units declared per project), read from the NEWEST raw units/projects batches.
-- Nothing is re-imported: raw.row keeps every source row (provenance); these views only model it.
-- Rules (2026-11-26 data review):
--  * an exact duplicate source line (every column equal) counts once: v3 has 2 (prj 11375, 191 units);
--    other repeats are real separate lines (blocks, floors, carpet sizes) and all count;
--  * units_completed is never modelled (every v3 value is 0, meaning unverified);
--  * a project's booked figure: the value once when every line carries the same value (a project-level figure
--    repeated per line), else the sum of the lines; booked > units declared is excluded and counted;
--  * a locality only ever sees projects with a reviewed project_locality match; unplaced projects stay district-only;
--  * small groups are published with low_coverage = true (public filings; the UI labels them, never hides them).
CREATE SCHEMA IF NOT EXISTS model;

-- Materialized: the gujrera_latest join costs ~2 s and inputs only change on ingest or publish, which both call
-- atlas_platform.unit_supply.refresh().
CREATE MATERIALIZED VIEW model.unit_line AS
WITH ub AS (
  SELECT id, loaded_at, nullif(collection_finished, '')::timestamptz AS collected_through FROM raw.file_batch WHERE file_name LIKE 'gujrera\_units\_%' ORDER BY id DESC LIMIT 1
), pb AS (
  SELECT id FROM raw.file_batch WHERE file_name LIKE 'gujrera\_projects\_%' ORDER BY id DESC LIMIT 1
), lines AS (
  SELECT DISTINCT r.data AS d FROM ub JOIN raw.row r ON r.batch_id = ub.id
), proj AS (
  SELECT DISTINCT ON (r.data->>'prj_reg_id') r.data->>'prj_reg_id' AS prj, r.data->>'rera_no' AS rera_no
  FROM pb JOIN raw.row r ON r.batch_id = pb.id ORDER BY r.data->>'prj_reg_id', r.row_number
)
SELECT l.d->>'prj_reg_id' AS prj,
       g.entity_id,
       initcap(lower(g.fields->>'district')) AS district,  -- the registry spells 'AHmedabad' once
       CASE WHEN g.fields->>'completion_date' ~ '^\d{4}-\d{2}-\d{2}'
            THEN extract(year FROM (g.fields->>'completion_date')::date)::int END AS due_year,
       pl.area_id,
       l.d->>'unit_class' AS unit_class,
       nullif(l.d->>'units_total', '')::numeric::int AS units_total,
       nullif(l.d->>'units_booked', '')::numeric::int AS units_booked,
       (SELECT collected_through FROM ub) AS collected_through,  -- source collection finished: shown to visitors
       (SELECT loaded_at FROM ub) AS loaded_at                  -- our ingestion time: operations only
FROM lines l
JOIN proj p ON p.prj = l.d->>'prj_reg_id'
JOIN gujrera_latest g ON g.fields->>'reg_no' = p.rera_no
LEFT JOIN project_locality pl ON pl.entity_id = g.entity_id;
CREATE INDEX unit_line_district_idx ON model.unit_line(district);
CREATE INDEX unit_line_area_idx ON model.unit_line(area_id);

-- One row per (scope, line): the district every project has, and the locality only placed projects have.
CREATE VIEW model.unit_scope_line AS
-- scope_id is a URL slug: 'ahmedabad' for a district, 'ahmedabad/bopal' (city/locality) for a reviewed locality.
SELECT 'district'::text AS scope_level,
       trim(both '-' from regexp_replace(lower(district), '[^a-z0-9]+', '-', 'g')) AS scope_id, u.*
FROM model.unit_line u WHERE district IS NOT NULL
UNION ALL
SELECT 'locality',
       trim(both '-' from regexp_replace(lower(c.name), '[^a-z0-9]+', '-', 'g')) || '/' ||
       trim(both '-' from regexp_replace(lower(a.name), '[^a-z0-9]+', '-', 'g')), u.*
FROM model.unit_line u JOIN area a ON a.id = u.area_id JOIN area c ON c.id = a.parent_id;

CREATE VIEW published.unit_mix AS
WITH scope AS (
  SELECT scope_level, scope_id, count(DISTINCT prj)::int AS scope_projects FROM model.unit_scope_line GROUP BY 1, 2
)
SELECT s.scope_level, s.scope_id, s.unit_class,
       count(DISTINCT s.prj)::int AS projects,
       coalesce(sum(s.units_total), 0)::int AS units,
       sc.scope_projects,
       sc.scope_projects < 5 AS low_coverage,
       max(s.collected_through) AS collected_through
FROM model.unit_scope_line s JOIN scope sc USING (scope_level, scope_id)
GROUP BY s.scope_level, s.scope_id, s.unit_class, sc.scope_projects;

-- Declared completion year as filed with GujRERA: a plan, not units delivered.
CREATE VIEW published.unit_due_year AS
SELECT scope_level, scope_id, due_year AS year, max(collected_through) AS collected_through,
       coalesce(sum(units_total), 0)::int AS units, count(DISTINCT prj)::int AS projects
FROM model.unit_scope_line WHERE due_year IS NOT NULL
GROUP BY 1, 2, 3;

CREATE VIEW published.unit_booking AS
WITH p AS (
  SELECT scope_level, scope_id, prj,
         coalesce(sum(units_total), 0) AS total,
         count(*) AS nl, count(units_booked) AS nb,
         CASE WHEN count(*) > 1 AND count(DISTINCT units_booked) = 1 THEN max(units_booked)
              ELSE sum(units_booked) END AS booked,
         max(collected_through) AS collected_through
  FROM model.unit_scope_line GROUP BY 1, 2, 3
), c AS (
  SELECT *, CASE WHEN nb = 0 OR nb < nl THEN 'none' WHEN booked > total THEN 'over' ELSE 'valid' END AS status FROM p
)
SELECT scope_level, scope_id,
       count(*) FILTER (WHERE status = 'valid')::int AS projects_valid,
       count(*) FILTER (WHERE status = 'valid' AND booked = 0)::int AS projects_zero,
       count(*) FILTER (WHERE status = 'over')::int AS projects_over,
       count(*) FILTER (WHERE status = 'none')::int AS projects_none,
       coalesce(sum(booked) FILTER (WHERE status = 'valid'), 0)::int AS booked,
       coalesce(sum(total) FILTER (WHERE status = 'valid'), 0)::int AS total,
       max(collected_through) AS collected_through
FROM c GROUP BY 1, 2;

-- Two denominators, never mixed: projects whose units file is in the batch, the registry's projects in the
-- district, and how many of the former have a reviewed locality.
CREATE VIEW published.unit_coverage AS
WITH reg AS (
  SELECT initcap(lower(fields->>'district')) AS district, count(*)::int AS n FROM gujrera_latest GROUP BY 1
)
SELECT u.district,
       count(DISTINCT u.prj)::int AS projects_with_units,
       r.n AS registry_projects,
       count(DISTINCT u.prj) FILTER (WHERE u.area_id IS NOT NULL)::int AS placed_projects,
       max(u.collected_through) AS collected_through
FROM model.unit_line u JOIN reg r ON r.district = u.district
GROUP BY u.district, r.n;

-- AUDA documents as a dated link list only: no excerpt (the PDF text extraction is garbled), no area claims.
CREATE VIEW published.planning_notice AS
WITH b AS (
  SELECT id FROM raw.file_batch WHERE file_name LIKE 'context\_auda\_%' ORDER BY id DESC LIMIT 1
)
SELECT DISTINCT ON (r.data->>'page_url')
       'AUDA'::text AS source,
       r.data->>'page_url' AS url,
       r.data->>'file_name' AS file_name,
       CASE WHEN r.data->>'scheme_numbers' ~ '^\[' THEN (r.data->>'scheme_numbers')::jsonb->>0 END AS scheme,
       (r.data->>'observed_at')::timestamptz AS observed_at
FROM b JOIN raw.row r ON r.batch_id = b.id
WHERE r.data->>'page_url' ~ '^https://(www\.)?auda\.org\.in/'
ORDER BY r.data->>'page_url', r.data->>'observed_at';

GRANT SELECT ON published.unit_mix, published.unit_due_year, published.unit_booking, published.unit_coverage,
  published.planning_notice TO atlas_public;
