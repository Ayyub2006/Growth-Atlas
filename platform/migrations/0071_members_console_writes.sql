-- Console single sign-in, steps 3 and 4 (2026-12-07).
-- Step 3: an advertiser member sees and updates ONLY their own leads and sees their own creatives. The advertiser id is read from the SESSION
--   (members.my_advertiser, 0069); no function takes an advertiser id, so a request cannot name another advertiser's rows.
-- Step 4: admin writes through the API. Every write function re-checks in the database that the session is a live admin with a step-up under
--   30 minutes old (members._admin), and records actor, route, target and detail in members.admin_write_log, which is APPEND-ONLY: the table has
--   no UPDATE/DELETE/TRUNCATE grant for any application role, and a trigger refuses both even for the owner.
-- Not moved yet (still in the old admin): import commit/rollback, review resolve, source on/off with suppression, refresh.

-- ── step 4: the audit table
CREATE TABLE members.admin_write_log (
  id bigserial PRIMARY KEY,
  at timestamptz NOT NULL DEFAULT now(),
  actor_member_id bigint NOT NULL REFERENCES members.member(id),
  route text NOT NULL CHECK (length(route) BETWEEN 1 AND 120),
  target text CHECK (length(target) <= 200),
  detail jsonb
);
CREATE INDEX admin_write_log_at_idx ON members.admin_write_log(at DESC);
REVOKE ALL ON members.admin_write_log FROM PUBLIC;
REVOKE ALL ON SEQUENCE members.admin_write_log_id_seq FROM PUBLIC;
CREATE FUNCTION members._admin_write_log_frozen() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'members.admin_write_log is append-only' USING ERRCODE = '42501'; END $$;
CREATE TRIGGER admin_write_log_no_change BEFORE UPDATE OR DELETE ON members.admin_write_log
  FOR EACH ROW EXECUTE FUNCTION members._admin_write_log_frozen();
CREATE TRIGGER admin_write_log_no_truncate BEFORE TRUNCATE ON members.admin_write_log
  FOR EACH STATEMENT EXECUTE FUNCTION members._admin_write_log_frozen();

-- Record one admin write. Internal: called by the write functions below, never granted to atlas_public. Details must not hold secrets.
CREATE FUNCTION members._admin_log(p_actor bigint, p_route text, p_target text, p_detail jsonb) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
  INSERT INTO members.admin_write_log(actor_member_id, route, target, detail) VALUES (p_actor, p_route, p_target, p_detail);
$$;
REVOKE ALL ON FUNCTION members._admin_log(bigint, text, text, jsonb) FROM PUBLIC;

-- The newest writes, for the Activity page. Admin + fresh step-up.
CREATE FUNCTION members.admin_write_log_list(p_hash bytea, p_limit int DEFAULT 100)
RETURNS TABLE(at timestamptz, actor bigint, route text, target text, detail jsonb)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN QUERY SELECT l.at, l.actor_member_id, l.route, l.target, l.detail FROM members.admin_write_log l ORDER BY l.id DESC LIMIT least(greatest(p_limit, 1), 500);
END $$;

