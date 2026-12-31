-- Members (2026-12-01): sign up and sign in on growthatlas.in with an email and a password; an admin role with an authenticator-code step-up.
-- Google sign-in is provisioned (members.identity) but not wired: a Google-only member has pw_hash NULL.
-- The address is PII: pgcrypto ciphertext + keyed HMAC for lookup (the vault key pattern, atlas.pii_key set per transaction, never stored).
-- Passwords: argon2id hashes made by the API process; the database never sees a password. atlas_public gets EXECUTE on SECURITY DEFINER
-- functions only and no table access at all. Admin functions re-check the caller's role, the live session and the recent authenticator step-up
-- INSIDE the database, so a bug in the API cannot turn a member into an admin.
CREATE SCHEMA members;
REVOKE ALL ON SCHEMA members FROM PUBLIC;
GRANT USAGE ON SCHEMA members TO atlas_public, atlas_admin;

CREATE TABLE members.member (
  id bigserial PRIMARY KEY,
  email_enc bytea NOT NULL,
  email_hash bytea NOT NULL UNIQUE,                 -- HMAC-SHA256(lower(btrim(address)), key)
  display_name text CHECK (display_name IS NULL OR char_length(display_name) BETWEEN 1 AND 80),
  pw_hash text,                                     -- argon2id; NULL = no password (Google-only, later)
  role text NOT NULL DEFAULT 'member' CHECK (role IN ('member', 'admin')),
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
  created_at timestamptz NOT NULL DEFAULT now(),
  last_login_at timestamptz,
  totp_secret_enc bytea,                            -- authenticator secret (hex), encrypted; after enrolment it never leaves the database: codes are checked here
  totp_confirmed_at timestamptz,                    -- set once a first valid code was entered
  totp_enrol_until timestamptz,                     -- enrolment is possible only inside a window the SERVER opens (CLI promotion, or an admin promoting someone)
  totp_enrol_session bytea,                         -- the one session that started enrolment (it may restart it; no other session may overwrite)
  totp_last_step bigint                             -- last accepted 30-second step: a code is never accepted twice
);

-- Provision for Google sign-in: one row per external identity; nothing writes it yet.
CREATE TABLE members.identity (
  provider text NOT NULL CHECK (provider IN ('google')),
  subject text NOT NULL CHECK (char_length(subject) BETWEEN 1 AND 255),
  member_id bigint NOT NULL REFERENCES members.member(id) ON DELETE CASCADE,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (provider, subject)
);

CREATE TABLE members.session (
  token_hash bytea PRIMARY KEY,                     -- SHA-256 of a 256-bit random token; the token itself is never stored
  member_id bigint NOT NULL REFERENCES members.member(id) ON DELETE CASCADE,
  created_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  last_seen_at timestamptz NOT NULL DEFAULT now(),
  ip_hash bytea,
  mfa_at timestamptz                                -- last valid authenticator code on THIS session (admin step-up)
);
CREATE INDEX members_session_member_idx ON members.session(member_id);

