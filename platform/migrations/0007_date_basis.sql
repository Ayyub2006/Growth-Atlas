-- Codex 2026-11-25: an undated file's import date is NOT an observation date.
-- date_basis='acquired_only' batches seed levels but never freshness, trend or "updated" claims.
ALTER TABLE import_ledger ADD COLUMN IF NOT EXISTS date_basis text NOT NULL DEFAULT 'source_observed'
  CHECK (date_basis IN ('source_observed', 'acquired_only'));
ALTER TABLE import_ledger ADD COLUMN IF NOT EXISTS acquired_at date;
