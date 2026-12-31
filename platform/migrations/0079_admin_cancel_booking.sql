-- Console admin: booking cancel/release (P1-3), 2026-12-10. Same pattern as the other members.admin_* functions: SECURITY DEFINER, members._admin()
-- (live admin session + authenticator step-up) checked inside the database, and an admin_write_log row in the same transaction.

-- Cancel or release a booking (placement). Not started yet: the placement is removed and its weeks are free again. Already running: it ends
-- today (the remaining weeks are released; days already served stay in the reports). Ended: refused. The reason goes to ads.audit_log; the admin
-- write log keeps the placement id and what happened, never the free-text reason.
CREATE FUNCTION members.admin_cancel_booking(p_hash bytea, p_placement bigint, p_reason text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE actor bigint := members._admin(p_hash); r text := btrim(coalesce(p_reason, '')); p ads.placement%ROWTYPE; li bigint;
        today date := (now() AT TIME ZONE 'Asia/Kolkata')::date; outcome text;
BEGIN
  IF actor IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF r = '' OR length(r) > 300 THEN RAISE EXCEPTION 'a reason of 1 to 300 characters is required' USING ERRCODE = '22023'; END IF;
  SELECT * INTO p FROM ads.placement WHERE id = p_placement FOR UPDATE;
  IF NOT FOUND THEN RETURN NULL; END IF;
  IF upper(p.during) <= today THEN RAISE EXCEPTION 'this booking has already ended' USING ERRCODE = '22023'; END IF;
  li := p.line_item_id;
  IF lower(p.during) >= today THEN
    BEGIN
      DELETE FROM ads.placement WHERE id = p_placement;
    EXCEPTION WHEN foreign_key_violation THEN
      RAISE EXCEPTION 'this booking already has delivery records and cannot be removed' USING ERRCODE = '22023';
    END;
    outcome := 'removed';
  ELSE
    UPDATE ads.placement SET during = daterange(lower(p.during), today) WHERE id = p_placement;
    outcome := 'ended';
  END IF;
  IF li IS NOT NULL AND outcome = 'removed' AND NOT EXISTS (SELECT 1 FROM ads.placement WHERE line_item_id = li) THEN
    BEGIN
      DELETE FROM ads.line_item WHERE id = li;
    EXCEPTION WHEN foreign_key_violation THEN NULL;  -- served counters keep it; harmless without a placement
    END;
  END IF;
  INSERT INTO ads.audit_log (actor, action, scope, target_id, detail) VALUES ('member:' || actor, 'cancel_booking', 'placement', p_placement, jsonb_build_object('reason', r, 'outcome', outcome));
  PERFORM members._admin_log(actor, 'POST /admin/pilot/bookings/cancel', 'placement:' || p_placement, jsonb_build_object('outcome', outcome));
  RETURN outcome;
END $$;

REVOKE ALL ON FUNCTION members.admin_cancel_booking(bytea, bigint, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION members.admin_cancel_booking(bytea, bigint, text) TO atlas_public;