-- Rate-limit ledger: keyed hashes only, never an address or an IP.
CREATE TABLE members.attempt (
  id bigserial PRIMARY KEY,
  kind text NOT NULL CHECK (kind IN ('login_email', 'login_ip', 'register_ip', 'totp')),
  key_hash bytea NOT NULL,
  at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX members_attempt_idx ON members.attempt(kind, key_hash, at);

-- Who did what to whom (member ids only; no address, no secret).
CREATE TABLE members.audit (
  id bigserial PRIMARY KEY,
  at timestamptz NOT NULL DEFAULT now(),
  actor bigint,
  action text NOT NULL,
  target bigint,
  detail jsonb
);

REVOKE ALL ON ALL TABLES IN SCHEMA members FROM PUBLIC;

-- cheap pre-check the API runs BEFORE it spends 64 MiB hashing a password: false when this IP already signed up too often
CREATE FUNCTION members.register_allowed(p_ip_hash bytea) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
  SELECT p_ip_hash IS NULL OR (SELECT count(*) FROM members.attempt WHERE kind = 'register_ip' AND key_hash = p_ip_hash AND at > now() - interval '1 hour') < 8;
$$;

-- ── sign up: 'ok' | 'exists' | 'limited_ip'. On 'ok' the member and a session exist.
CREATE FUNCTION members.register(p_email text, p_name text, p_pw_hash text, p_ip_hash bytea, p_session_hash bytea, p_ttl interval)
RETURNS TABLE(result text, member_id bigint) LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE
  norm text := pii._norm('email', p_email);
  h bytea := hmac(pii._norm('email', p_email), pii._key(), 'sha256');
  n int; mid bigint;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(encode(h, 'hex'), 11));
  DELETE FROM members.attempt WHERE at < now() - interval '3 hours';
  IF p_ip_hash IS NOT NULL THEN
    SELECT count(*) INTO n FROM members.attempt WHERE kind = 'register_ip' AND key_hash = p_ip_hash AND at > now() - interval '1 hour';
    IF n >= 8 THEN RETURN QUERY SELECT 'limited_ip'::text, NULL::bigint; RETURN; END IF;
    INSERT INTO members.attempt(kind, key_hash) VALUES ('register_ip', p_ip_hash);
  END IF;
  IF EXISTS (SELECT 1 FROM members.member WHERE email_hash = h) THEN
    RETURN QUERY SELECT 'exists'::text, NULL::bigint; RETURN;
  END IF;
  INSERT INTO members.member(email_enc, email_hash, display_name, pw_hash)
  VALUES (pgp_sym_encrypt(norm, pii._key()), h, nullif(btrim(p_name), ''), p_pw_hash) RETURNING id INTO mid;
  INSERT INTO members.session(token_hash, member_id, expires_at, ip_hash) VALUES (p_session_hash, mid, now() + p_ttl, p_ip_hash);
  UPDATE members.member SET last_login_at = now() WHERE id = mid;
  INSERT INTO members.audit(actor, action, target) VALUES (mid, 'register', mid);
  RETURN QUERY SELECT 'ok'::text, mid;
END $$;

-- ── sign in, step 1: what the API needs to check the password. 'ok' | 'none' | 'locked' | 'limited_ip' | 'disabled'.
-- A wrong password is recorded by login_failed(); five failures for one address or thirty from one IP in 15 minutes lock it.
CREATE FUNCTION members.credentials(p_email text, p_ip_hash bytea)
RETURNS TABLE(result text, member_id bigint, pw_hash text) LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE
  h bytea := hmac(pii._norm('email', p_email), pii._key(), 'sha256');
  n int; m members.member%ROWTYPE;
BEGIN
  -- one guess at a time per address: the lock is held until the API's transaction ends, i.e. through the password check and login_failed(),
  -- so parallel guesses cannot all slip under the five-failure limit
  PERFORM pg_advisory_xact_lock(hashtextextended(encode(h, 'hex'), 13));
  IF p_ip_hash IS NOT NULL THEN
    SELECT count(*) INTO n FROM members.attempt WHERE kind = 'login_ip' AND key_hash = p_ip_hash AND at > now() - interval '15 minutes';
    IF n >= 30 THEN RETURN QUERY SELECT 'limited_ip'::text, NULL::bigint, NULL::text; RETURN; END IF;
  END IF;
  SELECT count(*) INTO n FROM members.attempt WHERE kind = 'login_email' AND key_hash = h AND at > now() - interval '15 minutes';
  IF n >= 5 THEN RETURN QUERY SELECT 'locked'::text, NULL::bigint, NULL::text; RETURN; END IF;
  SELECT * INTO m FROM members.member WHERE email_hash = h;
  IF NOT FOUND OR m.pw_hash IS NULL THEN RETURN QUERY SELECT 'none'::text, NULL::bigint, NULL::text; RETURN; END IF;
  IF m.status <> 'active' THEN RETURN QUERY SELECT 'disabled'::text, NULL::bigint, NULL::text; RETURN; END IF;
  RETURN QUERY SELECT 'ok'::text, m.id, m.pw_hash;
END $$;

CREATE FUNCTION members.login_failed(p_email text, p_ip_hash bytea) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
BEGIN
  INSERT INTO members.attempt(kind, key_hash) VALUES ('login_email', hmac(pii._norm('email', p_email), pii._key(), 'sha256'));
  IF p_ip_hash IS NOT NULL THEN INSERT INTO members.attempt(kind, key_hash) VALUES ('login_ip', p_ip_hash); END IF;
END $$;

