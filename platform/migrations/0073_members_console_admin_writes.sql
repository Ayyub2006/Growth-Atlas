-- Console admin writes that need the Python importer / publish / locality code (2026-12-07, parity slice B).
-- Those flows need table rights only the old per-admin atlas_admin roles had, so they cannot be pure SQL like members.admin_set_source_mapping.
-- Design: ONE dedicated DB role, atlas_console_ops (a member of atlas_admin), used only by console_admin_write.py through its own DSN
-- (env CONSOLE_OPS_DSN; unset => the routes answer 503). It is never added to the public pool and atlas_public gets NO new table or function grant
-- except the contact-reveal function below. Every ops transaction starts with members.ops_authorize(): it re-checks, inside the database, that the
-- session is a live admin with a step-up under 30 minutes old and writes members.admin_write_log in the SAME transaction as the work, so a
-- rolled-back write leaves no audit row and a committed write always has one.
--
-- OUT OF BAND, once per environment (never in SQL, never in git; the role is created NOLOGIN so it cannot be used until this is done):
--   psql "$OWNER_DSN" -v pw="$(python3 -c 'import secrets;print(secrets.token_urlsafe(32))')" \
--        -c "ALTER ROLE atlas_console_ops LOGIN PASSWORD :'pw'"
--   then put that password in the API's CONSOLE_OPS_DSN (postgresql://atlas_console_ops:<pw>@<host>/<db>) in the server's platform/.env only.
-- Revoke at any time with: ALTER ROLE atlas_console_ops NOLOGIN;  (the console write routes then answer 503; the public API is unaffected).

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'atlas_console_ops') THEN
    CREATE ROLE atlas_console_ops NOLOGIN;
  END IF;
END $$;
GRANT atlas_admin TO atlas_console_ops;  -- the same table rights as the old per-admin roles, nothing more
GRANT USAGE ON SCHEMA members TO atlas_console_ops;  -- to call ops_authorize only; no table in it is granted

-- A detail object that goes into the audit log must be small and must not look like it carries a secret or a contact: counts, ids and enums only.
CREATE FUNCTION members._admin_detail_ok(p_detail jsonb) RETURNS boolean
LANGUAGE sql IMMUTABLE SET search_path = pg_catalog, pg_temp AS $$
  SELECT p_detail IS NULL OR (
    jsonb_typeof(p_detail) = 'object'
    AND pg_column_size(p_detail) <= 2000
    AND NOT EXISTS (SELECT 1 FROM jsonb_each(p_detail) e
                    WHERE e.key ~* '(pass|token|secret|mail|phone|mobile|contact|invite|cookie|reason|note|value)'
                       OR (jsonb_typeof(e.value) = 'string' AND length(e.value #>> '{}') > 200)
                       OR jsonb_typeof(e.value) IN ('object', 'array')));
$$;
REVOKE ALL ON FUNCTION members._admin_detail_ok(jsonb) FROM PUBLIC;

-- First statement of every ops transaction. Returns the acting member's id (used as the operator name "member:<id>").
CREATE FUNCTION members.ops_authorize(p_hash bytea, p_route text, p_target text, p_detail jsonb DEFAULT '{}'::jsonb) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE actor bigint := members._admin(p_hash);
BEGIN
  IF actor IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF NOT members._admin_detail_ok(p_detail) THEN RAISE EXCEPTION 'audit detail refused' USING ERRCODE = '22023'; END IF;
  PERFORM members._admin_log(actor, p_route, p_target, p_detail);
  RETURN actor;
END $$;

-- Contact reveal (old POST /admin/contacts/{id}/reveal). Runs on the PUBLIC connection: decrypts with the session-local key the API sets, and writes
-- BOTH pii.access_log (who = "member:<id>"; pii.read_contact would log session_user, the shared API role) and admin_write_log. The reason goes only
-- to the vault's own access log, as before; the write log keeps the contact id and its kind, never the value or the reason.
CREATE FUNCTION members.admin_reveal_contact(p_hash bytea, p_contact bigint, p_reason text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, pii, public, pg_temp AS $$
DECLARE actor bigint := members._admin(p_hash); r text := btrim(coalesce(p_reason, '')); v text; k text;
BEGIN
  IF actor IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF r = '' OR length(r) > 300 THEN RAISE EXCEPTION 'a reason of 1 to 300 characters is required' USING ERRCODE = '22023'; END IF;
  SELECT pgp_sym_decrypt(c.value_enc, pii._key()), c.kind INTO v, k FROM pii.contact c WHERE c.id = p_contact;
  IF v IS NULL THEN RETURN NULL; END IF;
  INSERT INTO pii.access_log(contact_id, who, reason) VALUES (p_contact, 'member:' || actor, r);
  PERFORM members._admin_log(actor, 'POST /admin/data/contacts/reveal', p_contact::text, jsonb_build_object('kind', k));
  RETURN v;
END $$;

REVOKE ALL ON FUNCTION members.ops_authorize(bytea, text, text, jsonb), members.admin_reveal_contact(bytea, bigint, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION members.ops_authorize(bytea, text, text, jsonb) TO atlas_console_ops;
GRANT EXECUTE ON FUNCTION members.admin_reveal_contact(bytea, bigint, text) TO atlas_public;
