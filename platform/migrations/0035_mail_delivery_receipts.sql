-- Email provider (Mailgun, Nash 2026-11-25): provider message id on the outbox, provider-CONFIRMED
-- delivery receipts, email suppression and a replay ledger for the signed webhook.
-- A provider API 200 is only "accepted"; ONLY a signed `delivered` webhook becomes a receipt (Codex).
-- Nothing here stores an email address: receipts hold ids, an event name, a time and a payload hash.

ALTER TABLE accounts.outbox
  ADD COLUMN provider text,
  ADD COLUMN provider_message_id text,
  ADD COLUMN delivery_status text
    CHECK (delivery_status IN ('accepted', 'delivered', 'failed', 'bounced', 'complained'));
CREATE UNIQUE INDEX outbox_provider_message_idx ON accounts.outbox(provider, provider_message_id)
  WHERE provider_message_id IS NOT NULL;

-- Kept past the outbox row (outbox rows are purged after 30 days; the launch check looks back 30).
CREATE TABLE accounts.delivery_receipt (
  id bigserial PRIMARY KEY,
  outbox_id bigint NOT NULL,  -- no FK on purpose: the receipt outlives the outbox row
  channel text NOT NULL CHECK (channel IN ('email', 'sms')),
  kind text NOT NULL,
  provider text NOT NULL,
  provider_message_id text NOT NULL,
  event text NOT NULL CHECK (event = 'delivered'),
  confirmed_at timestamptz NOT NULL,
  raw_event_hash bytea NOT NULL,  -- SHA-256 of the signed event body, never the body
  UNIQUE (provider, provider_message_id, event)
);
CREATE INDEX delivery_receipt_channel_idx ON accounts.delivery_receipt(channel, confirmed_at);

-- Why an account is suppressed, and what each reason blocks (decided 2026-11-25, enforced in outbox_take):
--   unsubscribe  the user left the weekly digest: blocks MARKETING only ('weekly'); transactional mail
--                (login link, alert double-opt-in confirmation, account notices) still sends, or they
--                could never sign in again.
--   complaint    a spam report: blocks marketing AND transactional, EXCEPT a login link ('login'):
--                the user's own explicit request for it is the consent. The complaint also turns
--                alerts off.
--   bounce       a hard (permanent) bounce: blocks EVERYTHING to that address. The address is the
--                account's identity (email_hash is unique), so "until the address changes" means
--                until the person signs up again with a corrected address as a new account.
CREATE TABLE accounts.email_suppression (
  account_id bigint NOT NULL REFERENCES accounts.account(id) ON DELETE CASCADE,
  reason text NOT NULL CHECK (reason IN ('complaint', 'unsubscribe', 'bounce')),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (account_id, reason)
);

-- Webhook tokens already used (replay guard); only the hash, kept 1 hour (> the 5 min window).
CREATE TABLE accounts.webhook_seen (
  token_hash bytea PRIMARY KEY,
  seen_at timestamptz NOT NULL DEFAULT now()
);

REVOKE ALL ON accounts.delivery_receipt, accounts.email_suppression, accounts.webhook_seen
  FROM PUBLIC, atlas_public, atlas_admin;

-- Jobs side: remember what the provider answered for this outbox row (before the body is blanked).
CREATE FUNCTION accounts.outbox_provider(p_id bigint, p_provider text, p_message_id text)
RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  UPDATE accounts.outbox
  SET provider = p_provider,
      provider_message_id = coalesce(provider_message_id, p_message_id),
      delivery_status = coalesce(delivery_status, 'accepted')
  WHERE id = p_id;
$$;

-- API side: claim a webhook token. false = already used (replay).
CREATE FUNCTION accounts.webhook_claim(p_token_hash bytea) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
DECLARE n int;
BEGIN
  DELETE FROM accounts.webhook_seen WHERE seen_at < now() - interval '1 hour';
  INSERT INTO accounts.webhook_seen(token_hash) VALUES (p_token_hash) ON CONFLICT DO NOTHING;
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n = 1;
END $$;

-- API side: apply one VERIFIED, non-test-mode provider event. (`failed` reaches here only when
-- permanent, i.e. a hard bounce; the API drops temporary failures.) Returns 'recorded' or 'ignored'.
-- 'ignored' = not one of our messages (unknown row, other message id, not an email) or a
-- non-actionable event. Only `delivered` writes a receipt.
CREATE FUNCTION accounts.mail_event(p_outbox bigint, p_message_id text, p_event text,
                                    p_at timestamptz, p_hash bytea) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
