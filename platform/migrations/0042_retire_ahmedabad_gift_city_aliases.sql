-- GIFT City is now its own city (0041 + gift_city.yaml). The old Ahmedabad locality named GIFT City held 2 project assignments, both
-- false ("Shree Hari Gift City" near Hanspura, an unrelated development; entities 21887, 32276, district Ahmedabad) and 4 commercial
-- listing entities that belong to the official GIFT City. This reconciliation is REVERSIBLE: every row it changes is first copied to
-- retired_gift_city_backup. Aliases are removed so no Ahmedabad address matches the old locality again; its entities are unplaced so
-- the next import/rematch places them in the new city. The area row and its cards stay (FK targets); its project count is 0 after the
-- next publish. To undo: re-insert from the backup tables.
CREATE TABLE IF NOT EXISTS retired_gift_city_backup (
  kind text NOT NULL,            -- 'alias' or 'entity'
  area_id bigint NOT NULL,
  entity_id bigint,
  alias_spaced text,
  alias_norm text,
  city_area_id bigint,
  retired_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO retired_gift_city_backup(kind, area_id, alias_spaced, alias_norm, city_area_id)
SELECT 'alias', la.area_id, la.alias_spaced, la.alias_norm, la.city_area_id
  FROM locality_alias la JOIN area l ON l.id = la.area_id JOIN area c ON c.id = l.parent_id
 WHERE l.level = 'locality' AND l.name = 'GIFT City' AND c.level = 'city' AND c.name = 'Ahmedabad';
INSERT INTO retired_gift_city_backup(kind, area_id, entity_id)
SELECT 'entity', e.area_id, e.id
  FROM entity e JOIN area l ON l.id = e.area_id JOIN area c ON c.id = l.parent_id
 WHERE l.level = 'locality' AND l.name = 'GIFT City' AND c.level = 'city' AND c.name = 'Ahmedabad';
UPDATE entity e SET area_id = NULL
  FROM area l JOIN area c ON c.id = l.parent_id
 WHERE e.area_id = l.id AND l.level = 'locality' AND l.name = 'GIFT City' AND c.level = 'city' AND c.name = 'Ahmedabad';
DELETE FROM locality_alias la USING area l, area c
 WHERE la.area_id = l.id AND c.id = l.parent_id AND l.level = 'locality' AND l.name = 'GIFT City'
   AND c.level = 'city' AND c.name = 'Ahmedabad';

-- The old locality is hidden, not deleted: publish skips it and removes its cards and supply, so Ahmedabad's list, search, gate
-- and sitemap no longer carry it. moved_to_path is where its page now lives (the web 301 mirrors it).
CREATE TABLE IF NOT EXISTS retired_locality (
  area_id bigint PRIMARY KEY REFERENCES area(id),
  moved_to_path text NOT NULL,
  retired_at timestamptz NOT NULL DEFAULT now()
);
GRANT SELECT ON retired_locality TO atlas_admin;
INSERT INTO retired_locality(area_id, moved_to_path)
SELECT l.id, '/gujarat/gift-city'
  FROM area l JOIN area c ON c.id = l.parent_id
 WHERE l.level = 'locality' AND l.name = 'GIFT City' AND c.level = 'city' AND c.name = 'Ahmedabad'
ON CONFLICT (area_id) DO NOTHING;

-- publish runs as atlas_admin too (the admin "refresh public pages" button); it clears the retired locality's derived rows. These two tables are recomputed by every publish.
GRANT DELETE ON locality_card_calc, locality_supply_calc TO atlas_admin;

-- The card view lists EVERY locality area with default (coming_soon) cards, so deleting calc rows is not enough: the retired locality must
-- also leave the view, or it stays in Ahmedabad's list, search and sitemap as an empty card. Same columns as 0040, one added condition.
SET LOCAL lock_timeout = '5s';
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
WHERE l.level = 'locality'
  AND l.id NOT IN (SELECT area_id FROM retired_locality);
