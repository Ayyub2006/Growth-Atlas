-- LOCK ORDER (one global order for place_hold, renew_hold, record_event and anything else that
-- touches these rows; it is what keeps a renewal and a view beacon for the same hold from
-- deadlocking):  (1) ads.line_item_served row (the cap counter, FOR UPDATE)
--                (2) the session frequency advisory lock (pg_advisory_xact_lock)
--                (3) the ads.serve_hold row (FOR UPDATE / UPDATE)
-- A function takes only the locks it needs, always in that order, never going back up.
--
-- Codex: a reader may reach a lower slot after the 2 minute hold has lapsed. The page renews the
-- hold as the slot nears the viewport: a live hold is extended; an expired one is RE-ACQUIRED under
-- the exact same cap and frequency rules (atomic, via place_hold). At most 3 renewals per chain.
ALTER TABLE ads.serve_hold
  ADD COLUMN renewals smallint NOT NULL DEFAULT 0,
  ADD COLUMN superseded_by text;       -- set when an expired hold was re-acquired as a new one

ALTER TABLE ads.delivery_daily DROP CONSTRAINT delivery_daily_reason_check;
ALTER TABLE ads.delivery_daily ADD CONSTRAINT delivery_daily_reason_check CHECK (reason IN
  ('served', 'not_eligible:targeting', 'capped', 'paced', 'excluded', 'killed', 'fallback_house',
   'lost_rotation', 'measurable', 'reserved', 'bot', 'throttled', 'renewed',
   'expired_cap_exhausted'));

-- status: renewed (live hold extended) | reacquired (new hold; hold_id is the new one) |
--         capped | killed | limit | consumed | unknown. hold_id is non-NULL only for the first two.
CREATE FUNCTION ads.renew_hold(p_hold text, p_placement bigint, p_day date,
                               p_ttl_s integer DEFAULT 120)
RETURNS TABLE (status text, hold_id text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE h ads.serve_hold%ROWTYPE; pre record; v_cap bigint; v_freq integer; r record;
BEGIN
  -- take the locks in the global order: peek (no lock) to learn which counter and session apply,
  SELECT line_item_id, session_id, ad_id INTO pre FROM ads.serve_hold
    WHERE id = p_hold AND placement_id = p_placement;
  IF NOT FOUND THEN
    RETURN QUERY SELECT 'unknown'::text, NULL::text; RETURN;
  END IF;
  IF pre.line_item_id IS NOT NULL THEN  -- (1) the cap counter
    INSERT INTO ads.line_item_served (line_item_id, served) VALUES (pre.line_item_id, 0)
    ON CONFLICT (line_item_id) DO NOTHING;
    PERFORM 1 FROM ads.line_item_served WHERE line_item_id = pre.line_item_id FOR UPDATE;
  END IF;
  IF pre.session_id IS NOT NULL THEN  -- (2) the session frequency lock
    PERFORM pg_advisory_xact_lock(hashtextextended(pre.session_id || ':' || pre.ad_id::text, 0));
  END IF;
  SELECT * INTO h FROM ads.serve_hold  -- (3) the hold itself, now that (1) and (2) are held
    WHERE id = p_hold AND placement_id = p_placement FOR UPDATE;
  IF NOT FOUND THEN
    RETURN QUERY SELECT 'unknown'::text, NULL::text; RETURN;
  END IF;
  IF h.consumed_at IS NOT NULL THEN  -- already a counted view: nothing to renew
    RETURN QUERY SELECT 'consumed'::text, NULL::text; RETURN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM ads.placements_live(ARRAY[h.placement_id]))
     OR NOT EXISTS (SELECT 1 FROM ads.placement WHERE id = h.placement_id AND during @> p_day) THEN
    -- killed, paused, unapproved, advertiser suspended or the flight is over: no renewal, no token,
    -- and the hold is released so nothing can still be counted against it
    DELETE FROM ads.serve_hold WHERE id = h.id;
    RETURN QUERY SELECT 'killed'::text, NULL::text; RETURN;
  END IF;
  IF h.superseded_by IS NOT NULL THEN  -- an earlier renewal already re-acquired it: same answer
    RETURN QUERY SELECT 'reacquired'::text, h.superseded_by; RETURN;
  END IF;
  IF h.renewals >= 3 THEN
    RETURN QUERY SELECT 'limit'::text, NULL::text; RETURN;
  END IF;
  IF h.expires_at > now() THEN
    UPDATE ads.serve_hold SET expires_at = now() + make_interval(secs => p_ttl_s),
      renewals = renewals + 1 WHERE id = h.id;
    RETURN QUERY SELECT 'renewed'::text, h.id; RETURN;
  END IF;
  SELECT li.impression_cap, CASE WHEN li.id IS NULL THEN 6 ELSE li.freq_cap_per_day END
    INTO v_cap, v_freq
    FROM ads.placement p LEFT JOIN ads.line_item li ON li.id = p.line_item_id
    WHERE p.id = h.placement_id;
  SELECT * INTO r FROM ads.place_hold(h.session_id, h.ad_id,
    CASE WHEN h.session_id IS NULL THEN NULL ELSE v_freq END, h.line_item_id, v_cap,
    h.placement_id, p_day, p_ttl_s);
  IF r.status <> 'ok' THEN
    RETURN QUERY SELECT 'capped'::text, NULL::text; RETURN;
  END IF;
  UPDATE ads.serve_hold SET renewals = h.renewals + 1 WHERE id = r.hold_id;
  UPDATE ads.serve_hold SET superseded_by = r.hold_id WHERE id = h.id;
  RETURN QUERY SELECT 'reacquired'::text, r.hold_id;
END $$;
REVOKE ALL ON FUNCTION ads.renew_hold(text, bigint, date, integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ads.renew_hold(text, bigint, date, integer) TO atlas_public;
