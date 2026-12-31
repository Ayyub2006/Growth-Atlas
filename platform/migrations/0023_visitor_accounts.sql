-- Plan 3 Task 7: visitor accounts (email magic link, no passwords), saved areas, weekly teaser alerts.
-- The address is PII (DATA_CONTRACT "Personal data"): stored only as pgcrypto ciphertext plus a keyed
-- HMAC for lookup, under the vault's key pattern (session setting atlas.pii_key, never stored).
-- atlas_public gets EXECUTE on SECURITY DEFINER functions and no table access at all.
CREATE SCHEMA accounts;
REVOKE ALL ON SCHEMA accounts FROM PUBLIC;
GRANT USAGE ON SCHEMA accounts TO atlas_public, atlas_admin;

CREATE TABLE accounts.account (
  id bigserial PRIMARY KEY,
  email_enc bytea NOT NULL,
  email_hash bytea NOT NULL UNIQUE,  -- HMAC-SHA256(normalised address, key)
  created_at timestamptz NOT NULL DEFAULT now(),
  verified_at timestamptz,
  alerts_state text NOT NULL DEFAULT 'off' CHECK (alerts_state IN ('off', 'pending', 'on')),
  alerts_changed_at timestamptz
);

-- Magic-link and alert-confirmation tokens: only the SHA-256 of the token is stored.
CREATE TABLE accounts.token (
  token_hash bytea PRIMARY KEY,
  account_id bigint NOT NULL REFERENCES accounts.account(id) ON DELETE CASCADE,
  purpose text NOT NULL CHECK (purpose IN ('login', 'alerts_confirm')),
  created_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  used_at timestamptz
);

CREATE TABLE accounts.session (
  token_hash bytea PRIMARY KEY,
  account_id bigint NOT NULL REFERENCES accounts.account(id) ON DELETE CASCADE,
  created_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL
);
CREATE INDEX session_account_idx ON accounts.session(account_id);

CREATE TABLE accounts.saved_area (
  account_id bigint NOT NULL REFERENCES accounts.account(id) ON DELETE CASCADE,
  area_id bigint NOT NULL REFERENCES public.area(id) ON DELETE CASCADE,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (account_id, area_id)
);

