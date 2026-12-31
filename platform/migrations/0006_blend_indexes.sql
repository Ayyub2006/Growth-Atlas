-- Area-scoped blending (Codex scale check 2026-11-25): never scan the national catalogue per page.
CREATE INDEX IF NOT EXISTS entity_area_source_idx ON entity(area_id, source_id);
CREATE INDEX IF NOT EXISTS observation_latest_idx ON observation(entity_id, as_of DESC, id DESC);
