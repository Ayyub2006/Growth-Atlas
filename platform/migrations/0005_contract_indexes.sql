-- Data contract (docs/platform/DATA_CONTRACT.md): provenance and scale indexes.
ALTER TABLE import_ledger ADD COLUMN parser_version text;
CREATE INDEX series_point_area_period_idx ON series_point(area_id, period);
