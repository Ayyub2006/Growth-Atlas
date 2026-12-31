-- Import guard support (spec 16e, Plan 1 Task 3-4).
-- observation_seen records every batch that SAW an observation (the first batch and every
-- re-observation). entity.last_seen is always max(seen_on), so a rollback can restore it exactly.
CREATE TABLE observation_seen (
  observation_id bigint NOT NULL REFERENCES observation(id) ON DELETE CASCADE,
  batch_id uuid NOT NULL REFERENCES import_ledger(batch_id) ON DELETE CASCADE,
  seen_on date NOT NULL,
  PRIMARY KEY (observation_id, batch_id)
);
CREATE INDEX observation_seen_batch_idx ON observation_seen(batch_id);
CREATE INDEX observation_batch_idx ON observation(batch_id);
CREATE INDEX observation_entity_asof_idx ON observation(entity_id, as_of);
CREATE INDEX entity_first_batch_idx ON entity(first_batch);
CREATE INDEX import_ledger_sha_idx ON import_ledger(source_id, file_sha256);

-- Provisional flag for series points the source marks provisional (RBI latest quarter).
ALTER TABLE series_point ADD COLUMN provisional boolean NOT NULL DEFAULT false;
