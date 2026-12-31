-- Codex 2026-11-25: an undated file must never default to a "source observed" date.
-- import_ledger.date_basis loses its default (NOT NULL stays): every writer must say which it is.
-- A source_observed batch must carry the evidence for its date.
ALTER TABLE import_ledger ADD COLUMN evidence_note text;
UPDATE import_ledger SET evidence_note = 'recorded before evidence notes existed (legacy)'
  WHERE date_basis = 'source_observed' AND evidence_note IS NULL;
ALTER TABLE import_ledger ALTER COLUMN date_basis DROP DEFAULT;
ALTER TABLE import_ledger ADD CONSTRAINT import_ledger_observed_needs_evidence
  CHECK (date_basis = 'acquired_only' OR evidence_note IS NOT NULL);

-- The coverage screen reads the published export-coverage view.
GRANT USAGE ON SCHEMA published TO atlas_admin;
GRANT SELECT ON ALL TABLES IN SCHEMA published TO atlas_admin;
