-- Plan 2 Task 5: what the admin portal's per-admin DB roles may do, plus the refresh log.
-- Least privilege: each admin role gets only the table rights the import, review and publish flows
-- use (no blanket grant). Credential tables (admin_*) and the vault stay unreachable.
CREATE TABLE publish_run (
  id bigserial PRIMARY KEY,
  requested_by text NOT NULL DEFAULT session_user,
  requested_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz,
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'done')),
  reason text,
  changed_pages int
);
CREATE INDEX publish_run_requested_idx ON publish_run(requested_at DESC);

-- A rejected locality name stays out of the review queue on later imports.
CREATE TABLE locality_reject (
  city_area_id bigint REFERENCES area(id),
  alias_spaced text NOT NULL,
  rejected_by text NOT NULL DEFAULT session_user,
  at timestamptz NOT NULL DEFAULT now(),
  UNIQUE NULLS NOT DISTINCT (city_area_id, alias_spaced)
);

GRANT SELECT ON ALL TABLES IN SCHEMA public TO atlas_admin;
REVOKE ALL ON admin_user, admin_login_failure, admin_session FROM atlas_admin;
GRANT INSERT, UPDATE ON import_ledger, staging_row, entity, observation, observation_seen,
  entity_link, series_point, locality_alias, locality_review, locality_card_calc,
  locality_supply_calc, city_gate_calc, city_address_qa, page_state, project_locality,
  publish_run TO atlas_admin;
GRANT INSERT ON locality_reject TO atlas_admin;
GRANT DELETE ON entity, observation, observation_seen, entity_link, series_point,
  locality_review, project_locality, staging_row TO atlas_admin;
GRANT UPDATE (enabled, routes) ON source_registry TO atlas_admin;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO atlas_admin;
GRANT EXECUTE ON FUNCTION pii.erase_entity(bigint, text) TO atlas_admin;
