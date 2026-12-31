-- Range-only pricing (Nash, 2026-11-25). Atlas never publishes one price; a price with no stated area basis (all 1,773 asking-price
-- observations on the preview today) gets its OWN card, basis 'unknown': an indicative range, never pooled with a verified basis.
SET LOCAL lock_timeout = '5s';  -- fail fast instead of queueing behind a long reader and blocking every request
ALTER TABLE locality_card_calc DROP CONSTRAINT IF EXISTS locality_card_calc_area_basis_check;
ALTER TABLE locality_card_calc ADD CONSTRAINT locality_card_calc_area_basis_check
  CHECK (area_basis IN ('carpet', 'built_up', 'super_built_up', 'unknown'));

CREATE OR REPLACE VIEW published.locality_card AS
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
            ELSE coalesce(s.coverage_status, 'not_computed') END AS coverage_status,
       CASE WHEN NOT k.suppressed THEN coalesce(k.insufficient_consensus, false) END
         AS insufficient_consensus
FROM area l
JOIN area c ON c.id = l.parent_id AND c.level = 'city'
LEFT JOIN area st ON st.id = c.parent_id
CROSS JOIN (VALUES ('flat'), ('house'), ('plot')) AS pt(ptype)
CROSS JOIN (VALUES ('carpet'), ('built_up'), ('super_built_up'), ('unknown')) AS ab(area_basis)
LEFT JOIN locality_card_calc k
  ON k.area_id = l.id AND k.ptype = pt.ptype AND k.area_basis = ab.area_basis
LEFT JOIN locality_supply_calc s ON s.area_id = l.id
WHERE l.level = 'locality';
