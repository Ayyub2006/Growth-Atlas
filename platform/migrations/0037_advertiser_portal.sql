-- Plan 3 Tasks 5 and 6: the advertiser portal (pilot) and the admin pilot tools.
--
-- TENANCY AND LOGIN ARE ENFORCED HERE, not in Python. The portal service connects as a member of
-- atlas_portal, which owns nothing and can read no table: it may only EXECUTE the portal.*
-- functions below. A session can be minted ONLY by portal.authenticate, which proves the password
-- (bcrypt, pgcrypto) and the TOTP code (RFC 6238, in SQL) inside the database, enforces the
-- lockout, and returns a random token generated in the database. Every data function takes that
-- SESSION TOKEN (never an advertiser id or a user id), derives the advertiser from it, and touches
-- only that advertiser's rows. There is deliberately no function that returns a user id or creates
-- a session from one, so SQL access as atlas_portal cannot impersonate a tenant. Unknown, expired
-- or cross-tenant references return NULL / no rows / false.
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'atlas_portal') THEN
    CREATE ROLE atlas_portal NOLOGIN;
  END IF;
END $$;

CREATE SCHEMA portal;

-- Login credentials for advertiser staff. The password is set by the invitee through a one-time
-- link (only the sha256 of the link token is stored); an admin never knows it.
ALTER TABLE ads.advertiser_user
  ADD COLUMN pw_hash text,                      -- bcrypt (pgcrypto crypt); NULL until invite accepted
  ADD COLUMN totp_secret_enc bytea,             -- pgp_sym_encrypt_bytea of the 20-byte secret; NULL = off
  ADD COLUMN last_totp_step bigint NOT NULL DEFAULT 0,
  ADD COLUMN active boolean NOT NULL DEFAULT true,
  ADD COLUMN invite_hash bytea,
  ADD COLUMN invite_expires timestamptz;
CREATE UNIQUE INDEX advertiser_user_invite_idx ON ads.advertiser_user (invite_hash)
  WHERE invite_hash IS NOT NULL;

ALTER TABLE ads.ad ADD COLUMN reject_reason text
  CHECK (reject_reason IS NULL OR length(reject_reason) <= 500);

CREATE TABLE portal.session (
  token_hash bytea PRIMARY KEY,                 -- sha256 of the cookie token
  user_id bigint NOT NULL REFERENCES ads.advertiser_user(id) ON DELETE CASCADE,
  csrf_token text NOT NULL,
  ip text,
  created_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL
);
CREATE INDEX portal_session_expiry_idx ON portal.session (expires_at);