-- ── sign in, step 2: the password matched. An admin session is shorter (8 hours) than a member's (30 days).
CREATE FUNCTION members.login_ok(p_member bigint, p_email text, p_session_hash bytea, p_ip_hash bytea, p_ttl interval, p_admin_ttl interval)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE r text;
BEGIN
  SELECT role INTO r FROM members.member WHERE id = p_member AND status = 'active';
  IF r IS NULL THEN RAISE EXCEPTION 'member not active'; END IF;
  INSERT INTO members.session(token_hash, member_id, expires_at, ip_hash)
  VALUES (p_session_hash, p_member, now() + CASE WHEN r = 'admin' THEN p_admin_ttl ELSE p_ttl END, p_ip_hash);
  UPDATE members.member SET last_login_at = now() WHERE id = p_member;
  DELETE FROM members.attempt WHERE kind = 'login_email' AND key_hash = hmac(pii._norm('email', p_email), pii._key(), 'sha256');
  DELETE FROM members.session WHERE member_id = p_member AND expires_at < now();
  INSERT INTO members.audit(actor, action, target) VALUES (p_member, 'login', p_member);
END $$;

-- ── who is this session? Returns no row for an unknown, expired or disabled one.
CREATE FUNCTION members.session_member(p_hash bytea)
RETURNS TABLE(member_id bigint, email text, display_name text, role text, mfa_fresh boolean, totp_confirmed boolean, has_password boolean, enrol_open boolean)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
BEGIN
  UPDATE members.session SET last_seen_at = now() WHERE token_hash = p_hash AND expires_at > now();
  RETURN QUERY
  SELECT m.id, pgp_sym_decrypt(m.email_enc, pii._key()), m.display_name, m.role,
         coalesce(s.mfa_at > now() - interval '30 minutes', false), m.totp_confirmed_at IS NOT NULL, m.pw_hash IS NOT NULL,
         m.totp_confirmed_at IS NULL AND coalesce(m.totp_enrol_until > now(), false)
  FROM members.session s JOIN members.member m ON m.id = s.member_id
  WHERE s.token_hash = p_hash AND s.expires_at > now() AND m.status = 'active';
END $$;

CREATE FUNCTION members.logout(p_hash bytea) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
  DELETE FROM members.session WHERE token_hash = p_hash;
$$;

