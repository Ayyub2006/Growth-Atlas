-- Console single sign-in, step 1 (2026-12-04): an `advertiser` member is bound to exactly ONE advertiser (members.member.advertiser_id).
-- The role value already exists (0063). What is new: the binding, and the rule that it is INVITED ONLY.
--   * No route a member or an admin can reach turns anyone into an advertiser: admin_set_role and cli_set_role refuse 'advertiser'.
--     The one way in is cli_bind_advertiser, run on the server by whoever owns the database (not granted to atlas_public), for a plain member
--     and an existing active advertiser. Any other role change clears the binding.
--   * The advertiser id is always read from the SESSION in the database (members.my_advertiser). A request never carries an advertiser id,
--     so it cannot name another advertiser's.
-- Read-only admin pilot views (step 2) are in the same file: Admin + live session + fresh authenticator step-up, checked here again.
-- Aggregates and advertiser names only: no address, phone, lead contact, session id or holder name.
ALTER TABLE members.member ADD COLUMN advertiser_id bigint REFERENCES ads.advertiser(id);
ALTER TABLE members.member ADD CONSTRAINT member_advertiser_bound CHECK (advertiser_id IS NULL OR role = 'advertiser');
CREATE INDEX members_member_advertiser_idx ON members.member(advertiser_id) WHERE advertiser_id IS NOT NULL;