-- First moved write: a source's column mapping (the old POST /admin/sources/{id}/mapping). The caller has already applied the contact-column rule
-- (guard.contact_columns / importer._check_mapping); the database only accepts a flat text-to-text object that has a source_key.
CREATE FUNCTION members.admin_set_source_mapping(p_hash bytea, p_source text, p_mapping jsonb) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE actor bigint := members._admin(p_hash); was jsonb;
BEGIN
  IF actor IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF jsonb_typeof(p_mapping) <> 'object' OR NOT (p_mapping ? 'source_key')
     OR EXISTS (SELECT 1 FROM jsonb_each(p_mapping) e WHERE jsonb_typeof(e.value) <> 'string' OR e.key = '' OR e.value #>> '{}' = '')
     OR (SELECT count(*) FROM jsonb_object_keys(p_mapping)) > 80
  THEN RAISE EXCEPTION 'bad mapping' USING ERRCODE = '22023'; END IF;
  SELECT routes -> 'mapping' INTO was FROM source_registry WHERE id = p_source FOR UPDATE;
  IF NOT FOUND THEN RETURN false; END IF;
  UPDATE source_registry SET routes = jsonb_set(routes, '{mapping}', p_mapping) WHERE id = p_source;
  PERFORM members._admin_log(actor, 'POST /admin/data/sources/mapping', p_source,
    jsonb_build_object('fields', (SELECT count(*) FROM jsonb_object_keys(p_mapping)), 'was_set', was IS NOT NULL));
  RETURN true;
END $$;

-- Read a source's mapping (for the editor). Admin + fresh step-up.
CREATE FUNCTION members.admin_source_mapping(p_hash bytea, p_source text) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN (SELECT coalesce(routes -> 'mapping', '{}'::jsonb) FROM source_registry WHERE id = p_source);
END $$;

-- ── step 3: advertiser members. Scoped ONLY by my_advertiser(session).
CREATE FUNCTION members.advertiser_leads(p_hash bytea) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE adv bigint := members.my_advertiser(p_hash);
BEGIN
  IF adv IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN coalesce((SELECT jsonb_agg(jsonb_build_object('lead_id', l.id, 'received_at', l.received_at, 'ad_id', l.ad_id, 'headline', a.headline,
                     'page_path', p.page_path, 'status', l.status, 'notes', l.notes, 'follow_up', l.follow_up) ORDER BY l.received_at DESC, l.id DESC)
                   FROM (SELECT * FROM portal.lead_crm WHERE advertiser_id = adv ORDER BY received_at DESC, id DESC LIMIT 500) l
                   LEFT JOIN ads.ad a ON a.id = l.ad_id LEFT JOIN ads.placement p ON p.id = l.placement_id), '[]'::jsonb);
END $$;

CREATE FUNCTION members.advertiser_lead_update(p_hash bytea, p_lead bigint, p_status text, p_notes text, p_follow_up date) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE adv bigint := members.my_advertiser(p_hash); mid bigint; prev portal.lead_crm%ROWTYPE; v_notes text := coalesce(p_notes, '');
BEGIN
  IF adv IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF p_status NOT IN ('new', 'contacted', 'site_visit', 'won', 'lost') OR length(v_notes) > 2000 THEN RAISE EXCEPTION 'bad lead update' USING ERRCODE = '22023'; END IF;
  SELECT * INTO prev FROM portal.lead_crm WHERE id = p_lead AND advertiser_id = adv FOR UPDATE;
  IF NOT FOUND THEN RETURN false; END IF;
  UPDATE portal.lead_crm SET status = p_status, notes = v_notes, follow_up = p_follow_up, updated_at = now() WHERE id = p_lead;
  SELECT s.member_id INTO mid FROM members.session s WHERE s.token_hash = p_hash;
  IF prev.status IS DISTINCT FROM p_status OR prev.notes IS DISTINCT FROM v_notes OR prev.follow_up IS DISTINCT FROM p_follow_up THEN
    INSERT INTO members.audit(actor, action, target, detail) VALUES (mid, 'advertiser_lead_update', p_lead,
      jsonb_build_object('from', prev.status, 'to', p_status, 'notes_changed', prev.notes IS DISTINCT FROM v_notes, 'follow_up_changed', prev.follow_up IS DISTINCT FROM p_follow_up));
  END IF;
  RETURN true;
END $$;

CREATE FUNCTION members.advertiser_creatives(p_hash bytea) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE adv bigint := members.my_advertiser(p_hash);
BEGIN
  IF adv IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN coalesce((SELECT jsonb_agg(jsonb_build_object('ad_id', a.id, 'slot', a.slot, 'kind', a.kind, 'headline', a.headline, 'status', a.status,
                     'reject_reason', a.reject_reason, 'updated_at', a.updated_at) ORDER BY a.updated_at DESC, a.id DESC)
                   FROM ads.ad a WHERE a.advertiser_id = adv), '[]'::jsonb);
END $$;

REVOKE ALL ON FUNCTION members.admin_write_log_list(bytea, int), members.admin_set_source_mapping(bytea, text, jsonb), members.admin_source_mapping(bytea, text),
  members.advertiser_leads(bytea), members.advertiser_lead_update(bytea, bigint, text, text, date), members.advertiser_creatives(bytea) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION members.admin_write_log_list(bytea, int), members.admin_set_source_mapping(bytea, text, jsonb), members.admin_source_mapping(bytea, text),
  members.advertiser_leads(bytea), members.advertiser_lead_update(bytea, bigint, text, text, date), members.advertiser_creatives(bytea) TO atlas_public;
