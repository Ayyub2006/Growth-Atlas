-- The members functions pin one safe search_path (test_all_member_functions_pin_a_safe_search_path). Their bodies schema-qualify every table, so the
-- narrower path is enough. Applies to the audit, data-operations, search and attention functions (0084 to 0087).
ALTER FUNCTION members.admin_audit_search(bytea, text, text, timestamptz, timestamptz, int, int) SET search_path = pg_catalog, members, public, pg_temp;
ALTER FUNCTION members.admin_data_ops(bytea) SET search_path = pg_catalog, members, public, pg_temp;
ALTER FUNCTION members.admin_global_search(bytea, text) SET search_path = pg_catalog, members, public, pg_temp;
ALTER FUNCTION members.admin_attention(bytea) SET search_path = pg_catalog, members, public, pg_temp;
