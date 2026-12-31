-- Data contract: the source unit is stored as given (sqm); that it was inferred is a flag, not part of the unit.
ALTER TABLE project RENAME COLUMN area_unit TO area_unit_src;
UPDATE project SET area_unit_src = 'sqm' WHERE area_unit_src = 'sqm_inferred';
