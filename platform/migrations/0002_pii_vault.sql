-- Locked, admin-only contact vault (spec §16c.2; Plan 1 Task 1; Codex reviews 2026-11-24).
-- Actor identity is session_user (the authenticated login); never caller text.
-- Key: session setting atlas.pii_key, set by the trusted service; never stored in the DB.
CREATE SCHEMA pii;
REVOKE ALL ON SCHEMA pii FROM PUBLIC;
GRANT USAGE ON SCHEMA pii TO atlas_admin;

DO $$ BEGIN
  CREATE TYPE pii.purpose AS ENUM ('dedupe','seller_identity','ad_outreach');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE pii.contact (
  id bigserial PRIMARY KEY,
  entity_id bigint NOT NULL REFERENCES public.entity(id),  -- RESTRICT: erase first (pii.erase_entity)
  source_id text NOT NULL REFERENCES public.source_registry(id),
  kind text NOT NULL CHECK (kind IN ('phone','email','name')),
  value_enc bytea NOT NULL,
  value_hash bytea NOT NULL,  -- keyed HMAC of the normalised value: dedupe without plaintext
  purpose pii.purpose NOT NULL,
  first_seen date NOT NULL,
  last_seen date NOT NULL,
  retain_until date NOT NULL,
  UNIQUE (entity_id, kind, value_hash)
);

CREATE TABLE pii.access_log (
  id bigserial PRIMARY KEY,
  contact_id bigint NOT NULL,
  who text NOT NULL,
  reason text NOT NULL,
  at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE pii.erasure_request (
  id bigserial PRIMARY KEY,
  entity_id bigint NOT NULL,
  requested_by text NOT NULL,
  recorded_by text NOT NULL DEFAULT session_user,
  requested_at timestamptz NOT NULL DEFAULT now(),
  due_by timestamptz NOT NULL DEFAULT now() + interval '30 days',
  done_at timestamptz
);

-- Non-PII receipt: never holds a contact value.
CREATE TABLE pii.erasure_receipt (
  contact_id bigint NOT NULL,
  entity_id bigint NOT NULL,
  reason text NOT NULL CHECK (reason IN ('retention','request','rollback')),
  request_id bigint,
  at timestamptz NOT NULL DEFAULT now()
);

CREATE FUNCTION pii._key() RETURNS text LANGUAGE plpgsql AS $$
DECLARE k text := current_setting('atlas.pii_key', true);
BEGIN
  IF k IS NULL OR length(k) < 16 THEN RAISE EXCEPTION 'atlas.pii_key not set'; END IF;
  RETURN k;
END $$;

CREATE FUNCTION pii._norm(p_kind text, p_value text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN p_kind = 'phone' THEN regexp_replace(p_value, '[^0-9]', '', 'g')
              ELSE lower(btrim(p_value)) END;
$$;

CREATE FUNCTION pii.put_contact(p_entity bigint, p_source text, p_kind text, p_value text,
                                p_purpose pii.purpose, p_last_seen date)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path = pii, public AS $$
DECLARE new_id bigint;
BEGIN
  INSERT INTO pii.contact(entity_id, source_id, kind, value_enc, value_hash, purpose,
                          first_seen, last_seen, retain_until)
  VALUES (p_entity, p_source, p_kind, pgp_sym_encrypt(p_value, pii._key()),
          hmac(pii._norm(p_kind, p_value), pii._key(), 'sha256'), p_purpose,
          p_last_seen, p_last_seen, p_last_seen + 180)
  ON CONFLICT (entity_id, kind, value_hash) DO UPDATE
    SET last_seen = GREATEST(pii.contact.last_seen, EXCLUDED.last_seen),
        retain_until = GREATEST(pii.contact.last_seen, EXCLUDED.last_seen) + 180
  RETURNING id INTO new_id;
  RETURN new_id;
END $$;

CREATE FUNCTION pii.read_contact(p_contact bigint, p_reason text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pii, public AS $$
DECLARE v text;
BEGIN
  IF p_reason IS NULL OR btrim(p_reason) = '' THEN
    RAISE EXCEPTION 'a reason is required to read a contact';
  END IF;
  SELECT pgp_sym_decrypt(value_enc, pii._key()) INTO v FROM pii.contact WHERE id = p_contact;
  IF v IS NULL THEN RAISE EXCEPTION 'contact % not found', p_contact; END IF;
  INSERT INTO pii.access_log(contact_id, who, reason) VALUES (p_contact, session_user, p_reason);
  RETURN v;
END $$;

CREATE VIEW pii.access_log_view AS SELECT contact_id, who, reason, at FROM pii.access_log;

CREATE FUNCTION pii.purge_expired(p_today date) RETURNS int
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pii, public AS $$
DECLARE n int;
BEGIN
  WITH gone AS (DELETE FROM pii.contact WHERE retain_until < p_today RETURNING id, entity_id)
  INSERT INTO pii.erasure_receipt(contact_id, entity_id, reason)
  SELECT id, entity_id, 'retention' FROM gone;
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $$;

CREATE FUNCTION pii.request_erasure(p_entity bigint, p_requested_by text) RETURNS bigint
LANGUAGE sql SECURITY DEFINER SET search_path = pii, public AS $$
  INSERT INTO pii.erasure_request(entity_id, requested_by) VALUES (p_entity, p_requested_by)
  RETURNING id;
$$;

CREATE FUNCTION pii.process_erasures(p_now timestamptz) RETURNS int
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pii, public AS $$
DECLARE r record; n int := 0;
BEGIN
  FOR r IN SELECT id, entity_id FROM pii.erasure_request WHERE done_at IS NULL LOOP
    WITH gone AS (DELETE FROM pii.contact WHERE entity_id = r.entity_id RETURNING id, entity_id)
    INSERT INTO pii.erasure_receipt(contact_id, entity_id, reason, request_id)
    SELECT id, entity_id, 'request', r.id FROM gone;
    UPDATE pii.erasure_request SET done_at = p_now WHERE id = r.id;
    n := n + 1;
  END LOOP;
  RETURN n;
END $$;

-- Defined entity-delete path: erase contacts (with non-PII receipts) before an entity is deleted.
CREATE FUNCTION pii.erase_entity(p_entity bigint, p_reason text) RETURNS int
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pii, public AS $$
DECLARE n int;
BEGIN
  WITH gone AS (DELETE FROM pii.contact WHERE entity_id = p_entity RETURNING id, entity_id)
  INSERT INTO pii.erasure_receipt(contact_id, entity_id, reason)
  SELECT id, entity_id, p_reason FROM gone;
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $$;

CREATE FUNCTION pii.overdue_erasures(p_now timestamptz)
RETURNS TABLE(id bigint, entity_id bigint, due_by timestamptz)
LANGUAGE sql SECURITY DEFINER SET search_path = pii, public AS $$
  SELECT id, entity_id, due_by FROM pii.erasure_request WHERE done_at IS NULL AND due_by < p_now;
$$;

-- Lock down: no table access for anyone but the owner; admins get functions + own-log view.
REVOKE ALL ON ALL TABLES IN SCHEMA pii FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA pii FROM PUBLIC;
GRANT EXECUTE ON FUNCTION pii.put_contact(bigint, text, text, text, pii.purpose, date),
  pii.read_contact(bigint, text), pii.request_erasure(bigint, text),
  pii.process_erasures(timestamptz), pii.overdue_erasures(timestamptz),
  pii.purge_expired(date) TO atlas_admin;
GRANT SELECT ON pii.access_log_view TO atlas_admin;