CREATE TABLE portal.login_failure (
  id bigserial PRIMARY KEY,
  ip text NOT NULL,
  email text NOT NULL,
  at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX portal_login_failure_ip_idx ON portal.login_failure (ip, at);
CREATE INDEX portal_login_failure_email_idx ON portal.login_failure (email, at);

-- The advertiser's lead CRM. This is a SHELL: Task 4 (verified leads, blocked on the SMS provider)
-- will insert one row per delivered lead through a trusted function. It holds no visitor PII;
-- name / phone / email stay in the `leads` schema and will be joined by advertiser-scoped reads.
CREATE TABLE portal.lead_crm (
  id bigserial PRIMARY KEY,
  advertiser_id bigint NOT NULL REFERENCES ads.advertiser(id),
  ad_id bigint REFERENCES ads.ad(id),
  placement_id bigint REFERENCES ads.placement(id),
  lead_ref bigint,                              -- the leads-schema id, once Task 4 exists
  received_at timestamptz NOT NULL DEFAULT now(),
  status text NOT NULL DEFAULT 'new'
    CHECK (status IN ('new', 'contacted', 'site_visit', 'won', 'lost')),
  notes text NOT NULL DEFAULT '' CHECK (length(notes) <= 2000),
  follow_up date,
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX portal_lead_crm_adv_idx ON portal.lead_crm (advertiser_id, received_at DESC);

CREATE TABLE portal.crm_audit (
  id bigserial PRIMARY KEY,
  lead_id bigint NOT NULL REFERENCES portal.lead_crm(id),
  user_id bigint NOT NULL,
  at timestamptz NOT NULL DEFAULT now(),
  from_status text,
  to_status text,
  detail jsonb NOT NULL DEFAULT '{}'
);

-- A bcrypt hash of a random value nobody knows, generated when this migration runs (never a literal
-- in source). authenticate compares against it for unknown addresses, so a missing user costs the
-- same as a wrong password.
CREATE TABLE portal.auth_dummy (hash text NOT NULL);
INSERT INTO portal.auth_dummy SELECT crypt(encode(gen_random_bytes(24), 'hex'), gen_salt('bf', 12));

-- ---- session resolution and crypto helpers (internal: not executable by the portal role) -------
CREATE FUNCTION portal._who(p_token text) RETURNS TABLE (user_id bigint, advertiser_id bigint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT u.id, u.advertiser_id
  FROM portal.session s
  JOIN ads.advertiser_user u ON u.id = s.user_id AND u.active
  JOIN ads.advertiser a ON a.id = u.advertiser_id AND a.status = 'active' AND a.killed_at IS NULL
  WHERE s.token_hash = digest(p_token, 'sha256') AND s.expires_at > now()
$$;

-- The data key (atlas.portal_key) is a session setting set by the trusted service, never stored.
CREATE FUNCTION portal._key() RETURNS text LANGUAGE plpgsql STABLE
SET search_path = pg_catalog, public AS $$
DECLARE k text := current_setting('atlas.portal_key', true);
BEGIN
  IF k IS NULL OR length(k) < 16 THEN
    RAISE EXCEPTION 'atlas.portal_key is not set';   -- fail closed
  END IF;
  RETURN k;
END $$;

-- RFC 6238 TOTP (HMAC-SHA1, 30 s step, 6 digits) accepted one step either side of now. Returns the
-- matching step, or NULL. The caller must still spend the step once (replay guard).
CREATE FUNCTION portal._totp_step(p_secret bytea, p_code text, p_now timestamptz DEFAULT now())
RETURNS bigint LANGUAGE plpgsql STABLE SET search_path = pg_catalog, public AS $$
DECLARE cur bigint := floor(extract(epoch FROM p_now) / 30)::bigint; h bytea; o int; n bigint;
BEGIN
  IF p_code IS NULL OR p_code !~ '^[0-9]{6}$' THEN RETURN NULL; END IF;
  FOR step IN cur - 1 .. cur + 1 LOOP
    h := hmac(int8send(step), p_secret, 'sha1');
    o := get_byte(h, 19) & 15;
    n := ((get_byte(h, o) & 127)::bigint << 24) | (get_byte(h, o + 1)::bigint << 16)
         | (get_byte(h, o + 2)::bigint << 8) | get_byte(h, o + 3)::bigint;
    IF lpad((n % 1000000)::text, 6, '0') = p_code THEN RETURN step; END IF;
  END LOOP;
  RETURN NULL;
END $$;

-- ---- before login: the ONLY way to get a session -----------------------------------------------
-- status: 'ok' (token and csrf set) | 'invalid' (wrong email, password, code or inactive account:
-- one answer for all) | 'locked' (5 failures in 15 minutes for this ip or this email). A failure
-- is recorded; a success creates exactly one session. The token exists only in this return value.
CREATE FUNCTION portal.authenticate(p_email text, p_password text, p_totp text, p_ip text)
RETURNS TABLE (status text, token text, csrf text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
  v_em text := lower(left(coalesce(p_email, ''), 120)); v_ip text := left(coalesce(p_ip, ''), 64);
  u record; pw_ok boolean; step bigint := NULL; tok text; cs text;
  dummy text;
BEGIN
  SELECT d.hash INTO dummy FROM portal.auth_dummy d;
  IF (SELECT count(*) FROM portal.login_failure f
      WHERE f.ip = v_ip AND f.at > now() - interval '15 minutes') >= 5
     OR (SELECT count(*) FROM portal.login_failure f
         WHERE f.email = v_em AND f.at > now() - interval '15 minutes') >= 5 THEN
    RETURN QUERY SELECT 'locked'::text, NULL::text, NULL::text;
    RETURN;
  END IF;
  SELECT x.id, x.pw_hash, x.totp_secret_enc,
         (x.active AND x.pw_hash IS NOT NULL AND a.status = 'active' AND a.killed_at IS NULL) AS live
    INTO u
  FROM ads.advertiser_user x JOIN ads.advertiser a ON a.id = x.advertiser_id WHERE x.email = v_em;
  -- always one bcrypt comparison, so an unknown address costs the same as a wrong password
  pw_ok := crypt(coalesce(p_password, ''), coalesce(u.pw_hash, dummy)) = coalesce(u.pw_hash, dummy)
           AND u.pw_hash IS NOT NULL AND coalesce(u.live, false);
  IF pw_ok AND u.totp_secret_enc IS NOT NULL THEN
    step := portal._totp_step(pgp_sym_decrypt_bytea(u.totp_secret_enc, portal._key()), p_totp);
    IF step IS NOT NULL THEN
      UPDATE ads.advertiser_user SET last_totp_step = step
      WHERE id = u.id AND last_totp_step < step;       -- a step is spendable once
      IF NOT FOUND THEN step := NULL; END IF;
    END IF;
    pw_ok := step IS NOT NULL;
  END IF;
  IF NOT pw_ok THEN
    INSERT INTO portal.login_failure (ip, email) VALUES (v_ip, v_em);
    DELETE FROM portal.login_failure WHERE at < now() - interval '1 day';
    RETURN QUERY SELECT 'invalid'::text, NULL::text, NULL::text;
    RETURN;
  END IF;
  tok := translate(rtrim(encode(gen_random_bytes(32), 'base64'), '='), '+/', '-_');
  cs := translate(rtrim(encode(gen_random_bytes(32), 'base64'), '='), '+/', '-_');
  DELETE FROM portal.session WHERE expires_at < now();
  INSERT INTO portal.session (token_hash, user_id, csrf_token, ip, expires_at)
  VALUES (digest(tok, 'sha256'), u.id, cs, v_ip, now() + interval '8 hours');
  RETURN QUERY SELECT 'ok'::text, tok, cs;
END $$;

CREATE FUNCTION portal.session_delete(p_token text) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  DELETE FROM portal.session WHERE token_hash = digest(p_token, 'sha256')
$$;

CREATE FUNCTION portal.invite_peek(p_invite text) RETURNS text
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT u.email FROM ads.advertiser_user u JOIN ads.advertiser a ON a.id = u.advertiser_id
  WHERE u.invite_hash = digest(p_invite, 'sha256') AND u.invite_expires > now() AND u.active
    AND a.status = 'active'
$$;

-- Accept an invite: set the password (hashed here, bcrypt cost 12) and optionally enable TOTP with a
-- secret generated here. Returns the secret as hex ONCE (the app shows it as an authenticator
-- key); '' when TOTP stays off; NULL when the invite is invalid or expired or the ip is locked.
CREATE FUNCTION portal.invite_accept(p_invite text, p_password text, p_enable_totp boolean,
                                     p_ip text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE sec bytea; hexsec text := ''; v_ip text := left(coalesce(p_ip, ''), 64);
BEGIN
  IF (SELECT count(*) FROM portal.login_failure f
      WHERE f.ip = v_ip AND f.at > now() - interval '15 minutes') >= 5 THEN
    RETURN NULL;
  END IF;
  IF length(coalesce(p_password, '')) < 12 OR octet_length(p_password) > 72 THEN
    RAISE EXCEPTION 'the password must be 12 to 72 bytes';
  END IF;
  IF p_enable_totp THEN
    sec := gen_random_bytes(20);
    hexsec := encode(sec, 'hex');
  END IF;
  UPDATE ads.advertiser_user SET pw_hash = crypt(p_password, gen_salt('bf', 12)),
    totp_secret_enc = CASE WHEN p_enable_totp
                      THEN pgp_sym_encrypt_bytea(sec, portal._key()) END,
    last_totp_step = 0, invite_hash = NULL, invite_expires = NULL
  WHERE invite_hash = digest(p_invite, 'sha256') AND invite_expires > now() AND active;
  IF NOT FOUND THEN
    INSERT INTO portal.login_failure (ip, email) VALUES (v_ip, '(invite)');
    RETURN NULL;                                 -- single use
  END IF;
  RETURN hexsec;
END $$;

-- ---- after login: every function resolves the advertiser from the session hash -----------------
CREATE FUNCTION portal.session_info(p_token text)
RETURNS TABLE (user_id bigint, advertiser_id bigint, advertiser_name text, advertiser_kind text,
               email text, role text, csrf_token text, has_totp boolean)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT u.id, a.id, a.name, a.kind, u.email, u.role, s.csrf_token, u.totp_secret_enc IS NOT NULL
  FROM portal._who(p_token) w
  JOIN ads.advertiser_user u ON u.id = w.user_id
  JOIN ads.advertiser a ON a.id = w.advertiser_id
  JOIN portal.session s ON s.token_hash = digest(p_token, 'sha256')
$$;

CREATE FUNCTION portal.my_placements(p_token text)
RETURNS TABLE (placement_id bigint, page_path text, slot text, lane smallint, during daterange,
               state text, ad_id bigint, headline text, ad_status text, creative_format text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT p.id, p.page_path, p.slot, p.lane, p.during,
         CASE WHEN p.killed_at IS NOT NULL OR a.killed_at IS NOT NULL THEN 'killed'
              WHEN p.paused THEN 'paused'
              WHEN upper(p.during) <= (now() AT TIME ZONE 'Asia/Kolkata')::date THEN 'ended'
              WHEN lower(p.during) > (now() AT TIME ZONE 'Asia/Kolkata')::date THEN 'scheduled'
              ELSE 'live' END,
         a.id, a.headline, a.status, a.creative_format
  FROM portal._who(p_token) w
  JOIN ads.ad a ON a.advertiser_id = w.advertiser_id
  JOIN ads.placement p ON p.ad_id = a.id
  ORDER BY lower(p.during) DESC, p.id
$$;

CREATE FUNCTION portal.ad_list(p_token text)
RETURNS TABLE (ad_id bigint, slot text, kind text, headline text, status text,
               reject_reason text, updated_at timestamptz, creative_format text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT a.id, a.slot, a.kind, a.headline, a.status, a.reject_reason, a.updated_at,
         a.creative_format
  FROM portal._who(p_token) w JOIN ads.ad a ON a.advertiser_id = w.advertiser_id
  ORDER BY a.updated_at DESC, a.id DESC
$$;

CREATE FUNCTION portal.ad_get(p_token text, p_ad bigint) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT jsonb_build_object(
    'ad_id', a.id, 'slot', a.slot, 'ad_kind', a.kind, 'advertiser', adv.name,
    'headline', a.headline, 'body', a.body, 'image_url', a.image_url, 'cta_url', a.cta_url,
    'rera_project_no', a.rera_project_no, 'rera_agent_no', a.rera_agent_no,
    'rera_qr_asset', a.rera_qr_asset, 'creative_format', a.creative_format,
    'status', a.status, 'reject_reason', a.reject_reason,
    'agent_verified', a.agent_verified_at IS NOT NULL,
    'qr_verified', a.rera_qr_verified_at IS NOT NULL)
  FROM portal._who(p_token) w
  JOIN ads.ad a ON a.advertiser_id = w.advertiser_id AND a.id = p_ad
  JOIN ads.advertiser adv ON adv.id = a.advertiser_id
$$;

-- Create (p_ad NULL) or edit a DRAFT / REJECTED creative of the session's advertiser. The kind is
-- the advertiser's own; verification stamps are cleared (an admin re-checks). NULL = not yours or
-- not editable. Table CHECKs (lengths, https, RERA presence) raise on bad values.
CREATE FUNCTION portal.ad_save(p_token text, p_ad bigint, p_slot text, p_headline text,
    p_body text, p_cta_url text, p_image_url text, p_rera_project_no text, p_rera_agent_no text,
    p_rera_qr_asset text) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE uid bigint; advid bigint; k text; new_id bigint;
BEGIN
  SELECT w.user_id, w.advertiser_id INTO uid, advid FROM portal._who(p_token) w;
  IF advid IS NULL THEN RETURN NULL; END IF;
  SELECT kind INTO k FROM ads.advertiser WHERE id = advid;
  PERFORM set_config('atlas.actor', 'advertiser:' || uid, true);
  IF p_ad IS NULL THEN
    INSERT INTO ads.ad (advertiser_id, kind, slot, headline, body, cta_url, image_url,
                        rera_project_no, rera_agent_no, rera_qr_asset)
    VALUES (advid, k, p_slot, p_headline, nullif(btrim(p_body), ''), p_cta_url,
            nullif(p_image_url, ''),
            CASE WHEN k = 'project' THEN nullif(btrim(p_rera_project_no), '') END,
            CASE WHEN k = 'broker' THEN nullif(btrim(p_rera_agent_no), '') END,
            CASE WHEN k = 'project' THEN nullif(p_rera_qr_asset, '') END)
    RETURNING id INTO new_id;
    RETURN new_id;
  END IF;
  UPDATE ads.ad SET slot = p_slot, headline = p_headline, body = nullif(btrim(p_body), ''),
    cta_url = p_cta_url, image_url = nullif(p_image_url, ''),
    rera_project_no = CASE WHEN k = 'project' THEN nullif(btrim(p_rera_project_no), '') END,
    rera_agent_no = CASE WHEN k = 'broker' THEN nullif(btrim(p_rera_agent_no), '') END,
    rera_qr_asset = CASE WHEN k = 'project' THEN nullif(p_rera_qr_asset, '') END,
    agent_verified_at = NULL, agent_verified_by = NULL, reject_reason = NULL, status = 'draft'
  WHERE id = p_ad AND advertiser_id = advid AND status IN ('draft', 'rejected')
  RETURNING id INTO new_id;
  RETURN new_id;
END $$;

-- draft/rejected -> submitted, after the A3 policy check. NULL = not yours or not submittable.
CREATE FUNCTION portal.ad_submit(p_token text, p_ad bigint) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE uid bigint; advid bigint; a ads.ad%ROWTYPE; bad text[];
BEGIN
  SELECT w.user_id, w.advertiser_id INTO uid, advid FROM portal._who(p_token) w;
  IF advid IS NULL THEN RETURN NULL; END IF;
  SELECT * INTO a FROM ads.ad
  WHERE id = p_ad AND advertiser_id = advid AND status IN ('draft', 'rejected');
  IF NOT FOUND THEN RETURN NULL; END IF;
  bad := ads.policy_violations(a.headline, a.body);
  IF cardinality(bad) > 0 THEN
    RAISE EXCEPTION 'creative policy: %', array_to_string(bad, ', ');
  END IF;
  IF a.kind = 'project' AND a.rera_qr_asset IS NULL THEN
    RAISE EXCEPTION 'creative policy: a project ad needs the GujRERA QR image';
  END IF;
  PERFORM set_config('atlas.actor', 'advertiser:' || uid, true);
  UPDATE ads.ad SET status = 'submitted', reject_reason = NULL WHERE id = p_ad;
  RETURN 'submitted';
END $$;

CREATE FUNCTION portal.policy_check(p_token text, p_headline text, p_body text) RETURNS text[]
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT ads.policy_violations(p_headline, p_body) WHERE EXISTS (SELECT 1 FROM portal._who(p_token))
$$;

CREATE FUNCTION portal.rera_known(p_token text, p_no text) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT ads.is_verified('project', p_no, NULL) WHERE EXISTS (SELECT 1 FROM portal._who(p_token))
$$;

-- The A6 funnel for the session's advertiser: each stage its own count (same sources and rules as
-- ads/reporting.py; tests assert they agree). `forecast_per_day` is NULL until the PAGE has 28 days
-- of measured viewable impressions (spec 12a); it is a page-level aggregate, never another
-- advertiser's data.
CREATE FUNCTION portal.my_funnel(p_token text, p_from date, p_to date)
RETURNS TABLE (placement_id bigint, page_path text, slot text, ad_id bigint, headline text,
               eligible bigint, served bigint, measurable bigint, viewable bigint, opens bigint,
               form_starts bigint, verified_leads bigint, page_first_day date,
               forecast_per_day numeric)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  WITH today AS (SELECT (now() AT TIME ZONE 'Asia/Kolkata')::date AS d),
  pl AS (
    SELECT p.id, p.page_path, p.slot, p.ad_id, a.headline
    FROM portal._who(p_token) w
    JOIN ads.ad a ON a.advertiser_id = w.advertiser_id
    JOIN ads.placement p ON p.ad_id = a.id
    WHERE p.during && daterange(p_from, p_to + 1)),
  rs AS (
    SELECT d.placement_id,
      coalesce(sum(d.n) FILTER (WHERE d.reason IN
        ('served', 'lost_rotation', 'capped', 'paced', 'excluded')), 0) AS eligible,
      coalesce(sum(d.n) FILTER (WHERE d.reason = 'served'), 0) AS served,
      coalesce(sum(d.n) FILTER (WHERE d.reason = 'measurable'), 0) AS measurable
    FROM ads.delivery_daily d
    WHERE d.day BETWEEN p_from AND p_to AND d.placement_id IN (SELECT id FROM pl)
    GROUP BY d.placement_id),
  ev AS (
    SELECT e.placement_id,
      count(*) FILTER (WHERE e.event_type = 'impression') AS viewable,
      count(*) FILTER (WHERE e.event_type = 'open') AS opens,
      count(*) FILTER (WHERE e.event_type = 'form_start') AS form_starts,
      count(*) FILTER (WHERE e.event_type = 'lead_submitted') AS leads
    FROM ads.ad_event e
    WHERE e.minute_bucket >= (p_from::timestamp AT TIME ZONE 'Asia/Kolkata')
      AND e.minute_bucket < ((p_to + 1)::timestamp AT TIME ZONE 'Asia/Kolkata')
      AND e.placement_id IN (SELECT id FROM pl)
    GROUP BY e.placement_id),
  pg AS (
    SELECT e.page_path,
      (min(e.minute_bucket) AT TIME ZONE 'Asia/Kolkata')::date AS first_day,
      count(*) FILTER (WHERE e.minute_bucket >=
        (((SELECT d FROM today) - 27)::timestamp AT TIME ZONE 'Asia/Kolkata')) AS last28
    FROM ads.ad_event e
    WHERE e.event_type = 'impression' AND e.page_path IN (SELECT page_path FROM pl)
    GROUP BY e.page_path)
  SELECT pl.id, pl.page_path, pl.slot, pl.ad_id, pl.headline,
         coalesce(rs.eligible, 0), coalesce(rs.served, 0), coalesce(rs.measurable, 0),
         coalesce(ev.viewable, 0), coalesce(ev.opens, 0), coalesce(ev.form_starts, 0),
         coalesce(ev.leads, 0), pg.first_day,
         CASE WHEN pg.first_day IS NULL OR (SELECT d FROM today) - pg.first_day < 28 THEN NULL
              ELSE round(pg.last28 / 28.0, 1) END
  FROM pl LEFT JOIN rs ON rs.placement_id = pl.id LEFT JOIN ev ON ev.placement_id = pl.id
  LEFT JOIN pg ON pg.page_path = pl.page_path
  ORDER BY pl.page_path, pl.slot, pl.id
$$;

CREATE FUNCTION portal.lead_list(p_token text)
RETURNS TABLE (lead_id bigint, received_at timestamptz, ad_id bigint, headline text,
               page_path text, status text, notes text, follow_up date, updated_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT l.id, l.received_at, l.ad_id, a.headline, p.page_path, l.status, l.notes, l.follow_up,
         l.updated_at
  FROM portal._who(p_token) w
  JOIN portal.lead_crm l ON l.advertiser_id = w.advertiser_id
  LEFT JOIN ads.ad a ON a.id = l.ad_id
  LEFT JOIN ads.placement p ON p.id = l.placement_id
  ORDER BY l.received_at DESC, l.id DESC
$$;

CREATE FUNCTION portal.lead_update(p_token text, p_lead bigint, p_status text, p_notes text,
                                   p_follow_up date) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE uid bigint; advid bigint; prev portal.lead_crm%ROWTYPE;
BEGIN
  SELECT w.user_id, w.advertiser_id INTO uid, advid FROM portal._who(p_token) w;
  IF advid IS NULL THEN RETURN false; END IF;
  SELECT * INTO prev FROM portal.lead_crm WHERE id = p_lead AND advertiser_id = advid FOR UPDATE;
  IF NOT FOUND THEN RETURN false; END IF;
  UPDATE portal.lead_crm SET status = p_status, notes = coalesce(p_notes, ''),
    follow_up = p_follow_up, updated_at = now() WHERE id = p_lead;
  IF prev.status IS DISTINCT FROM p_status OR prev.notes IS DISTINCT FROM coalesce(p_notes, '')
     OR prev.follow_up IS DISTINCT FROM p_follow_up THEN
    INSERT INTO portal.crm_audit (lead_id, user_id, from_status, to_status, detail)
    VALUES (p_lead, uid, prev.status, p_status, jsonb_build_object(
      'notes_changed', prev.notes IS DISTINCT FROM coalesce(p_notes, ''),
      'follow_up_changed', prev.follow_up IS DISTINCT FROM p_follow_up));
  END IF;
  RETURN true;
END $$;

REVOKE ALL ON FUNCTION portal._who(text), portal._key(), portal._totp_step(bytea, text, timestamptz),
  portal.authenticate(text, text, text, text), portal.session_delete(text),
  portal.invite_peek(text), portal.invite_accept(text, text, boolean, text),
  portal.session_info(text), portal.my_placements(text), portal.ad_list(text),
  portal.ad_get(text, bigint),
  portal.ad_save(text, bigint, text, text, text, text, text, text, text, text),
  portal.ad_submit(text, bigint), portal.policy_check(text, text, text),
  portal.rera_known(text, text), portal.my_funnel(text, date, date), portal.lead_list(text),
  portal.lead_update(text, bigint, text, text, date) FROM PUBLIC;
GRANT USAGE ON SCHEMA portal TO atlas_portal;
GRANT EXECUTE ON FUNCTION portal.authenticate(text, text, text, text), portal.session_delete(text),
  portal.invite_peek(text), portal.invite_accept(text, text, boolean, text),
  portal.session_info(text), portal.my_placements(text), portal.ad_list(text),
  portal.ad_get(text, bigint),
  portal.ad_save(text, bigint, text, text, text, text, text, text, text, text),
  portal.ad_submit(text, bigint), portal.policy_check(text, text, text),
  portal.rera_known(text, text), portal.my_funnel(text, date, date), portal.lead_list(text),
  portal.lead_update(text, bigint, text, text, date) TO atlas_portal;

-- ---- admin pilot tools: guaranteed-week booking holds (Plan 4 section 8) ----------------------
-- One row per page x slot x lane x week. The primary key is the atomic arbiter (two buyers, one
-- week: one INSERT wins, the other waits on the key and then sees a live hold). A hold lasts 10
-- minutes and is cleared on expiry, on conversion to a placement, or by release.
CREATE TABLE ads.booking_hold (
  page_path text NOT NULL CHECK (page_path ~ '^[a-z0-9][a-z0-9/_-]{0,199}$'),
  slot text NOT NULL CHECK (slot IN ('strip', 'feature', 'band', 'card1', 'card2')),
  lane smallint NOT NULL CHECK (lane BETWEEN 0 AND 4),
  week_start date NOT NULL CHECK (extract(isodow FROM week_start) = 1),   -- Monday
  holder text NOT NULL CHECK (length(btrim(holder)) > 0),
  expires_at timestamptz NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (page_path, slot, lane, week_start)
);

CREATE FUNCTION ads.take_booking_hold(p_page text, p_slot text, p_lane smallint, p_week date,
                                      p_holder text, p_ttl_s integer DEFAULT 600) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE got boolean;
BEGIN
  DELETE FROM ads.booking_hold
  WHERE page_path = p_page AND slot = p_slot AND lane = p_lane AND week_start = p_week
    AND expires_at <= now();
  INSERT INTO ads.booking_hold (page_path, slot, lane, week_start, holder, expires_at)
  VALUES (p_page, p_slot, p_lane, p_week, p_holder, now() + make_interval(secs => p_ttl_s))
  ON CONFLICT (page_path, slot, lane, week_start)
  DO UPDATE SET expires_at = EXCLUDED.expires_at WHERE ads.booking_hold.holder = EXCLUDED.holder
  RETURNING true INTO got;                       -- someone else's live hold: no row, got stays NULL
  IF got IS NOT TRUE THEN RETURN false; END IF;
  IF EXISTS (SELECT 1 FROM ads.placement
             WHERE page_path = p_page AND slot = p_slot AND lane = p_lane
               AND during && daterange(p_week, p_week + 7)) THEN
    DELETE FROM ads.booking_hold
    WHERE page_path = p_page AND slot = p_slot AND lane = p_lane AND week_start = p_week
      AND holder = p_holder;
    RETURN false;                                -- the week is already sold
  END IF;
  RETURN true;
END $$;

CREATE FUNCTION ads.release_booking_hold(p_page text, p_slot text, p_lane smallint, p_week date,
                                         p_holder text) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  DELETE FROM ads.booking_hold
  WHERE page_path = p_page AND slot = p_slot AND lane = p_lane AND week_start = p_week
    AND holder = p_holder
$$;

-- Book `p_weeks` consecutive guaranteed weeks for an APPROVED ad: take every week's hold (any
-- failure aborts the whole call, so no partial holds or placements remain), create the sponsorship
-- line item and the placement, and clear the holds. A taken week raises exclusion_violation; the
-- placement's own EXCLUDE constraint is the final arbiter against any race.
CREATE FUNCTION ads.book_placement(p_ad bigint, p_page text, p_lane smallint, p_start date,
                                   p_weeks integer, p_holder text) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE a ads.ad%ROWTYPE; camp bigint; li bigint; pid bigint; wk date; end_day date;
BEGIN
  IF p_weeks IS NULL OR p_weeks < 1 OR p_weeks > 26 THEN
    RAISE EXCEPTION 'weeks must be between 1 and 26';
  END IF;
  IF p_start IS NULL OR extract(isodow FROM p_start) <> 1 THEN
    RAISE EXCEPTION 'the start date must be a Monday';
  END IF;
  IF p_page IS NULL OR p_page !~ '^[a-z0-9][a-z0-9/_-]{0,199}$' THEN
    RAISE EXCEPTION 'the page path is not valid';
  END IF;
  SELECT * INTO a FROM ads.ad WHERE id = p_ad;
  IF NOT FOUND THEN RAISE EXCEPTION 'unknown ad %', p_ad; END IF;
  IF a.status <> 'approved' THEN
    RAISE EXCEPTION 'ad % must be approved before it can be booked', p_ad;
  END IF;
  end_day := p_start + 7 * p_weeks;
  FOR i IN 0 .. p_weeks - 1 LOOP
    wk := p_start + 7 * i;
    IF NOT ads.take_booking_hold(p_page, a.slot, p_lane, wk, p_holder) THEN
      RAISE EXCEPTION 'the week starting % on % is already held or booked', wk, p_page
        USING ERRCODE = '23P01';
    END IF;
  END LOOP;
  SELECT id INTO camp FROM ads.campaign
  WHERE advertiser_id = a.advertiser_id AND name = 'Pilot bookings' ORDER BY id LIMIT 1;
  IF camp IS NULL THEN
    INSERT INTO ads.campaign (advertiser_id, name) VALUES (a.advertiser_id, 'Pilot bookings')
    RETURNING id INTO camp;
  END IF;
  INSERT INTO ads.line_item (campaign_id, name, priority, flight)
  VALUES (camp, left(p_page || ' ' || p_start, 120), 'sponsorship', daterange(p_start, end_day))
  RETURNING id INTO li;
  INSERT INTO ads.placement (ad_id, page_path, slot, lane, during, line_item_id)
  VALUES (p_ad, p_page, a.slot, p_lane, daterange(p_start, end_day), li) RETURNING id INTO pid;
  DELETE FROM ads.booking_hold
  WHERE page_path = p_page AND slot = a.slot AND lane = p_lane AND holder = p_holder
    AND week_start >= p_start AND week_start < end_day;
  RETURN pid;
END $$;

REVOKE ALL ON FUNCTION ads.take_booking_hold(text, text, smallint, date, text, integer),
  ads.release_booking_hold(text, text, smallint, date, text),
  ads.book_placement(bigint, text, smallint, date, integer, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ads.take_booking_hold(text, text, smallint, date, text, integer),
  ads.release_booking_hold(text, text, smallint, date, text),
  ads.book_placement(bigint, text, smallint, date, integer, text) TO atlas_admin;
GRANT SELECT ON ads.booking_hold TO atlas_admin;
GRANT INSERT ON ads.audit_log TO atlas_admin;     -- onboarding and approvals are audited
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA ads TO atlas_admin;
