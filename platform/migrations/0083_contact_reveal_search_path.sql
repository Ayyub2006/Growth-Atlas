-- Both contact-reveal functions named pii.* in their bodies, so the extra `pii` entry in their search_path was never needed; pin the one safe path
-- every other members function uses (test_all_member_functions_pin_a_safe_search_path). Bodies are unchanged.
ALTER FUNCTION members.admin_reveal_contact(bytea, bigint, text) SET search_path = pg_catalog, members, public, pg_temp;
ALTER FUNCTION members.admin_listing_contact_reveal(bytea, bigint, text) SET search_path = pg_catalog, members, public, pg_temp;
