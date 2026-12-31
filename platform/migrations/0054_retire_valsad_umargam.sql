-- Umargam (Valsad) is the TEHSIL context, not a distinct area: 28 register addresses name Umbergaon, 1 names Umargam, none name both, and
-- 6 of the Umbergaon addresses sit in the Umargam taluka (valsad.yaml). The locality is retired, not merged: its single project is
-- unplaced (it stays in the district total), the Umbergaon area is untouched, and the old URL redirects to the Valsad parent route
-- (web/next.config.mjs), because the evidence does not prove Umargam and Umbergaon are the same place. REVERSIBLE: every changed row
-- is first copied to retired_locality_backup; to undo, re-insert from it and delete the retired_locality row.
CREATE TABLE IF NOT EXISTS retired_locality_backup (
  kind text NOT NULL,            -- 'alias' or 'entity'
  area_id bigint NOT NULL,
  entity_id bigint,
  alias_spaced text,
  alias_norm text,
  city_area_id bigint,
  note text,
  retired_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO retired_locality_backup(kind, area_id, alias_spaced, alias_norm, city_area_id, note)
SELECT 'alias', la.area_id, la.alias_spaced, la.alias_norm, la.city_area_id, 'valsad/umargam'
  FROM locality_alias la JOIN area l ON l.id = la.area_id JOIN area c ON c.id = l.parent_id
 WHERE l.level = 'locality' AND l.name = 'Umargam' AND c.level = 'city' AND c.name = 'Valsad';
INSERT INTO retired_locality_backup(kind, area_id, entity_id, note)
SELECT 'entity', e.area_id, e.id, 'valsad/umargam'
  FROM entity e JOIN area l ON l.id = e.area_id JOIN area c ON c.id = l.parent_id
 WHERE l.level = 'locality' AND l.name = 'Umargam' AND c.level = 'city' AND c.name = 'Valsad';
UPDATE entity e SET area_id = NULL
  FROM area l JOIN area c ON c.id = l.parent_id
 WHERE e.area_id = l.id AND l.level = 'locality' AND l.name = 'Umargam' AND c.level = 'city' AND c.name = 'Valsad';
DELETE FROM locality_alias la USING area l, area c
 WHERE la.area_id = l.id AND c.id = l.parent_id AND l.level = 'locality' AND l.name = 'Umargam'
   AND c.level = 'city' AND c.name = 'Valsad';
INSERT INTO retired_locality(area_id, moved_to_path)
SELECT l.id, '/gujarat/valsad'
  FROM area l JOIN area c ON c.id = l.parent_id
 WHERE l.level = 'locality' AND l.name = 'Umargam' AND c.level = 'city' AND c.name = 'Valsad'
ON CONFLICT (area_id) DO NOTHING;
