-- Codex 2026-11-25: the public numbers must fail CLOSED. When an admin action (source switch,
-- import commit or rollback, alias assignment) can make a stored card stale, the same transaction
-- marks the affected cards suppressed; the views then show tier 'updating' with no numbers until a
-- successful publish() recomputes them (which clears the flag).
ALTER TABLE locality_card_calc ADD COLUMN suppressed boolean NOT NULL DEFAULT false;
ALTER TABLE locality_supply_calc ADD COLUMN suppressed boolean NOT NULL DEFAULT false;
ALTER TABLE city_gate_calc ADD COLUMN suppressed boolean NOT NULL DEFAULT false;
ALTER TABLE publish_run DROP CONSTRAINT publish_run_status_check;
ALTER TABLE publish_run ADD CONSTRAINT publish_run_status_check
  CHECK (status IN ('pending', 'done', 'failed'));

DROP VIEW published.locality_card;
CREATE VIEW published.locality_card AS
SELECT c.name AS city, st.name AS state, slugify(l.name) AS slug, l.name,
       pt.ptype, ab.area_basis,
       CASE WHEN k.suppressed THEN 'updating' ELSE coalesce(k.tier, 'coming_soon') END AS tier,
       CASE WHEN NOT k.suppressed THEN k.low END AS low,
       CASE WHEN NOT k.suppressed THEN k.high END AS high,
       CASE WHEN NOT k.suppressed THEN k.figure END AS figure,
       CASE WHEN k.suppressed THEN 0 ELSE coalesce(k.families_used, 0) END AS families_used,
       CASE WHEN NOT s.suppressed THEN s.projects_total END AS projects_total,
       CASE WHEN NOT s.suppressed THEN s.projects_future_completion END
         AS projects_future_completion,
       CASE WHEN NOT s.suppressed THEN s.rera_as_of END AS rera_as_of,
       CASE WHEN NOT k.suppressed THEN k.price_as_of END AS price_as_of,
       CASE WHEN NOT k.suppressed THEN k.date_basis END AS date_basis,
       k.computed_at,
       CASE WHEN s.suppressed THEN 'updating'
            ELSE coalesce(s.coverage_status, 'not_computed') END AS coverage_status
FROM area l
JOIN area c ON c.id = l.parent_id AND c.level = 'city'
LEFT JOIN area st ON st.id = c.parent_id
CROSS JOIN (VALUES ('flat'), ('house'), ('plot')) AS pt(ptype)
CROSS JOIN (VALUES ('carpet'), ('built_up'), ('super_built_up')) AS ab(area_basis)
LEFT JOIN locality_card_calc k
  ON k.area_id = l.id AND k.ptype = pt.ptype AND k.area_basis = ab.area_basis
LEFT JOIN locality_supply_calc s ON s.area_id = l.id
WHERE l.level = 'locality';

DROP VIEW published.city_gate;
CREATE VIEW published.city_gate AS
SELECT c.name AS city, k.localities_known, k.localities_range_or_better, k.share,
       k.gate_share, (k.gate_passed AND NOT k.suppressed) AS gate_passed,
       k.suppressed AS updating, k.computed_at
FROM city_gate_calc k JOIN area c ON c.id = k.city_area_id;

GRANT SELECT ON ALL TABLES IN SCHEMA published TO atlas_public;
