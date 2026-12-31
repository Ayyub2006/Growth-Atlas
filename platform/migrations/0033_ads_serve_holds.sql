-- LOCK ORDER (shared with ads.renew_hold, see 0034): (1) the ads.line_item_served counter row,
-- (2) the session frequency advisory lock, (3) the ads.serve_hold row; never back up the list.
--
-- Codex: a GET must not burn a hard cap, and a beacon must belong to a real view. Bots/prefetch/bursts never reach a reservation (the API
-- filters them); a view takes a short-lived HOLD (2 min). The hard impression cap is enforced where
-- the impression is COUNTED: a viewable beacon commits (counter +1, hold released), and a hold that
-- never sees a beacon simply expires and frees its unit. Frequency caps count committed views plus
-- live holds (provisional). line_item_served.served / session_served.n are now COMMITTED counts.

ALTER TABLE ads.delivery_daily DROP CONSTRAINT delivery_daily_reason_check;
ALTER TABLE ads.delivery_daily ADD CONSTRAINT delivery_daily_reason_check CHECK (reason IN
  ('served', 'not_eligible:targeting', 'capped', 'paced', 'excluded', 'killed', 'fallback_house',
   'lost_rotation', 'measurable', 'reserved', 'bot', 'throttled'));

CREATE TABLE ads.serve_hold (
  id text PRIMARY KEY DEFAULT encode(gen_random_bytes(16), 'hex'),   -- 128 random bits
  placement_id bigint NOT NULL REFERENCES ads.placement(id),
  line_item_id bigint REFERENCES ads.line_item(id),
  ad_id bigint NOT NULL REFERENCES ads.ad(id),
  session_id text,                       -- the page's per-tab id; NULL when the page sent none
  day date NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  consumed_at timestamptz,               -- set by the one viewable impression that commits it
  opened_at timestamptz,                 -- set by the one card open that follows
  form_started_at timestamptz            -- set by the one form start that follows
);
CREATE INDEX serve_hold_line_item_idx ON ads.serve_hold (line_item_id, expires_at)
  WHERE consumed_at IS NULL;
CREATE INDEX serve_hold_session_idx ON ads.serve_hold (session_id, ad_id, day);
CREATE INDEX serve_hold_expiry_idx ON ads.serve_hold (expires_at);
ALTER TABLE ads.ad_event ADD COLUMN hold_id text;

DROP FUNCTION ads.reserve_serve(text, bigint, integer, bigint, bigint, date);

-- Every served sponsored view takes a hold. Returns ('ok', hold_id) or ('capped_total' |
-- 'capped_session', NULL). The line item's counter row is locked for the check, and a session's
-- check is serialised by an advisory lock, so concurrent callers cannot both take the last unit.
CREATE FUNCTION ads.place_hold(p_session text, p_ad bigint, p_freq integer, p_line_item bigint,
                               p_cap bigint, p_placement bigint, p_day date,
                               p_ttl_s integer DEFAULT 120)
