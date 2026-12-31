-- Codex 2026-11-25 (spec 7.2: one area basis, or keep bases separate; never mix property types).
-- A price card is now per (locality, ptype, area_basis). Supply counts are per locality, so they
-- move to their own table. Stored cards are stale under the new key, so they are cleared and
-- rebuilt by publish() (nothing was ever served from them).
DROP VIEW published.locality_card;
DELETE FROM locality_card_calc;
DELETE FROM page_state;

CREATE TABLE locality_supply_calc (
  area_id bigint PRIMARY KEY REFERENCES area(id),
  projects_total int,
  projects_future_completion int,
  rera_as_of date,
  coverage_status text NOT NULL CHECK (coverage_status IN
    ('matched', 'no_match_in_export', 'no_records_in_export')),
  computed_at timestamptz NOT NULL DEFAULT now(),
  CHECK ((coverage_status = 'matched' AND projects_total > 0
          AND projects_future_completion IS NOT NULL)
      OR (coverage_status <> 'matched'
          AND projects_total IS NULL AND projects_future_completion IS NULL))
);

ALTER TABLE locality_card_calc
  DROP CONSTRAINT locality_card_counts_need_a_match,
  DROP COLUMN projects_total,
  DROP COLUMN projects_future_completion,
  DROP COLUMN rera_as_of,
  DROP COLUMN coverage_status,
  ADD COLUMN ptype text NOT NULL CHECK (ptype IN ('flat', 'house', 'plot')),
  ADD COLUMN area_basis text NOT NULL CHECK (area_basis IN ('carpet', 'built_up', 'super_built_up')),
  DROP CONSTRAINT locality_card_calc_pkey,
  ADD PRIMARY KEY (area_id, ptype, area_basis);

-- One row per (locality, ptype, area_basis); a combination never computed is coming_soon with NULLs.
CREATE VIEW published.locality_card AS
SELECT c.name AS city, st.name AS state, slugify(l.name) AS slug, l.name,
       pt.ptype, ab.area_basis,
       coalesce(k.tier, 'coming_soon') AS tier, k.low, k.high, k.figure,
       coalesce(k.families_used, 0) AS families_used,
       s.projects_total, s.projects_future_completion,
       s.rera_as_of, k.price_as_of, k.date_basis, k.computed_at,
       coalesce(s.coverage_status, 'not_computed') AS coverage_status
FROM area l
JOIN area c ON c.id = l.parent_id AND c.level = 'city'
LEFT JOIN area st ON st.id = c.parent_id
CROSS JOIN (VALUES ('flat'), ('house'), ('plot')) AS pt(ptype)
CROSS JOIN (VALUES ('carpet'), ('built_up'), ('super_built_up')) AS ab(area_basis)
LEFT JOIN locality_card_calc k
  ON k.area_id = l.id AND k.ptype = pt.ptype AND k.area_basis = ab.area_basis
LEFT JOIN locality_supply_calc s ON s.area_id = l.id
WHERE l.level = 'locality';

-- GujRERA search min/max are promoter-declared UNIT price bounds (not total project cost, not asking).
DROP VIEW published.project_public;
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
       CASE WHEN g.fields->>'price_quality' = 'ok' THEN (g.fields->>'min_cost')::numeric END
         AS declared_unit_price_min,
       CASE WHEN g.fields->>'price_quality' = 'ok' THEN (g.fields->>'max_cost')::numeric END
         AS declared_unit_price_max,
       coalesce((g.fields->>'bounds_swapped')::boolean, false) AS bounds_swapped,
       g.fields->>'price_quality' AS price_quality,
       c.name AS city,
       slugify(l.name) AS locality_slug
FROM gujrera_latest g
LEFT JOIN project_locality pl ON pl.entity_id = g.entity_id
LEFT JOIN area l ON l.id = pl.area_id
LEFT JOIN area c ON c.id = l.parent_id;

GRANT SELECT ON ALL TABLES IN SCHEMA published TO atlas_public;
REVOKE ALL ON locality_supply_calc FROM atlas_public;
