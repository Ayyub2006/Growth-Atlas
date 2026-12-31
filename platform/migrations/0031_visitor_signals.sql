-- Plan 3 Task 7b: consented phone (OTP), coarse + precise location, decaying interest profile,
-- consent ledger, audience signal. DPDP frame: nothing personal is stored or used without its own,
-- separate, recorded consent; the database itself refuses (triggers), not only the API.
-- Purposes: phone_alerts (a), ad_interest (b), precise_location.

-- ---- consent ledger (append-only; deleted only with the account) -------------------------------
CREATE TABLE accounts.consent_event (
  id bigserial PRIMARY KEY,
  account_id bigint NOT NULL REFERENCES accounts.account(id) ON DELETE CASCADE,
  purpose text NOT NULL CHECK (purpose IN ('phone_alerts', 'ad_interest', 'precise_location')),
  action text NOT NULL CHECK (action IN ('grant', 'withdraw')),
  notice_version text NOT NULL,
  at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX consent_event_idx ON accounts.consent_event(account_id, purpose, id);

CREATE FUNCTION accounts._ledger_append_only() RETURNS trigger LANGUAGE plpgsql
SET search_path = accounts, pg_catalog AS $$
BEGIN RAISE EXCEPTION 'consent ledger is append-only'; END $$;
CREATE TRIGGER consent_event_no_update BEFORE UPDATE ON accounts.consent_event
  FOR EACH ROW EXECUTE FUNCTION accounts._ledger_append_only();

CREATE FUNCTION accounts.consent_active(p_account bigint, p_purpose text) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = accounts, pg_catalog AS $$
  SELECT coalesce((SELECT action = 'grant' FROM accounts.consent_event
                   WHERE account_id = p_account AND purpose = p_purpose
                   ORDER BY id DESC LIMIT 1), false);
$$;

-- ---- phone ---------------------------------------------------------------------------------
ALTER TABLE accounts.account
  ADD COLUMN phone_enc bytea,
  ADD COLUMN phone_hash bytea,  -- keyed HMAC of the E.164 number
  ADD COLUMN phone_verified_at timestamptz;

CREATE FUNCTION accounts._need_consent() RETURNS trigger LANGUAGE plpgsql
SET search_path = accounts, pg_catalog AS $$
DECLARE purpose text := TG_ARGV[0];
BEGIN
  IF accounts.consent_active(
       (to_jsonb(NEW) ->> CASE WHEN TG_TABLE_NAME = 'account' THEN 'id' ELSE 'account_id' END)::bigint,
       purpose) THEN
    RETURN NEW;
  END IF;
  RAISE EXCEPTION 'consent_required: %', purpose;
END $$;
CREATE TRIGGER account_phone_needs_consent BEFORE INSERT OR UPDATE OF phone_enc ON accounts.account
  FOR EACH ROW WHEN (NEW.phone_enc IS NOT NULL)
  EXECUTE FUNCTION accounts._need_consent('phone_alerts');

CREATE TABLE accounts.phone_otp (
  id bigserial PRIMARY KEY,
  account_id bigint NOT NULL REFERENCES accounts.account(id) ON DELETE CASCADE,
  code_hash bytea NOT NULL,  -- keyed HMAC: a 6-digit code must not be recoverable from a dump
  created_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  attempts int NOT NULL DEFAULT 0,
  used_at timestamptz
);
CREATE INDEX phone_otp_idx ON accounts.phone_otp(account_id, created_at);

-- Outbox gains a channel (email | sms) and the OTP kind; delivery still goes through a transport.
ALTER TABLE accounts.outbox ADD COLUMN channel text NOT NULL DEFAULT 'email'
  CHECK (channel IN ('email', 'sms'));
ALTER TABLE accounts.outbox DROP CONSTRAINT outbox_kind_check;
ALTER TABLE accounts.outbox ADD CONSTRAINT outbox_kind_check
  CHECK (kind IN ('login', 'alerts_confirm', 'weekly', 'phone_otp'));

DROP FUNCTION accounts.outbox_take(int);
CREATE FUNCTION accounts.outbox_take(p_limit int)
RETURNS TABLE(id bigint, to_addr text, subject text, body text, headers jsonb, channel text)
LANGUAGE sql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  SELECT o.id, pgp_sym_decrypt(o.to_enc, pii._key()), o.subject,
         pgp_sym_decrypt(o.body_enc, pii._key()), o.headers, o.channel
  FROM accounts.outbox o
  WHERE o.sent_at IS NULL AND o.body_enc IS NOT NULL AND o.to_enc IS NOT NULL AND o.attempts < 5
  ORDER BY o.id LIMIT p_limit FOR UPDATE SKIP LOCKED;
$$;
REVOKE ALL ON FUNCTION accounts.outbox_take(int) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION accounts.outbox_take(int) TO atlas_admin;

-- ---- location ------------------------------------------------------------------------------
-- Coarse place from the login IP (city/state only). Precise is opt-in and stored at 2 decimals
-- (about 1.1 km): the column type itself rounds, so a raw reading cannot be kept.
CREATE TABLE accounts.location (
  account_id bigint PRIMARY KEY REFERENCES accounts.account(id) ON DELETE CASCADE,
  city text, state text, country text,
  coarse_at timestamptz,
  precise_lat numeric(5, 2) CHECK (precise_lat BETWEEN -90 AND 90),
  precise_lon numeric(5, 2) CHECK (precise_lon BETWEEN -180 AND 180),
  precise_at timestamptz,
  CHECK ((precise_lat IS NULL) = (precise_lon IS NULL))
);
CREATE TRIGGER location_precise_needs_consent BEFORE INSERT OR UPDATE OF precise_lat, precise_lon
  ON accounts.location FOR EACH ROW WHEN (NEW.precise_lat IS NOT NULL)
  EXECUTE FUNCTION accounts._need_consent('precise_location');

-- Raw login IP: ciphertext, for security review only, purged after 30 days.
CREATE TABLE accounts.login_ip (
  id bigserial PRIMARY KEY,
  account_id bigint NOT NULL REFERENCES accounts.account(id) ON DELETE CASCADE,
  ip_enc bytea NOT NULL,
  at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX login_ip_at_idx ON accounts.login_ip(at);

-- ---- interest profile (decaying score, 90-day half-life) -----------------------------------
CREATE TABLE accounts.interest (
  account_id bigint NOT NULL REFERENCES accounts.account(id) ON DELETE CASCADE,
  kind text NOT NULL CHECK (kind IN ('area', 'ptype', 'budget')),
  key text NOT NULL CHECK (length(key) <= 120),
  score double precision NOT NULL CHECK (score >= 0),
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (account_id, kind, key)
);
CREATE TRIGGER interest_needs_consent BEFORE INSERT OR UPDATE ON accounts.interest
  FOR EACH ROW EXECUTE FUNCTION accounts._need_consent('ad_interest');

-- Non-PII receipt grows with what was held.
ALTER TABLE accounts.erasure_receipt
  ADD COLUMN had_phone boolean NOT NULL DEFAULT false,
  ADD COLUMN had_location boolean NOT NULL DEFAULT false,
  ADD COLUMN had_profile boolean NOT NULL DEFAULT false,
  ADD COLUMN consent_events int NOT NULL DEFAULT 0;

REVOKE ALL ON ALL TABLES IN SCHEMA accounts FROM PUBLIC;

-- ---- functions -----------------------------------------------------------------------------

-- Grant or withdraw one purpose; only a change is written (idempotent). Withdrawal also deletes
-- what the purpose collected, in the same transaction.
CREATE FUNCTION accounts.consent_set(p_account bigint, p_purpose text, p_grant boolean, p_notice text)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
DECLARE active boolean;
BEGIN
  PERFORM 1 FROM accounts.account WHERE id = p_account FOR UPDATE;
  IF NOT FOUND THEN RETURN false; END IF;
  active := accounts.consent_active(p_account, p_purpose);
  IF active = p_grant THEN RETURN true; END IF;
  INSERT INTO accounts.consent_event(account_id, purpose, action, notice_version)
  VALUES (p_account, p_purpose, CASE WHEN p_grant THEN 'grant' ELSE 'withdraw' END, p_notice);
  IF NOT p_grant THEN
    IF p_purpose = 'phone_alerts' THEN PERFORM accounts.phone_remove(p_account);
    ELSIF p_purpose = 'ad_interest' THEN DELETE FROM accounts.interest WHERE account_id = p_account;
    ELSIF p_purpose = 'precise_location' THEN PERFORM accounts.precise_clear(p_account);
    END IF;
  END IF;
  RETURN true;
END $$;

CREATE FUNCTION accounts.consent_state(p_account bigint)
RETURNS TABLE(purpose text, granted boolean)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  SELECT p, accounts.consent_active(p_account, p)
  FROM unnest(ARRAY['phone_alerts', 'ad_interest', 'precise_location']) p;
$$;

CREATE FUNCTION accounts.consent_history(p_account bigint)
RETURNS TABLE(purpose text, action text, notice_version text, at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  SELECT purpose, action, notice_version, at FROM accounts.consent_event
  WHERE account_id = p_account ORDER BY id;
$$;

-- 'sent' | 'limited' (3 codes an hour) | 'no_account'. The number is stored encrypted; the code
-- only as a keyed hash; the SMS body is ciphertext in the outbox until delivered.
CREATE FUNCTION accounts.phone_request(p_account bigint, p_phone text, p_code_hash bytea, p_body text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
DECLARE n int; cur bytea; h bytea := hmac(p_phone, pii._key(), 'sha256');
BEGIN
  SELECT phone_hash INTO cur FROM accounts.account WHERE id = p_account FOR UPDATE;
  IF NOT FOUND THEN RETURN 'no_account'; END IF;
  SELECT count(*) INTO n FROM accounts.phone_otp
    WHERE account_id = p_account AND created_at > now() - interval '1 hour';
  IF n >= 3 THEN RETURN 'limited'; END IF;
  UPDATE accounts.account SET
    phone_enc = pgp_sym_encrypt(p_phone, pii._key()), phone_hash = h,
    phone_verified_at = CASE WHEN cur IS NOT DISTINCT FROM h THEN phone_verified_at END
  WHERE id = p_account;
  INSERT INTO accounts.phone_otp(account_id, code_hash, expires_at)
  VALUES (p_account, p_code_hash, now() + interval '10 minutes');
  INSERT INTO accounts.outbox(account_id, kind, channel, to_enc, subject, body_enc)
  SELECT id, 'phone_otp', 'sms', phone_enc, 'Realty Atlas code', pgp_sym_encrypt(p_body, pii._key())
  FROM accounts.account WHERE id = p_account;
  RETURN 'sent';
END $$;

-- 'ok' | 'bad' | 'expired' | 'locked'. Failed tries are counted (the caller commits them).
CREATE FUNCTION accounts.phone_verify(p_account bigint, p_code_hash bytea)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
DECLARE o accounts.phone_otp%ROWTYPE;
BEGIN
  SELECT * INTO o FROM accounts.phone_otp
    WHERE account_id = p_account AND used_at IS NULL ORDER BY id DESC LIMIT 1 FOR UPDATE;
  IF NOT FOUND THEN RETURN 'bad'; END IF;
  IF o.expires_at <= now() THEN RETURN 'expired'; END IF;
  IF o.attempts >= 5 THEN RETURN 'locked'; END IF;
  UPDATE accounts.phone_otp SET attempts = attempts + 1 WHERE id = o.id;
  IF o.code_hash <> p_code_hash THEN RETURN 'bad'; END IF;
  UPDATE accounts.phone_otp SET used_at = now() WHERE id = o.id;
  UPDATE accounts.account SET phone_verified_at = now() WHERE id = p_account;
  RETURN 'ok';
END $$;

CREATE FUNCTION accounts.phone_remove(p_account bigint) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
BEGIN
  UPDATE accounts.account SET phone_enc = NULL, phone_hash = NULL, phone_verified_at = NULL
  WHERE id = p_account;
  DELETE FROM accounts.phone_otp WHERE account_id = p_account;
  DELETE FROM accounts.outbox WHERE account_id = p_account AND channel = 'sms' AND sent_at IS NULL;
END $$;

-- Last four digits only, for "Your data".
CREATE FUNCTION accounts.phone_tail(p_account bigint) RETURNS TABLE(tail text, verified boolean)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  SELECT right(pgp_sym_decrypt(phone_enc, pii._key()), 4), phone_verified_at IS NOT NULL
  FROM accounts.account
  WHERE id = p_account AND phone_enc IS NOT NULL;
$$;

CREATE FUNCTION accounts.record_login(p_account bigint, p_ip text, p_city text, p_state text,
                                      p_country text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
BEGIN
  IF p_ip IS NOT NULL THEN
    INSERT INTO accounts.login_ip(account_id, ip_enc) VALUES (p_account, pgp_sym_encrypt(p_ip, pii._key()));
  END IF;
  IF p_city IS NOT NULL OR p_state IS NOT NULL THEN
    INSERT INTO accounts.location(account_id, city, state, country, coarse_at)
    VALUES (p_account, p_city, p_state, p_country, now())
    ON CONFLICT (account_id) DO UPDATE
      SET city = EXCLUDED.city, state = EXCLUDED.state, country = EXCLUDED.country,
          coarse_at = EXCLUDED.coarse_at;
  END IF;
END $$;

CREATE FUNCTION accounts.precise_set(p_account bigint, p_lat numeric, p_lon numeric) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  INSERT INTO accounts.location(account_id, precise_lat, precise_lon, precise_at)
  VALUES (p_account, round(p_lat, 2), round(p_lon, 2), now())
  ON CONFLICT (account_id) DO UPDATE
    SET precise_lat = EXCLUDED.precise_lat, precise_lon = EXCLUDED.precise_lon,
        precise_at = EXCLUDED.precise_at;
$$;

CREATE FUNCTION accounts.precise_clear(p_account bigint) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  UPDATE accounts.location SET precise_lat = NULL, precise_lon = NULL, precise_at = NULL
  WHERE account_id = p_account;
$$;

CREATE FUNCTION accounts.location_info(p_account bigint)
RETURNS TABLE(city text, state text, precise_lat numeric, precise_lon numeric)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  SELECT city, state, precise_lat, precise_lon FROM accounts.location WHERE account_id = p_account;
$$;

-- Adds to the decayed score: score' = score * 0.5^(days/90) + weight. False when not consented.
CREATE FUNCTION accounts.interest_bump(p_account bigint, p_kind text, p_key text, p_weight double precision)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
BEGIN
  IF NOT accounts.consent_active(p_account, 'ad_interest') THEN RETURN false; END IF;
  INSERT INTO accounts.interest(account_id, kind, key, score) VALUES (p_account, p_kind, p_key, p_weight)
  ON CONFLICT (account_id, kind, key) DO UPDATE
    SET score = accounts.interest.score
                * power(0.5, extract(epoch FROM now() - accounts.interest.updated_at) / 86400.0 / 90.0)
                + p_weight,
        updated_at = now();
  RETURN true;
END $$;

CREATE FUNCTION accounts.interest_scores(p_account bigint)
RETURNS TABLE(kind text, key text, score double precision)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  SELECT kind, key, round((score * power(0.5, extract(epoch FROM now() - updated_at) / 86400.0 / 90.0))::numeric, 4)::double precision AS s
  FROM accounts.interest WHERE account_id = p_account
    AND score * power(0.5, extract(epoch FROM now() - updated_at) / 86400.0 / 90.0) >= 0.01
  ORDER BY s DESC, kind, key;
$$;

CREATE FUNCTION accounts.interest_reset(p_account bigint) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  DELETE FROM accounts.interest WHERE account_id = p_account;
$$;

-- The ad delivery hook: what an advertiser may be matched on, never who. NULL unless the session
-- is live AND consent (b) is currently active, so a withdrawal applies on the very next call.
-- Read-only: it neither rotates nor extends the session.
CREATE FUNCTION accounts.audience_for_session(p_hash bytea) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
DECLARE aid bigint; areas jsonb; ptypes jsonb; loc record;
BEGIN
  SELECT account_id INTO aid FROM accounts.session WHERE token_hash = p_hash AND expires_at > now();
  IF aid IS NULL OR NOT accounts.consent_active(aid, 'ad_interest') THEN RETURN NULL; END IF;
  SELECT coalesce(jsonb_agg(path ORDER BY score DESC, path), '[]') INTO areas FROM (
    SELECT path, max(score) AS score FROM (
      SELECT key AS path, score FROM accounts.interest_scores(aid) WHERE kind = 'area'
      UNION ALL
      SELECT accounts._area_path(area_id), 0 FROM accounts.saved_area WHERE account_id = aid
    ) u WHERE path IS NOT NULL GROUP BY path ORDER BY max(score) DESC, path LIMIT 8) t;
  SELECT coalesce(jsonb_agg(key ORDER BY score DESC, key), '[]') INTO ptypes FROM (
    SELECT key, score FROM accounts.interest_scores(aid) WHERE kind = 'ptype' LIMIT 3) t;
  SELECT city, state INTO loc FROM accounts.location WHERE account_id = aid;
  RETURN jsonb_build_object('areas', areas, 'ptypes', ptypes, 'city', loc.city, 'state', loc.state);
END $$;

-- Erasure now also reports what was held (flags and counts only).
CREATE OR REPLACE FUNCTION accounts.erase(p_account bigint) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
DECLARE st text; n int; ph boolean; lo boolean; pr boolean; ce int;
BEGIN
  SELECT alerts_state, phone_enc IS NOT NULL INTO st, ph FROM accounts.account
  WHERE id = p_account FOR UPDATE;
  IF st IS NULL THEN RETURN false; END IF;
  SELECT count(*) INTO n FROM accounts.saved_area WHERE account_id = p_account;
  SELECT EXISTS (SELECT 1 FROM accounts.location WHERE account_id = p_account)
      OR EXISTS (SELECT 1 FROM accounts.login_ip WHERE account_id = p_account) INTO lo;
  SELECT EXISTS (SELECT 1 FROM accounts.interest WHERE account_id = p_account) INTO pr;
  SELECT count(*) INTO ce FROM accounts.consent_event WHERE account_id = p_account;
  INSERT INTO accounts.erasure_receipt(account_id, saved_areas, alerts_were_on, had_phone,
                                       had_location, had_profile, consent_events)
  VALUES (p_account, n, st = 'on', ph, lo, pr, ce);
  DELETE FROM accounts.account WHERE id = p_account;  -- cascades to every table above
  RETURN true;
END $$;

-- Housekeeping now also drops raw login IPs after 30 days and stale OTPs.
CREATE OR REPLACE FUNCTION accounts.purge_stale() RETURNS int
LANGUAGE plpgsql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
DECLARE n int := 0; k int;
BEGIN
  DELETE FROM accounts.token WHERE expires_at < now() - interval '1 day';
  DELETE FROM accounts.session WHERE expires_at < now();
  DELETE FROM accounts.login_attempt WHERE at < now() - interval '2 hours';
  DELETE FROM accounts.outbox WHERE sent_at < now() - interval '30 days';
  DELETE FROM accounts.login_ip WHERE at < now() - interval '30 days';
  DELETE FROM accounts.phone_otp WHERE expires_at < now() - interval '1 day';
  DELETE FROM accounts.account WHERE verified_at IS NULL AND created_at < now() - interval '7 days';
  GET DIAGNOSTICS k = ROW_COUNT; n := n + k;
  RETURN n;
END $$;

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA accounts FROM PUBLIC;
GRANT EXECUTE ON FUNCTION
  accounts.consent_set(bigint, text, boolean, text), accounts.consent_state(bigint),
  accounts.consent_active(bigint, text),
  accounts.consent_history(bigint), accounts.phone_request(bigint, text, bytea, text),
  accounts.phone_verify(bigint, bytea), accounts.phone_remove(bigint), accounts.phone_tail(bigint),
  accounts.record_login(bigint, text, text, text, text), accounts.precise_set(bigint, numeric, numeric),
  accounts.precise_clear(bigint), accounts.location_info(bigint),
  accounts.interest_bump(bigint, text, text, double precision), accounts.interest_scores(bigint),
  accounts.interest_reset(bigint), accounts.audience_for_session(bytea), accounts.erase(bigint)
  TO atlas_public;
GRANT EXECUTE ON FUNCTION accounts.purge_stale() TO atlas_admin;
GRANT EXECUTE ON FUNCTION accounts.outbox_take(int) TO atlas_admin;