-- Rate-limit ledger: keyed hashes of the address / client IP, never the values.
CREATE TABLE accounts.login_attempt (
  id bigserial PRIMARY KEY,
  kind text NOT NULL CHECK (kind IN ('email', 'ip')),
  key_hash bytea NOT NULL,
  at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX login_attempt_idx ON accounts.login_attempt(kind, key_hash, at);

-- Items already told to an account, so a weekly teaser never repeats itself.
CREATE TABLE accounts.digest_item (
  account_id bigint NOT NULL REFERENCES accounts.account(id) ON DELETE CASCADE,
  kind text NOT NULL,
  ref text NOT NULL,
  PRIMARY KEY (account_id, kind, ref)
);

-- Outbox: address and body are ciphertext; both are blanked once sent (the body holds links).
CREATE TABLE accounts.outbox (
  id bigserial PRIMARY KEY,
  account_id bigint REFERENCES accounts.account(id) ON DELETE CASCADE,
  kind text NOT NULL CHECK (kind IN ('login', 'alerts_confirm', 'weekly')),
  to_enc bytea,
  subject text NOT NULL,
  body_enc bytea,
  headers jsonb,  -- extra mail headers (RFC 8058 List-Unsubscribe); a signed URL, never PII
  created_at timestamptz NOT NULL DEFAULT now(),
  sent_at timestamptz,
  attempts int NOT NULL DEFAULT 0,
  last_error text
);
CREATE INDEX outbox_pending_idx ON accounts.outbox(id) WHERE sent_at IS NULL;

-- Non-PII receipt of an erasure: ids and counts only.
CREATE TABLE accounts.erasure_receipt (
  id bigserial PRIMARY KEY,
  account_id bigint NOT NULL,
  erased_at timestamptz NOT NULL DEFAULT now(),
  saved_areas int NOT NULL,
  alerts_were_on boolean NOT NULL
);

REVOKE ALL ON ALL TABLES IN SCHEMA accounts FROM PUBLIC;

-- Backstop for the 3-area cap (the function takes a row lock first; this holds against any writer).
CREATE FUNCTION accounts._saved_area_cap() RETURNS trigger LANGUAGE plpgsql
SET search_path = accounts, pg_catalog AS $$
BEGIN
  IF (SELECT count(*) FROM accounts.saved_area WHERE account_id = NEW.account_id) >= 3 THEN
    RAISE EXCEPTION 'saved_area_limit' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER saved_area_cap BEFORE INSERT ON accounts.saved_area
  FOR EACH ROW EXECUTE FUNCTION accounts._saved_area_cap();

-- Returns 'sent' | 'limited_email' | 'limited_ip'. A known and an unknown address do identical work.
CREATE FUNCTION accounts.request_login(p_email text, p_ip_hash bytea, p_token_hash bytea,
                                       p_subject text, p_body text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
DECLARE
  norm text := pii._norm('email', p_email);
  h bytea := hmac(pii._norm('email', p_email), pii._key(), 'sha256');
  aid bigint; n int;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(encode(h, 'hex'), 7));
  DELETE FROM accounts.login_attempt WHERE at < now() - interval '2 hours';
  IF p_ip_hash IS NOT NULL THEN
    SELECT count(*) INTO n FROM accounts.login_attempt
      WHERE kind = 'ip' AND key_hash = p_ip_hash AND at > now() - interval '1 hour';
    IF n >= 20 THEN RETURN 'limited_ip'; END IF;
  END IF;
  SELECT count(*) INTO n FROM accounts.login_attempt
    WHERE kind = 'email' AND key_hash = h AND at > now() - interval '1 hour';
  IF n >= 5 THEN RETURN 'limited_email'; END IF;
  INSERT INTO accounts.login_attempt(kind, key_hash) VALUES ('email', h);
  IF p_ip_hash IS NOT NULL THEN
    INSERT INTO accounts.login_attempt(kind, key_hash) VALUES ('ip', p_ip_hash);
  END IF;

  INSERT INTO accounts.account(email_enc, email_hash)
  VALUES (pgp_sym_encrypt(norm, pii._key()), h) ON CONFLICT (email_hash) DO NOTHING;
  SELECT id INTO aid FROM accounts.account WHERE email_hash = h;
  INSERT INTO accounts.token(token_hash, account_id, purpose, expires_at)
  VALUES (p_token_hash, aid, 'login', now() + interval '15 minutes');
  INSERT INTO accounts.outbox(account_id, kind, to_enc, subject, body_enc)
  SELECT id, 'login', email_enc, p_subject, pgp_sym_encrypt(p_body, pii._key())
  FROM accounts.account WHERE id = aid;
  RETURN 'sent';
END $$;

-- Single use, atomic: the UPDATE only matches an unused, unexpired token. Returns the account id.
CREATE FUNCTION accounts.verify_login(p_token_hash bytea, p_session_hash bytea)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
DECLARE aid bigint;
BEGIN
  UPDATE accounts.token SET used_at = now()
  WHERE token_hash = p_token_hash AND purpose = 'login' AND used_at IS NULL AND expires_at > now()
  RETURNING account_id INTO aid;
  IF aid IS NULL THEN RETURN NULL; END IF;
  UPDATE accounts.account SET verified_at = coalesce(verified_at, now()) WHERE id = aid;
  INSERT INTO accounts.session(token_hash, account_id, expires_at)
  VALUES (p_session_hash, aid, now() + interval '30 days');
  RETURN aid;
END $$;

-- Rotation on use: the presented session is cut to a 60 s grace (parallel requests carrying the old
-- cookie still succeed) and a fresh 30-day one is issued. Returns the account id or NULL.
CREATE FUNCTION accounts.use_session(p_hash bytea, p_new_hash bytea)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
DECLARE aid bigint;
BEGIN
  UPDATE accounts.session SET expires_at = least(expires_at, now() + interval '60 seconds')
  WHERE token_hash = p_hash AND expires_at > now() RETURNING account_id INTO aid;
  IF aid IS NULL THEN RETURN NULL; END IF;
  INSERT INTO accounts.session(token_hash, account_id, expires_at)
  VALUES (p_new_hash, aid, now() + interval '30 days');
  RETURN aid;
END $$;

CREATE FUNCTION accounts.account_info(p_account bigint) RETURNS text
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  SELECT alerts_state FROM accounts.account WHERE id = p_account;
$$;

-- Areas are addressed by page path 'state/city/locality' (the page_state path without the slash).
CREATE FUNCTION accounts._area_path(p_area bigint) RETURNS text
LANGUAGE sql STABLE SET search_path = accounts, public, pg_catalog AS $$
  SELECT coalesce(slugify(s.name), 'india') || '/' || slugify(c.name) || '/' || slugify(l.name)
  FROM public.area l JOIN public.area c ON c.id = l.parent_id AND c.level = 'city'
  LEFT JOIN public.area s ON s.id = c.parent_id
  WHERE l.id = p_area AND l.level = 'locality';
$$;

-- 'ok' | 'limit' | 'unknown_area' | 'no_account'
CREATE FUNCTION accounts.save_area(p_account bigint, p_path text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
DECLARE aid bigint;
BEGIN
  SELECT l.id INTO aid FROM public.area l
    JOIN public.area c ON c.id = l.parent_id AND c.level = 'city'
    LEFT JOIN public.area s ON s.id = c.parent_id
  WHERE l.level = 'locality'
    AND coalesce(slugify(s.name), 'india') || '/' || slugify(c.name) || '/' || slugify(l.name) = p_path
  ORDER BY l.id LIMIT 1;
  IF aid IS NULL THEN RETURN 'unknown_area'; END IF;
  PERFORM 1 FROM accounts.account WHERE id = p_account FOR UPDATE;
  IF NOT FOUND THEN RETURN 'no_account'; END IF;
  IF EXISTS (SELECT 1 FROM accounts.saved_area WHERE account_id = p_account AND area_id = aid) THEN
    RETURN 'ok';
  END IF;
  IF (SELECT count(*) FROM accounts.saved_area WHERE account_id = p_account) >= 3 THEN
    RETURN 'limit';
  END IF;
  INSERT INTO accounts.saved_area(account_id, area_id) VALUES (p_account, aid);
  RETURN 'ok';
END $$;

CREATE FUNCTION accounts.unsave_area(p_account bigint, p_path text) RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  WITH gone AS (
    DELETE FROM accounts.saved_area sa
    WHERE sa.account_id = p_account AND accounts._area_path(sa.area_id) = p_path RETURNING 1)
  SELECT EXISTS (SELECT 1 FROM gone);
$$;

CREATE FUNCTION accounts.saved_paths(p_account bigint) RETURNS SETOF text
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  SELECT p FROM (SELECT accounts._area_path(area_id) AS p FROM accounts.saved_area
                 WHERE account_id = p_account) x WHERE p IS NOT NULL ORDER BY p;
$$;

-- Double opt-in, step 1: 'sent' | 'already_on' | 'recent' (a confirmation went out < 10 min ago).
CREATE FUNCTION accounts.alerts_request(p_account bigint, p_token_hash bytea,
                                        p_subject text, p_body text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
DECLARE st text;
BEGIN
  SELECT alerts_state INTO st FROM accounts.account WHERE id = p_account FOR UPDATE;
  IF st IS NULL THEN RETURN 'no_account'; END IF;
  IF st = 'on' THEN RETURN 'already_on'; END IF;
  IF EXISTS (SELECT 1 FROM accounts.token WHERE account_id = p_account
             AND purpose = 'alerts_confirm' AND used_at IS NULL AND expires_at > now()
             AND created_at > now() - interval '10 minutes') THEN
    RETURN 'recent';
  END IF;
  UPDATE accounts.account SET alerts_state = 'pending', alerts_changed_at = now()
  WHERE id = p_account;
  INSERT INTO accounts.token(token_hash, account_id, purpose, expires_at)
  VALUES (p_token_hash, p_account, 'alerts_confirm', now() + interval '2 days');
  INSERT INTO accounts.outbox(account_id, kind, to_enc, subject, body_enc)
  SELECT id, 'alerts_confirm', email_enc, p_subject, pgp_sym_encrypt(p_body, pii._key())
  FROM accounts.account WHERE id = p_account;
  RETURN 'sent';
END $$;

-- Step 2, from the emailed link (no login needed: holding the token proves the mailbox).
CREATE FUNCTION accounts.alerts_confirm(p_token_hash bytea) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
DECLARE aid bigint;
BEGIN
  UPDATE accounts.token SET used_at = now()
  WHERE token_hash = p_token_hash AND purpose = 'alerts_confirm' AND used_at IS NULL
    AND expires_at > now() RETURNING account_id INTO aid;
  IF aid IS NULL THEN RETURN NULL; END IF;
  UPDATE accounts.account SET alerts_state = 'on', alerts_changed_at = now() WHERE id = aid;
  RETURN aid;
END $$;

CREATE FUNCTION accounts.unsubscribe(p_account bigint) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  UPDATE accounts.account SET alerts_state = 'off', alerts_changed_at = now() WHERE id = p_account;
  DELETE FROM accounts.token WHERE account_id = p_account AND purpose = 'alerts_confirm';
$$;

-- Erase the account, its sessions, tokens, saved areas and queued mail; keep a non-PII receipt.
CREATE FUNCTION accounts.erase(p_account bigint) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
DECLARE st text; n int;
BEGIN
  SELECT alerts_state INTO st FROM accounts.account WHERE id = p_account FOR UPDATE;
  IF st IS NULL THEN RETURN false; END IF;
  SELECT count(*) INTO n FROM accounts.saved_area WHERE account_id = p_account;
  INSERT INTO accounts.erasure_receipt(account_id, saved_areas, alerts_were_on)
  VALUES (p_account, n, st = 'on');
  DELETE FROM accounts.account WHERE id = p_account;  -- cascades to everything else
  RETURN true;
END $$;

-- ---- jobs side (atlas_admin): weekly teaser inputs, outbox delivery, housekeeping ---------------

CREATE FUNCTION accounts.digest_accounts() RETURNS SETOF bigint
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  SELECT id FROM accounts.account WHERE alerts_state = 'on' ORDER BY id;
$$;

-- Headline inputs from the `published` views for one opted-in account's saved areas: pages whose
-- stored numbers changed (page_lastmod) and projects first seen since opt-in. Names and paths only.
CREATE FUNCTION accounts.weekly_changes(p_account bigint)
RETURNS TABLE(kind text, path text, area_name text, title text, ref text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  WITH a AS (SELECT id, coalesce(alerts_changed_at, created_at)::date AS since
             FROM accounts.account WHERE id = p_account AND alerts_state = 'on'),
  sv AS (SELECT sa.area_id, l.name AS lname, c.name AS cname, accounts._area_path(sa.area_id) AS path
         FROM accounts.saved_area sa JOIN public.area l ON l.id = sa.area_id
         JOIN public.area c ON c.id = l.parent_id WHERE sa.account_id = p_account),
  found AS (
    SELECT 'page'::text AS kind, sv.path, sv.lname AS area_name, NULL::text AS title,
           sv.path || '@' || pl.lastmod::text AS ref
    FROM sv JOIN a ON true JOIN published.page_lastmod pl ON pl.path = '/' || sv.path
    WHERE pl.lastmod::date >= a.since
    UNION ALL
    SELECT 'project', sv.path, sv.lname, pp.name, pp.entity_id::text
    FROM sv JOIN a ON true
    JOIN published.project_public pp
      ON pp.locality_slug = slugify(sv.lname) AND pp.city = sv.cname
    JOIN public.entity e ON e.id = pp.entity_id
    WHERE e.first_seen >= a.since)
  SELECT f.kind, f.path, f.area_name, f.title, f.ref FROM found f
  WHERE NOT EXISTS (SELECT 1 FROM accounts.digest_item d
                    WHERE d.account_id = p_account AND d.kind = f.kind AND d.ref = f.ref)
  ORDER BY f.path, f.kind, f.ref;
$$;

CREATE FUNCTION accounts.digest_mark(p_account bigint, p_kind text, p_ref text) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  INSERT INTO accounts.digest_item(account_id, kind, ref) VALUES (p_account, p_kind, p_ref)
  ON CONFLICT DO NOTHING;
$$;

-- Queue a message for an account; the address is copied as ciphertext, never decrypted here.
CREATE FUNCTION accounts.outbox_add(p_account bigint, p_kind text, p_subject text, p_body text,
                                    p_headers jsonb DEFAULT NULL)
RETURNS bigint LANGUAGE sql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  INSERT INTO accounts.outbox(account_id, kind, to_enc, subject, body_enc, headers)
  SELECT id, p_kind, email_enc, p_subject, pgp_sym_encrypt(p_body, pii._key()), p_headers
  FROM accounts.account WHERE id = p_account RETURNING id;
$$;

CREATE FUNCTION accounts.outbox_take(p_limit int)
RETURNS TABLE(id bigint, to_addr text, subject text, body text, headers jsonb)
LANGUAGE sql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  SELECT o.id, pgp_sym_decrypt(o.to_enc, pii._key()), o.subject,
         pgp_sym_decrypt(o.body_enc, pii._key()), o.headers
  FROM accounts.outbox o
  WHERE o.sent_at IS NULL AND o.body_enc IS NOT NULL AND o.to_enc IS NOT NULL AND o.attempts < 5
  ORDER BY o.id LIMIT p_limit FOR UPDATE SKIP LOCKED;
$$;

CREATE FUNCTION accounts.outbox_done(p_id bigint) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  UPDATE accounts.outbox SET sent_at = now(), body_enc = NULL, to_enc = NULL WHERE id = p_id;
$$;

CREATE FUNCTION accounts.outbox_fail(p_id bigint, p_error text) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  UPDATE accounts.outbox SET attempts = attempts + 1, last_error = left(p_error, 64)
  WHERE id = p_id;
$$;

CREATE FUNCTION accounts.purge_stale() RETURNS int
LANGUAGE plpgsql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
DECLARE n int := 0; k int;
BEGIN
  DELETE FROM accounts.token WHERE expires_at < now() - interval '1 day';
  DELETE FROM accounts.session WHERE expires_at < now();
  DELETE FROM accounts.login_attempt WHERE at < now() - interval '2 hours';
  DELETE FROM accounts.outbox WHERE sent_at < now() - interval '30 days';
  -- an address that never completed a login within 7 days is dropped (PII minimisation)
  DELETE FROM accounts.account WHERE verified_at IS NULL AND created_at < now() - interval '7 days';
  GET DIAGNOSTICS k = ROW_COUNT; n := n + k;
  RETURN n;
END $$;

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA accounts FROM PUBLIC;
GRANT EXECUTE ON FUNCTION
  accounts.request_login(text, bytea, bytea, text, text), accounts.verify_login(bytea, bytea),
  accounts.use_session(bytea, bytea), accounts.account_info(bigint),
  accounts.save_area(bigint, text), accounts.unsave_area(bigint, text),
  accounts.saved_paths(bigint), accounts.alerts_request(bigint, bytea, text, text),
  accounts.alerts_confirm(bytea), accounts.unsubscribe(bigint), accounts.erase(bigint)
  TO atlas_public;
GRANT EXECUTE ON FUNCTION
  accounts.digest_accounts(), accounts.weekly_changes(bigint),
  accounts.digest_mark(bigint, text, text), accounts.outbox_add(bigint, text, text, text, jsonb),
  accounts.outbox_take(int), accounts.outbox_done(bigint), accounts.outbox_fail(bigint, text),
  accounts.purge_stale()
  TO atlas_admin;