DECLARE o accounts.outbox%ROWTYPE;
BEGIN
  SELECT * INTO o FROM accounts.outbox WHERE id = p_outbox FOR UPDATE;
  IF NOT FOUND OR o.channel <> 'email' THEN RETURN 'ignored'; END IF;
  IF o.provider_message_id IS NOT NULL AND o.provider_message_id <> p_message_id THEN
    RETURN 'ignored';
  END IF;
  IF p_event NOT IN ('delivered', 'failed', 'bounced', 'complained', 'unsubscribed') THEN
    RETURN 'ignored';
  END IF;
  IF o.provider_message_id IS NULL THEN  -- the event beat the worker's commit
    UPDATE accounts.outbox SET provider = 'mailgun', provider_message_id = p_message_id
    WHERE id = o.id;
  END IF;
  IF p_event = 'delivered' THEN
    INSERT INTO accounts.delivery_receipt(outbox_id, channel, kind, provider, provider_message_id,
                                          event, confirmed_at, raw_event_hash)
    VALUES (o.id, 'email', o.kind, 'mailgun', p_message_id, 'delivered', p_at, p_hash)
    ON CONFLICT DO NOTHING;
    UPDATE accounts.outbox SET delivery_status = 'delivered'
    WHERE id = o.id AND coalesce(delivery_status, 'accepted') = 'accepted';
  ELSIF p_event IN ('failed', 'bounced', 'complained') THEN
    UPDATE accounts.outbox SET delivery_status = p_event
    WHERE id = o.id AND coalesce(delivery_status, 'accepted') IN ('accepted', 'failed');
    IF o.account_id IS NOT NULL THEN
      INSERT INTO accounts.email_suppression(account_id, reason)
      VALUES (o.account_id, CASE WHEN p_event = 'complained' THEN 'complaint' ELSE 'bounce' END)
      ON CONFLICT DO NOTHING;
      IF p_event = 'complained' THEN PERFORM accounts.unsubscribe(o.account_id); END IF;
    END IF;
  ELSE  -- unsubscribed
    IF o.account_id IS NOT NULL THEN
      INSERT INTO accounts.email_suppression(account_id, reason)
      VALUES (o.account_id, 'unsubscribe') ON CONFLICT DO NOTHING;
      PERFORM accounts.unsubscribe(o.account_id);
    END IF;
  END IF;
  RETURN 'recorded';
END $$;

-- Delivery applies the suppression reasons above to email (and keeps the 0032 marketing-SMS consent re-check).
DROP FUNCTION accounts.outbox_take(int);
CREATE FUNCTION accounts.outbox_take(p_limit int)
RETURNS TABLE(id bigint, to_addr text, subject text, body text, headers jsonb, channel text)
LANGUAGE sql SECURITY DEFINER SET search_path = accounts, public, pg_catalog AS $$
  SELECT o.id, pgp_sym_decrypt(o.to_enc, pii._key()), o.subject,
         pgp_sym_decrypt(o.body_enc, pii._key()), o.headers, o.channel
  FROM accounts.outbox o
  WHERE o.sent_at IS NULL AND o.body_enc IS NOT NULL AND o.to_enc IS NOT NULL AND o.attempts < 5
    AND (o.kind <> 'sms_marketing' OR accounts.consent_active(o.account_id, 'phone_alerts'))
    AND (o.channel <> 'email' OR NOT EXISTS (
      SELECT 1 FROM accounts.email_suppression s
      WHERE s.account_id = o.account_id
        AND (s.reason = 'bounce'
             OR (s.reason = 'unsubscribe' AND o.kind = 'weekly')
             OR (s.reason = 'complaint' AND o.kind <> 'login'))))
  ORDER BY o.id LIMIT p_limit FOR UPDATE SKIP LOCKED;
$$;

REVOKE ALL ON FUNCTION accounts.outbox_take(int), accounts.outbox_provider(bigint, text, text),
  accounts.webhook_claim(bytea), accounts.mail_event(bigint, text, text, timestamptz, bytea)
  FROM PUBLIC;
GRANT EXECUTE ON FUNCTION accounts.outbox_take(int), accounts.outbox_provider(bigint, text, text)
  TO atlas_admin;
GRANT EXECUTE ON FUNCTION accounts.webhook_claim(bytea),
  accounts.mail_event(bigint, text, text, timestamptz, bytea) TO atlas_public;
