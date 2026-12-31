-- 0052 created project_area_override without a grant: publish runs as atlas_admin when an admin import triggers
-- "refresh public pages", and it reads this table, so every admin-triggered refresh failed closed with
-- InsufficientPrivilege (found 2026-11-27 by the platform suite in a proper venv; deploy-time publish runs as the owner,
-- so releases did not show it). Same read-only grant as city_district (0041).
GRANT SELECT ON project_area_override TO atlas_admin;

-- model.unit_line (0049): publish refreshes it and reads it. REFRESH MATERIALIZED VIEW needs the OWNER, so an
-- admin-triggered refresh (atlas_admin) failed with "permission denied for schema model". The refresh is wrapped in a
-- SECURITY DEFINER function owned by the migration owner; atlas_admin may only call it and read the view.
CREATE OR REPLACE FUNCTION model.refresh_unit_line() RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog AS $$ REFRESH MATERIALIZED VIEW model.unit_line $$;  -- fixed statement, no arguments, qualified name: nothing a caller controls
REVOKE ALL ON FUNCTION model.refresh_unit_line() FROM PUBLIC;
GRANT USAGE ON SCHEMA model TO atlas_admin;
GRANT SELECT ON model.unit_line TO atlas_admin;
GRANT EXECUTE ON FUNCTION model.refresh_unit_line() TO atlas_admin;