-- An admin may give a member the admin role or take any role back, but cannot create an advertiser (invite only, see cli_bind_advertiser).
CREATE OR REPLACE FUNCTION members.admin_set_role(p_hash bytea, p_target bigint, p_role text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE actor bigint := members._admin(p_hash); was text;
BEGIN
  IF actor IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF p_role NOT IN ('member', 'admin') OR p_target = actor THEN RETURN false; END IF;
  PERFORM 1 FROM members.member WHERE role = 'admin' AND status = 'active' ORDER BY id FOR UPDATE;
  SELECT role INTO was FROM members.member WHERE id = p_target AND status = 'active';
  IF was IS NULL OR was = p_role THEN RETURN false; END IF;
  IF was = 'admin' AND (SELECT count(*) FROM members.member WHERE role = 'admin' AND status = 'active') <= 1 THEN RETURN false; END IF;
  UPDATE members.member SET role = p_role, advertiser_id = NULL, totp_secret_enc = NULL, totp_confirmed_at = NULL, totp_last_step = NULL, totp_enrol_session = NULL,
         totp_enrol_until = CASE WHEN p_role = 'admin' THEN now() + interval '2 hours' END
   WHERE id = p_target;
  DELETE FROM members.session WHERE member_id = p_target;
  INSERT INTO members.audit(actor, action, target, detail) VALUES (actor, 'set_role', p_target, jsonb_build_object('role', p_role, 'was', was));
  RETURN true;
END $$;

CREATE OR REPLACE FUNCTION members.cli_set_role(p_email text, p_role text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE mid bigint;
BEGIN
  IF p_role NOT IN ('member', 'admin') THEN RETURN false; END IF;
  UPDATE members.member SET role = p_role, advertiser_id = NULL, totp_secret_enc = NULL, totp_confirmed_at = NULL, totp_last_step = NULL, totp_enrol_session = NULL,
         totp_enrol_until = CASE WHEN p_role = 'admin' THEN now() + interval '2 hours' END
   WHERE email_hash = hmac(pii._norm('email', p_email), pii._key(), 'sha256') AND status = 'active' RETURNING id INTO mid;
  IF mid IS NULL THEN RETURN false; END IF;
  DELETE FROM members.session WHERE member_id = mid;
  INSERT INTO members.audit(actor, action, target, detail) VALUES (NULL, 'cli_set_role', mid, jsonb_build_object('role', p_role));
  RETURN true;
END $$;
REVOKE ALL ON FUNCTION members.cli_set_role(text, text) FROM PUBLIC;

-- The invitation: a plain active member becomes the advertiser of ONE existing, active advertiser. Owner-run on the server; never granted to atlas_public.
CREATE FUNCTION members.cli_bind_advertiser(p_email text, p_advertiser bigint) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE mid bigint;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM ads.advertiser WHERE id = p_advertiser AND status = 'active' AND killed_at IS NULL) THEN RETURN false; END IF;
  UPDATE members.member SET role = 'advertiser', advertiser_id = p_advertiser
   WHERE email_hash = hmac(pii._norm('email', p_email), pii._key(), 'sha256') AND status = 'active' AND role = 'member' RETURNING id INTO mid;
  IF mid IS NULL THEN RETURN false; END IF;
  DELETE FROM members.session WHERE member_id = mid;
  INSERT INTO members.audit(actor, action, target, detail) VALUES (NULL, 'cli_bind_advertiser', mid, jsonb_build_object('advertiser_id', p_advertiser));
  RETURN true;
END $$;
REVOKE ALL ON FUNCTION members.cli_bind_advertiser(text, bigint) FROM PUBLIC;

-- The signed-in member's advertiser, from the session in the database. NULL for anyone who is not an active advertiser member of an active advertiser.
CREATE FUNCTION members.my_advertiser(p_hash bytea) RETURNS bigint
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
  SELECT a.id FROM members.session s JOIN members.member m ON m.id = s.member_id JOIN ads.advertiser a ON a.id = m.advertiser_id
  WHERE s.token_hash = p_hash AND s.expires_at > now() AND m.status = 'active' AND m.role = 'advertiser'
    AND a.status = 'active' AND a.killed_at IS NULL;
$$;
REVOKE ALL ON FUNCTION members.my_advertiser(bytea) FROM PUBLIC;

-- An advertiser's own numbers: name, creatives by review state, live placements today, leads in the CRM. Scoped ONLY by my_advertiser(session).
CREATE FUNCTION members.advertiser_summary(p_hash bytea) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE adv bigint := members.my_advertiser(p_hash);
BEGIN
  IF adv IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN jsonb_build_object(
    'advertiser', (SELECT a.name FROM ads.advertiser a WHERE a.id = adv),
    'ads_by_status', coalesce((SELECT jsonb_object_agg(status, n) FROM (SELECT status, count(*) AS n FROM ads.ad WHERE advertiser_id = adv GROUP BY status) t), '{}'::jsonb),
    'live_placements', (SELECT count(*) FROM ads.placement p JOIN ads.ad d ON d.id = p.ad_id
                        WHERE d.advertiser_id = adv AND p.during @> (now() AT TIME ZONE 'Asia/Kolkata')::date AND NOT p.paused AND p.killed_at IS NULL),
    'leads', (SELECT count(*) FROM portal.lead_crm WHERE advertiser_id = adv));
END $$;
REVOKE ALL ON FUNCTION members.advertiser_summary(bytea) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION members.my_advertiser(bytea), members.advertiser_summary(bytea) TO atlas_public;

-- ── step 2: read-only admin pilot views. The three checks are the ones in ads/launch_gate.py (tests/test_members_advertiser.py pins them equal).
CREATE FUNCTION members.admin_pilot_gate(p_hash bytea) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE today date := (now() AT TIME ZONE 'Asia/Kolkata')::date;
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN jsonb_build_array(
    jsonb_build_object('id', 'pilot_advertisers', 'label', 'Pilot advertisers with an approved, verified ad on a live placement', 'need', 5,
      'value', (SELECT count(*) FROM (SELECT a.id FROM ads.advertiser a
                JOIN ads.ad d ON d.advertiser_id = a.id AND d.status = 'approved' AND ads.is_verified(d.kind, d.rera_project_no, d.agent_verified_at)
                JOIN ads.placement p ON p.ad_id = d.id AND p.during @> today AND ads.is_locality_page(p.page_path)
                WHERE a.status = 'active' GROUP BY a.id) x)),
    jsonb_build_object('id', 'verified_lead', 'label', 'Verified lead recorded through the trusted path', 'need', 1,
      'value', (SELECT count(*) FROM ads.ad_event WHERE event_type = 'lead_submitted')),
    jsonb_build_object('id', 'measurement_active', 'label', 'Viewable impressions in the last 7 days', 'need', 1,
      'value', (SELECT count(*) FROM ads.ad_event WHERE event_type = 'impression' AND minute_bucket > now() - interval '7 days')));
END $$;

-- Placements (newest 200) and the live booking holds: advertiser name, page, slot, lane, dates, priority. The hold's holder is not returned.
CREATE FUNCTION members.admin_pilot_bookings(p_hash bytea) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN jsonb_build_object(
    'placements', coalesce((SELECT jsonb_agg(jsonb_build_object('id', id, 'page_path', page_path, 'slot', slot, 'lane', lane, 'from', lo, 'to_exclusive', hi,
                                                                'advertiser', name, 'priority', priority) ORDER BY lo DESC, id DESC)
                            FROM (SELECT p.id, p.page_path, p.slot, p.lane, lower(p.during) AS lo, upper(p.during) AS hi, adv.name, li.priority
                                  FROM ads.placement p JOIN ads.ad a ON a.id = p.ad_id JOIN ads.advertiser adv ON adv.id = a.advertiser_id
                                  LEFT JOIN ads.line_item li ON li.id = p.line_item_id
                                  ORDER BY lower(p.during) DESC, p.id DESC LIMIT 200) t), '[]'::jsonb),
    'holds', coalesce((SELECT jsonb_agg(jsonb_build_object('page_path', page_path, 'slot', slot, 'lane', lane, 'week_start', week_start, 'expires_at', expires_at) ORDER BY expires_at)
                       FROM ads.booking_hold WHERE expires_at > now()), '[]'::jsonb),
    'approved_ads', (SELECT count(*) FROM ads.ad WHERE status = 'approved'));
END $$;

-- Funnel per placement over IST days p_from..p_to (at most 366): eligible/served from delivery_daily, stored events from ad_event. Counts only.
CREATE FUNCTION members.admin_pilot_funnel(p_hash bytea, p_from date, p_to date) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE t0 timestamptz := p_from::timestamp AT TIME ZONE 'Asia/Kolkata'; t1 timestamptz := (p_to + 1)::timestamp AT TIME ZONE 'Asia/Kolkata';
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF p_from IS NULL OR p_to IS NULL OR p_from > p_to OR p_to - p_from >= 366 THEN RAISE EXCEPTION 'bad range' USING ERRCODE = '22023'; END IF;
  RETURN coalesce((SELECT jsonb_agg(row_to_json(r)::jsonb ORDER BY r.page_path, r.slot, r.placement_id) FROM (
    SELECT p.id AS placement_id, p.page_path, p.slot, adv.name AS advertiser,
      (SELECT coalesce(sum(n), 0) FROM ads.delivery_daily d WHERE d.placement_id = p.id AND d.day BETWEEN p_from AND p_to
         AND d.reason IN ('served', 'lost_rotation', 'capped', 'paced', 'excluded'))::bigint AS eligible,
      (SELECT coalesce(sum(n), 0) FROM ads.delivery_daily d WHERE d.placement_id = p.id AND d.day BETWEEN p_from AND p_to AND d.reason = 'served')::bigint AS served,
      (SELECT count(*) FROM ads.ad_event e WHERE e.placement_id = p.id AND e.minute_bucket >= t0 AND e.minute_bucket < t1 AND e.event_type = 'impression') AS viewable,
      (SELECT count(*) FROM ads.ad_event e WHERE e.placement_id = p.id AND e.minute_bucket >= t0 AND e.minute_bucket < t1 AND e.event_type = 'open') AS opens,
      (SELECT count(*) FROM ads.ad_event e WHERE e.placement_id = p.id AND e.minute_bucket >= t0 AND e.minute_bucket < t1 AND e.event_type = 'form_start') AS form_starts,
      (SELECT count(*) FROM ads.ad_event e WHERE e.placement_id = p.id AND e.minute_bucket >= t0 AND e.minute_bucket < t1 AND e.event_type = 'lead_submitted') AS verified_leads
    FROM ads.placement p JOIN ads.ad a ON a.id = p.ad_id JOIN ads.advertiser adv ON adv.id = a.advertiser_id
    WHERE p.during && daterange(p_from, p_to + 1)) r), '[]'::jsonb);
END $$;
REVOKE ALL ON FUNCTION members.admin_pilot_gate(bytea), members.admin_pilot_bookings(bytea), members.admin_pilot_funnel(bytea, date, date) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION members.admin_pilot_gate(bytea), members.admin_pilot_bookings(bytea), members.admin_pilot_funnel(bytea, date, date) TO atlas_public;