-- ── password change: the API verified the old password; this sets the new hash and ends every other session.
CREATE FUNCTION members.set_password(p_hash bytea, p_pw_hash text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE mid bigint;
BEGIN
  SELECT member_id INTO mid FROM members.session WHERE token_hash = p_hash AND expires_at > now();
  IF mid IS NULL THEN RETURN false; END IF;
  UPDATE members.member SET pw_hash = p_pw_hash WHERE id = mid AND status = 'active';
  DELETE FROM members.session WHERE member_id = mid AND token_hash <> p_hash;
  INSERT INTO members.audit(actor, action, target) VALUES (mid, 'password_change', mid);
  RETURN true;
END $$;

-- ── the caller's own password hash (for the old-password check); only for the session's own member
CREATE FUNCTION members.own_pw_hash(p_hash bytea) RETURNS text
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
  SELECT m.pw_hash FROM members.session s JOIN members.member m ON m.id = s.member_id
  WHERE s.token_hash = p_hash AND s.expires_at > now() AND m.status = 'active';
$$;

-- ── authenticator step-up (admins). RFC 6238 (HMAC-SHA1, 30 s step, 6 digits) is computed HERE, so the secret never leaves the database after enrolment.
-- Enrolment is possible only inside a window the SERVER opens (cli_set_role or an admin promoting someone: 2 hours), only until a code is confirmed,
-- and only the session that started it may restart it: a stolen password alone cannot attach an attacker's authenticator to an admin.
CREATE FUNCTION members._totp(p_key bytea, p_step bigint) RETURNS text LANGUAGE plpgsql IMMUTABLE SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE h bytea; o int; n bigint;
BEGIN
  h := hmac(int8send(p_step), p_key, 'sha1');
  o := get_byte(h, 19) & 15;
  n := ((get_byte(h, o) & 127)::bigint << 24) | (get_byte(h, o + 1)::bigint << 16) | (get_byte(h, o + 2)::bigint << 8) | get_byte(h, o + 3)::bigint;
  RETURN lpad((n % 1000000)::text, 6, '0');
END $$;

CREATE FUNCTION members.totp_begin(p_hash bytea, p_secret_hex text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE mid bigint;
BEGIN
  IF p_secret_hex !~ '^[0-9a-f]{20,64}$' THEN RETURN false; END IF;
  SELECT m.id INTO mid FROM members.session s JOIN members.member m ON m.id = s.member_id
  WHERE s.token_hash = p_hash AND s.expires_at > now() AND m.status = 'active' AND m.role = 'admin' AND m.totp_confirmed_at IS NULL
    AND m.totp_enrol_until > now() AND (m.totp_enrol_session IS NULL OR m.totp_enrol_session = p_hash)
  FOR UPDATE OF m;
  IF mid IS NULL THEN RETURN false; END IF;
  UPDATE members.member SET totp_secret_enc = pgp_sym_encrypt(p_secret_hex, pii._key()), totp_enrol_session = p_hash WHERE id = mid;
  RETURN true;
END $$;

-- 'ok' | 'bad' | 'limited' | 'none'. Five wrong codes in 15 minutes block that member; one code works once; the lock keeps parallel guesses honest.
CREATE FUNCTION members.totp_verify(p_hash bytea, p_code text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE mid bigint; k bytea; last_step bigint; cur bigint := floor(extract(epoch FROM now()) / 30)::bigint; st bigint; n int;
BEGIN
  SELECT m.id INTO mid FROM members.session s JOIN members.member m ON m.id = s.member_id
  WHERE s.token_hash = p_hash AND s.expires_at > now() AND m.status = 'active' AND m.role = 'admin' AND m.totp_secret_enc IS NOT NULL;
  IF mid IS NULL THEN RETURN 'none'; END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended(mid::text, 17));
  SELECT decode(pgp_sym_decrypt(totp_secret_enc, pii._key()), 'hex'), totp_last_step INTO k, last_step FROM members.member WHERE id = mid;
  SELECT count(*) INTO n FROM members.attempt WHERE kind = 'totp' AND key_hash = int8send(mid) AND at > now() - interval '15 minutes';
  IF n >= 5 THEN RETURN 'limited'; END IF;
  FOR st IN cur - 1 .. cur + 1 LOOP
    IF p_code ~ '^[0-9]{6}$' AND members._totp(k, st) = p_code AND st > coalesce(last_step, -1) THEN
      UPDATE members.member SET totp_last_step = st, totp_confirmed_at = coalesce(totp_confirmed_at, now()), totp_enrol_until = NULL, totp_enrol_session = NULL WHERE id = mid;
      UPDATE members.session SET mfa_at = now() WHERE token_hash = p_hash;
      DELETE FROM members.attempt WHERE kind = 'totp' AND key_hash = int8send(mid);
      INSERT INTO members.audit(actor, action, target) VALUES (mid, 'admin_step_up', mid);
      RETURN 'ok';
    END IF;
  END LOOP;
  INSERT INTO members.attempt(kind, key_hash) VALUES ('totp', int8send(mid));
  RETURN 'bad';
END $$;

-- ── admin functions: each re-checks, in the database, that the session is live, its member is an active admin and the step-up is under 30 minutes old.
CREATE FUNCTION members._admin(p_hash bytea) RETURNS bigint
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
  SELECT m.id FROM members.session s JOIN members.member m ON m.id = s.member_id
  WHERE s.token_hash = p_hash AND s.expires_at > now() AND s.mfa_at > now() - interval '30 minutes' AND m.status = 'active' AND m.role = 'admin';
$$;
REVOKE ALL ON FUNCTION members._admin(bytea) FROM PUBLIC;

CREATE FUNCTION members.admin_list(p_hash bytea)
RETURNS TABLE(id bigint, email text, display_name text, role text, status text, created_at timestamptz, last_login_at timestamptz, totp_confirmed boolean)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN QUERY SELECT m.id, pgp_sym_decrypt(m.email_enc, pii._key()), m.display_name, m.role, m.status, m.created_at, m.last_login_at,
                      m.totp_confirmed_at IS NOT NULL
               FROM members.member m ORDER BY m.created_at DESC, m.id DESC LIMIT 500;
END $$;

-- role: member | admin. Nobody changes their own role and the last active admin cannot be demoted (the admin rows are locked, so two admins cannot demote each other at once).
-- Promoting opens a 2-hour authenticator enrolment window for that person; demoting clears every authenticator trace.
CREATE FUNCTION members.admin_set_role(p_hash bytea, p_target bigint, p_role text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE actor bigint := members._admin(p_hash);
BEGIN
  IF actor IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF p_role NOT IN ('member', 'admin') OR p_target = actor THEN RETURN false; END IF;
  PERFORM 1 FROM members.member WHERE role = 'admin' AND status = 'active' ORDER BY id FOR UPDATE;
  IF p_role = 'member' AND (SELECT count(*) FROM members.member WHERE role = 'admin' AND status = 'active') <= 1 THEN RETURN false; END IF;
  UPDATE members.member SET role = p_role, totp_secret_enc = NULL, totp_confirmed_at = NULL, totp_last_step = NULL, totp_enrol_session = NULL,
         totp_enrol_until = CASE WHEN p_role = 'admin' THEN now() + interval '2 hours' END
   WHERE id = p_target AND status = 'active';
  IF NOT FOUND THEN RETURN false; END IF;
  DELETE FROM members.session WHERE member_id = p_target;  -- a changed role signs the member out everywhere
  INSERT INTO members.audit(actor, action, target, detail) VALUES (actor, 'set_role', p_target, jsonb_build_object('role', p_role));
  RETURN true;
END $$;

CREATE FUNCTION members.admin_set_status(p_hash bytea, p_target bigint, p_status text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE actor bigint := members._admin(p_hash);
BEGIN
  IF actor IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF p_status NOT IN ('active', 'disabled') OR p_target = actor THEN RETURN false; END IF;
  PERFORM 1 FROM members.member WHERE role = 'admin' AND status = 'active' ORDER BY id FOR UPDATE;
  IF p_status = 'disabled' AND EXISTS (SELECT 1 FROM members.member WHERE id = p_target AND role = 'admin' AND status = 'active')
     AND (SELECT count(*) FROM members.member WHERE role = 'admin' AND status = 'active') <= 1 THEN RETURN false; END IF;
  UPDATE members.member SET status = p_status WHERE id = p_target;
  IF NOT FOUND THEN RETURN false; END IF;
  IF p_status = 'disabled' THEN DELETE FROM members.session WHERE member_id = p_target; END IF;
  INSERT INTO members.audit(actor, action, target, detail) VALUES (actor, 'set_status', p_target, jsonb_build_object('status', p_status));
  RETURN true;
END $$;

CREATE FUNCTION members.admin_audit(p_hash bytea, p_limit int)
RETURNS TABLE(at timestamptz, actor bigint, action text, target bigint, detail jsonb)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN QUERY SELECT a.at, a.actor, a.action, a.target, a.detail FROM members.audit a ORDER BY a.id DESC LIMIT least(greatest(p_limit, 1), 200);
END $$;

-- ── the one way to make the first admin: run on the server by whoever owns the database (CLI `member-set-role`). NOT granted to atlas_public.
CREATE FUNCTION members.cli_set_role(p_email text, p_role text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE mid bigint;
BEGIN
  IF p_role NOT IN ('member', 'admin') THEN RETURN false; END IF;
  UPDATE members.member SET role = p_role, totp_secret_enc = NULL, totp_confirmed_at = NULL, totp_last_step = NULL, totp_enrol_session = NULL,
         totp_enrol_until = CASE WHEN p_role = 'admin' THEN now() + interval '2 hours' END
   WHERE email_hash = hmac(pii._norm('email', p_email), pii._key(), 'sha256') AND status = 'active' RETURNING id INTO mid;
  IF mid IS NULL THEN RETURN false; END IF;
  DELETE FROM members.session WHERE member_id = mid;
  INSERT INTO members.audit(actor, action, target, detail) VALUES (NULL, 'cli_set_role', mid, jsonb_build_object('role', p_role));
  RETURN true;
END $$;

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA members FROM PUBLIC;
GRANT EXECUTE ON FUNCTION members.register_allowed(bytea), members.register(text, text, text, bytea, bytea, interval), members.credentials(text, bytea),
  members.login_failed(text, bytea), members.login_ok(bigint, text, bytea, bytea, interval, interval), members.session_member(bytea), members.logout(bytea),
  members.set_password(bytea, text), members.own_pw_hash(bytea), members.totp_begin(bytea, text), members.totp_verify(bytea, text),
  members.admin_list(bytea), members.admin_set_role(bytea, bigint, text), members.admin_set_status(bytea, bigint, text), members.admin_audit(bytea, int) TO atlas_public;
