-- Codex 2026-11-25: a source cannot have been collected after we received it. Both dates are IST
-- calendar days (the writers compute them in Asia/Kolkata); the database refuses the rest.
ALTER TABLE import_ledger ADD CONSTRAINT import_ledger_no_future_source_date
  CHECK (date_basis <> 'source_observed' OR as_of IS NULL OR acquired_at IS NULL OR as_of <= acquired_at);
