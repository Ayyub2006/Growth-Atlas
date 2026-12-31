-- Console advertiser invite (P0-2), 2026-12-10. The invite link works inside the console and binds a signed-in MEMBER to an advertiser, so the old portal's
-- emailed token / password setup is not needed and cli_bind_advertiser (server-only) is no longer the only way in.
-- Safety rules (all inside the database):
--   * an invite exists only because a live admin with a fresh step-up issued it (members.admin_issue_advertiser_invite, audited in admin_write_log);
--   * only the SHA-256 of the one-time token is stored; the token is shown to the admin once, in the issuing response;
--   * it expires after 7 days, works once, and is bound to the email the admin typed: only the member who signed up with that address can accept it
--     (compared as the same keyed hash the member table uses; the address itself is never stored here);
--   * accepting needs a live session of a plain `member` (admins and existing advertisers are refused), and every refusal gives the same answer
--     ('invalid') so a wrong token, a wrong account, an expired or used invite cannot be told apart;
--   * a member is bound to ONE advertiser (members.member.advertiser_id, 0069); other sessions of that member are ended.

CREATE TABLE members.advertiser_invite (
  token_hash bytea PRIMARY KEY CHECK (length(token_hash) = 32),
  advertiser_id bigint NOT NULL REFERENCES ads.advertiser(id),
  email_hash bytea NOT NULL,
  created_by bigint NOT NULL REFERENCES members.member(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  used_at timestamptz,
  used_by bigint REFERENCES members.member(id)
);
CREATE INDEX advertiser_invite_adv_idx ON members.advertiser_invite(advertiser_id);
REVOKE ALL ON TABLE members.advertiser_invite FROM PUBLIC;

CREATE FUNCTION members.admin_issue_advertiser_invite(p_hash bytea, p_advertiser bigint, p_email text, p_token_hash bytea) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE actor bigint := members._admin(p_hash);
BEGIN
  IF actor IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF p_token_hash IS NULL OR length(p_token_hash) <> 32 OR btrim(coalesce(p_email, '')) = '' THEN RAISE EXCEPTION 'bad invite' USING ERRCODE = '22023'; END IF;
  IF NOT EXISTS (SELECT 1 FROM ads.advertiser WHERE id = p_advertiser AND status = 'active' AND killed_at IS NULL) THEN RETURN false; END IF;
  -- one live invite per advertiser and address: issuing a new one ends the old
  UPDATE members.advertiser_invite SET expires_at = now()
   WHERE advertiser_id = p_advertiser AND used_at IS NULL AND expires_at > now()
     AND email_hash = hmac(pii._norm('email', p_email), pii._key(), 'sha256');
  INSERT INTO members.advertiser_invite(token_hash, advertiser_id, email_hash, created_by, expires_at)
  VALUES (p_token_hash, p_advertiser, hmac(pii._norm('email', p_email), pii._key(), 'sha256'), actor, now() + interval '7 days');
  PERFORM members._admin_log(actor, 'POST /admin/pilot/advertisers/invite', 'advertiser:' || p_advertiser, '{}'::jsonb);
  RETURN true;
END $$;

-- 'ok' | 'invalid' | 'not_member'. 'not_member' is only for a signed-in admin or advertiser (they know their own role); everything else is 'invalid'.
CREATE FUNCTION members.accept_advertiser_invite(p_hash bytea, p_token_hash bytea) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE mid bigint; mrole text; mhash bytea; inv members.advertiser_invite%ROWTYPE;
BEGIN
  SELECT m.id, m.role, m.email_hash INTO mid, mrole, mhash
    FROM members.session s JOIN members.member m ON m.id = s.member_id
   WHERE s.token_hash = p_hash AND s.expires_at > now() AND m.status = 'active';
  IF mid IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF mrole <> 'member' THEN RETURN 'not_member'; END IF;
  IF p_token_hash IS NULL OR length(p_token_hash) <> 32 THEN RETURN 'invalid'; END IF;
  SELECT * INTO inv FROM members.advertiser_invite WHERE token_hash = p_token_hash FOR UPDATE;
  IF NOT FOUND OR inv.used_at IS NOT NULL OR inv.expires_at <= now() OR inv.email_hash IS DISTINCT FROM mhash THEN RETURN 'invalid'; END IF;
  IF NOT EXISTS (SELECT 1 FROM ads.advertiser WHERE id = inv.advertiser_id AND status = 'active' AND killed_at IS NULL) THEN RETURN 'invalid'; END IF;
  UPDATE members.member SET role = 'advertiser', advertiser_id = inv.advertiser_id WHERE id = mid AND role = 'member';
  UPDATE members.advertiser_invite SET used_at = now(), used_by = mid WHERE token_hash = p_token_hash;
  DELETE FROM members.session WHERE member_id = mid AND token_hash <> p_hash;
  INSERT INTO members.audit(actor, action, target, detail) VALUES (mid, 'accept_advertiser_invite', mid, jsonb_build_object('advertiser_id', inv.advertiser_id));
  RETURN 'ok';
END $$;

REVOKE ALL ON FUNCTION members.admin_issue_advertiser_invite(bytea, bigint, text, bytea), members.accept_advertiser_invite(bytea, bytea) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION members.admin_issue_advertiser_invite(bytea, bigint, text, bytea), members.accept_advertiser_invite(bytea, bytea) TO atlas_public;
