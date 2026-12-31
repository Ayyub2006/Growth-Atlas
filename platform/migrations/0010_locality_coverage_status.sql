-- Codex 2026-11-25: a locality with no matched project is UNKNOWN, not zero (663 projects have no
-- address and many addresses are ambiguous). Counts are published only when projects matched.
ALTER TABLE locality_card_calc
  ADD COLUMN coverage_status text CHECK (coverage_status IN
    ('matched', 'no_match_in_export', 'no_records_in_export')),
  ADD CONSTRAINT locality_card_counts_need_a_match CHECK (
    (coverage_status = 'matched' AND projects_total > 0 AND projects_future_completion IS NOT NULL)
    OR (coverage_status IS DISTINCT FROM 'matched'
        AND projects_total IS NULL AND projects_future_completion IS NULL));

CREATE OR REPLACE VIEW published.locality_card AS
SELECT c.name AS city, st.name AS state, slugify(l.name) AS slug, l.name,
       coalesce(k.tier, 'coming_soon') AS tier, k.low, k.high, k.figure,
       coalesce(k.families_used, 0) AS families_used,
       k.projects_total, k.projects_future_completion,
       k.rera_as_of, k.price_as_of, k.date_basis, k.computed_at,
       coalesce(k.coverage_status, 'not_computed') AS coverage_status
FROM area l
JOIN area c ON c.id = l.parent_id AND c.level = 'city'
LEFT JOIN area st ON st.id = c.parent_id
LEFT JOIN locality_card_calc k ON k.area_id = l.id
WHERE l.level = 'locality';

-- Admin QA: how each city's in-district projects fared in address matching (written by publish()).
CREATE TABLE city_address_qa (
  city_area_id bigint PRIMARY KEY REFERENCES area(id),
  projects_in_district int NOT NULL,
  matched int NOT NULL,
  unmatched_address int NOT NULL,
  ambiguous_address int NOT NULL,
  no_address int NOT NULL,
  computed_at timestamptz NOT NULL DEFAULT now()
);
GRANT SELECT ON city_address_qa TO atlas_admin;
REVOKE ALL ON city_address_qa FROM atlas_public;
