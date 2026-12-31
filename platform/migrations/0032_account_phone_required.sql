-- Nash 2026-11-25 (Codex): every registered profile needs an email AND an OTP-verified phone; only
-- marketing and ad matching are opt-in. 0031 wrongly tied the phone to the `phone_alerts` consent.
-- From here: the phone is the account's own contact data (encrypted, independent of consent);
-- `phone_alerts` gates ONLY SMS/WhatsApp marketing sends; `ad_interest` still gates ad matching.

DROP TRIGGER account_phone_needs_consent ON accounts.account;

-- Marketing SMS is its own outbox kind, so it can be told apart from the OTP and gated.
ALTER TABLE accounts.outbox DROP CONSTRAINT outbox_kind_check;
ALTER TABLE accounts.outbox ADD CONSTRAINT outbox_kind_check
  CHECK (kind IN ('login', 'alerts_confirm', 'weekly', 'phone_otp', 'sms_marketing'));

-- Withdrawing phone_alerts now stops marketing (and drops queued marketing) but KEEPS the phone.
CREATE OR REPLACE FUNCTION accounts.consent_set(p_account bigint, p_purpose text, p_grant boolean,
                                                p_notice text)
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
    IF p_purpose = 'phone_alerts' THEN
      DELETE FROM accounts.outbox
      WHERE account_id = p_account AND kind = 'sms_marketing' AND sent_at IS NULL;
    ELSIF p_purpose = 'ad_interest' THEN DELETE FROM accounts.interest WHERE account_id = p_account;
    ELSIF p_purpose = 'precise_location' THEN PERFORM accounts.precise_clear(p_account);
    END IF;
  END IF;
  RETURN true;
END $$;

-- The only way to queue a marketing SMS: a VERIFIED phone AND an active phone_alerts consent.
-- Returns the outbox id, or NULL when the account may not be messaged.
CREATE FUNCTION accounts.sms_marketing_add(p_account bigint, p_body text) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
DECLARE oid bigint;
BEGIN
  IF NOT accounts.consent_active(p_account, 'phone_alerts') THEN RETURN NULL; END IF;
  INSERT INTO accounts.outbox(account_id, kind, channel, to_enc, subject, body_enc)
  SELECT id, 'sms_marketing', 'sms', phone_enc, 'Realty Atlas', pgp_sym_encrypt(p_body, pii._key())
  FROM accounts.account WHERE id = p_account AND phone_enc IS NOT NULL AND phone_verified_at IS NOT NULL
  RETURNING id INTO oid;
  RETURN oid;
END $$;

-- Delivery re-checks consent, so a withdrawal between queueing and sending still wins.
DROP FUNCTION accounts.outbox_take(int);
CREATE FUNCTION accounts.outbox_take(p_limit int)
RETURNS TABLE(id bigint, to_addr text, subject text, body text, headers jsonb, channel text)
LANGUAGE sql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  SELECT o.id, pgp_sym_decrypt(o.to_enc, pii._key()), o.subject,
         pgp_sym_decrypt(o.body_enc, pii._key()), o.headers, o.channel
  FROM accounts.outbox o
  WHERE o.sent_at IS NULL AND o.body_enc IS NOT NULL AND o.to_enc IS NOT NULL AND o.attempts < 5
    AND (o.kind <> 'sms_marketing' OR accounts.consent_active(o.account_id, 'phone_alerts'))
  ORDER BY o.id LIMIT p_limit FOR UPDATE SKIP LOCKED;
$$;

-- The profile's phone is required, so the public role may no longer delete it (replace it via
-- phone_request; erasure of the whole account removes it).
REVOKE ALL ON FUNCTION accounts.phone_remove(bigint) FROM atlas_public;

REVOKE ALL ON FUNCTION accounts.sms_marketing_add(bigint, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION accounts.outbox_take(int) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION accounts.sms_marketing_add(bigint, text), accounts.outbox_take(int)
  TO atlas_admin;