RETURNS TABLE (status text, hold_id text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE committed bigint; live bigint; hid text;
BEGIN
  IF p_line_item IS NOT NULL AND p_cap IS NOT NULL THEN
    INSERT INTO ads.line_item_served (line_item_id, served) VALUES (p_line_item, 0)
    ON CONFLICT (line_item_id) DO NOTHING;
    SELECT served INTO committed FROM ads.line_item_served
      WHERE line_item_id = p_line_item FOR UPDATE;
    SELECT count(*) INTO live FROM ads.serve_hold
      WHERE line_item_id = p_line_item AND consumed_at IS NULL AND expires_at > now();
    IF committed + live >= p_cap THEN
      RETURN QUERY SELECT 'capped_total'::text, NULL::text;
      RETURN;
    END IF;
  END IF;
  IF p_session IS NOT NULL AND p_freq IS NOT NULL THEN
    PERFORM pg_advisory_xact_lock(hashtextextended(p_session || ':' || p_ad::text, 0));
    SELECT coalesce(sum(n), 0) INTO committed FROM ads.session_served
      WHERE day = p_day AND session_id = p_session AND ad_id = p_ad;
    SELECT count(*) INTO live FROM ads.serve_hold
      WHERE session_id = p_session AND ad_id = p_ad AND day = p_day
        AND consumed_at IS NULL AND expires_at > now();
    IF committed + live >= p_freq THEN
      RETURN QUERY SELECT 'capped_session'::text, NULL::text;
      RETURN;
    END IF;
  END IF;
  INSERT INTO ads.serve_hold (placement_id, line_item_id, ad_id, session_id, day, expires_at)
  VALUES (p_placement, p_line_item, p_ad, p_session, p_day, now() + make_interval(secs => p_ttl_s))
  RETURNING id INTO hid;
  RETURN QUERY SELECT 'ok'::text, hid;
END $$;
REVOKE ALL ON FUNCTION ads.place_hold(text, bigint, integer, bigint, bigint, bigint, date, integer)
  FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ads.place_hold(text, bigint, integer, bigint, bigint, bigint, date,
  integer) TO atlas_public;
GRANT SELECT, DELETE ON ads.serve_hold TO atlas_admin;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA ads TO atlas_admin;

-- record_event: every counted event belongs to ONE view (its hold).
--   impression: atomically consumes that unexpired, unconsumed hold, then counts against the cap.
--   open / form_start: valid once each, in order, after the view's impression was counted.
-- A missing, expired, consumed or foreign hold counts nothing, whatever session id is sent.
DROP FUNCTION ads.record_event(text, text, text, bigint, text, timestamptz, integer, real, text,
                               date);
CREATE FUNCTION ads.record_event(p_session text, p_page text, p_slot text, p_placement bigint,
    p_event text, p_bucket timestamptz, p_ms integer, p_ratio real, p_token text, p_day date,
    p_hold text)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE n integer; v_li bigint; v_cap bigint; c bigint; v_hold_session text; v_ad bigint;
BEGIN
  IF p_event NOT IN ('impression', 'open', 'form_start') OR p_session IS NULL OR p_hold IS NULL THEN
    RETURN false;  -- refused cleanly, never an aborted transaction
  END IF;
  IF p_event = 'impression' THEN
    SELECT li.id, li.impression_cap INTO v_li, v_cap
    FROM ads.placement p LEFT JOIN ads.line_item li ON li.id = p.line_item_id
    WHERE p.id = p_placement;
    IF v_li IS NOT NULL THEN
      INSERT INTO ads.line_item_served (line_item_id, served) VALUES (v_li, 0)
      ON CONFLICT (line_item_id) DO NOTHING;
      SELECT served INTO c FROM ads.line_item_served WHERE line_item_id = v_li FOR UPDATE;
      IF v_cap IS NOT NULL AND c >= v_cap THEN
        RETURN false;  -- the hard cap is reached: this impression is not counted
      END IF;
    END IF;
    -- (2) the same (session, ad) lock place_hold takes, so a cap check and this commit cannot
    -- interleave (peek at the hold without locking it to learn whose lock it is)
    SELECT session_id, ad_id INTO v_hold_session, v_ad FROM ads.serve_hold
      WHERE id = p_hold AND placement_id = p_placement;
    IF v_hold_session IS NOT NULL THEN
      PERFORM pg_advisory_xact_lock(hashtextextended(v_hold_session || ':' || v_ad::text, 0));
    END IF;
    UPDATE ads.serve_hold SET consumed_at = now()
      WHERE id = p_hold AND placement_id = p_placement AND consumed_at IS NULL
        AND expires_at > now()
      RETURNING session_id, ad_id INTO v_hold_session, v_ad;
  ELSIF p_event = 'open' THEN
    UPDATE ads.serve_hold SET opened_at = now()
      WHERE id = p_hold AND placement_id = p_placement
        AND consumed_at IS NOT NULL AND opened_at IS NULL;
  ELSE
    UPDATE ads.serve_hold SET form_started_at = now()
      WHERE id = p_hold AND placement_id = p_placement
        AND opened_at IS NOT NULL AND form_started_at IS NULL;
  END IF;
  IF NOT FOUND THEN
    RETURN false;
  END IF;
  INSERT INTO ads.ad_event (session_id, page_path, slot, ad_id, event_type, minute_bucket,
                            visible_ms, visible_ratio, placement_id, view_token, hold_id)
  SELECT p_session, p.page_path, p.slot, a.id, p_event, p_bucket, p_ms, p_ratio, p.id, p_token,
         p_hold
  FROM ads.placement p
  JOIN ads.ad a ON a.id = p.ad_id
  JOIN ads.advertiser adv ON adv.id = a.advertiser_id
  LEFT JOIN ads.line_item li ON li.id = p.line_item_id
  WHERE p.id = p_placement AND p.page_path = p_page AND p.slot = p_slot
    AND NOT p.paused AND p.during @> p_day
    AND p.killed_at IS NULL AND a.killed_at IS NULL AND adv.killed_at IS NULL
    AND li.killed_at IS NULL
    AND a.status = 'approved' AND adv.status = 'active'
    AND ads.is_verified(a.kind, a.rera_project_no, a.agent_verified_at)
  ON CONFLICT DO NOTHING;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n = 0 THEN  -- not stored: give the hold back exactly as it was
    IF p_event = 'impression' THEN
      UPDATE ads.serve_hold SET consumed_at = NULL WHERE id = p_hold;
    ELSIF p_event = 'open' THEN
      UPDATE ads.serve_hold SET opened_at = NULL WHERE id = p_hold;
    ELSE
      UPDATE ads.serve_hold SET form_started_at = NULL WHERE id = p_hold;
    END IF;
    RETURN false;
  END IF;
  IF p_event = 'impression' THEN
    IF v_li IS NOT NULL THEN
      UPDATE ads.line_item_served SET served = served + 1 WHERE line_item_id = v_li;
    END IF;
    IF v_hold_session IS NOT NULL THEN  -- frequency counters follow the hold's own session
      INSERT INTO ads.session_served AS s (day, session_id, ad_id, n)
      VALUES (p_day, v_hold_session, v_ad, 1)
      ON CONFLICT (day, session_id, ad_id) DO UPDATE SET n = s.n + 1;
    END IF;
  END IF;
  RETURN true;
END $$;
REVOKE ALL ON FUNCTION ads.record_event(text, text, text, bigint, text, timestamptz, integer, real,
  text, date, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ads.record_event(text, text, text, bigint, text, timestamptz, integer,
  real, text, date, text) TO atlas_public;
