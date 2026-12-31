-- Plan 3 Task 6 hardening (Codex): a booking must target a page that exists, or the launch gate could be satisfied by typo paths.
-- Same slug expression as accounts.save_area / accounts._area_path (migration 0023). Public routes only: reveals nothing private.
CREATE FUNCTION ads.is_locality_page(p_page text) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.area l
      JOIN public.area c ON c.id = l.parent_id AND c.level = 'city'
      LEFT JOIN public.area s ON s.id = c.parent_id
    WHERE l.level = 'locality'
      AND coalesce(public.slugify(s.name), 'india') || '/' || public.slugify(c.name) || '/' || public.slugify(l.name) = p_page);
$$;
GRANT EXECUTE ON FUNCTION ads.is_locality_page(text) TO PUBLIC;

CREATE OR REPLACE FUNCTION ads.book_placement(p_ad bigint, p_page text, p_lane smallint, p_start date,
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
  -- Sponsored slots render on published LOCALITY pages only (web: app/[state]/[city]/[locality]). A booking must name one that
  -- exists in the CURRENT area hierarchy (page_state keeps stale rows for renamed/removed localities, so it is not the authority).
  IF NOT ads.is_locality_page(p_page) THEN
    RAISE EXCEPTION 'the page % is not a published locality page (ads can be booked on locality pages only)', p_page;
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
