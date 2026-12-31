-- Advertiser analytics (P1-4), 2026-12-10: a per-day series and per-creative / per-page breakdowns for the SIGNED-IN advertiser.
-- Same rule as 0074: the advertiser is read from the session in the database (members.my_advertiser); no function takes an advertiser id, so another
-- advertiser's numbers cannot be named. Days are IST calendar days. Counts only; no visitor identity, address or contact is read.
--   served   = serve decisions that showed the creative (ads.delivery_daily, reason 'served')
--   viewable = stored impressions: client-reported >= 50% visible for >= 1 s (ads.ad_event 'impression')
--   clicks   = 'open' events (a visitor opened the ad); CTR is clicks / viewable, null when nothing was viewable
--   leads    = 'lead_submitted' events (the trusted server path only)

CREATE FUNCTION members.advertiser_daily(p_hash bytea, p_from date, p_to date) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE me bigint := members.my_advertiser(p_hash);
        t0 timestamptz := p_from::timestamp AT TIME ZONE 'Asia/Kolkata'; t1 timestamptz := (p_to + 1)::timestamp AT TIME ZONE 'Asia/Kolkata';
BEGIN
  IF me IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF p_from IS NULL OR p_to IS NULL OR p_from > p_to OR p_to - p_from >= 366 THEN RAISE EXCEPTION 'bad range' USING ERRCODE = '22023'; END IF;
  RETURN coalesce((SELECT jsonb_agg(jsonb_build_object('day', g.day, 'served', coalesce(sv.n, 0), 'viewable', coalesce(ev.viewable, 0),
                     'clicks', coalesce(ev.clicks, 0), 'form_starts', coalesce(ev.form_starts, 0), 'leads', coalesce(ev.leads, 0)) ORDER BY g.day)
    FROM (SELECT d::date AS day FROM generate_series(p_from::timestamp, p_to::timestamp, interval '1 day') d) g
    LEFT JOIN (SELECT (e.minute_bucket AT TIME ZONE 'Asia/Kolkata')::date AS day,
                      count(*) FILTER (WHERE e.event_type = 'impression') AS viewable, count(*) FILTER (WHERE e.event_type = 'open') AS clicks,
                      count(*) FILTER (WHERE e.event_type = 'form_start') AS form_starts, count(*) FILTER (WHERE e.event_type = 'lead_submitted') AS leads
               FROM ads.ad_event e JOIN ads.ad a ON a.id = e.ad_id AND a.advertiser_id = me
               WHERE e.minute_bucket >= t0 AND e.minute_bucket < t1 GROUP BY 1) ev ON ev.day = g.day
    LEFT JOIN (SELECT d.day, sum(d.n)::bigint AS n FROM ads.delivery_daily d JOIN ads.placement p ON p.id = d.placement_id
               JOIN ads.ad a ON a.id = p.ad_id AND a.advertiser_id = me
               WHERE d.day BETWEEN p_from AND p_to AND d.reason = 'served' GROUP BY d.day) sv ON sv.day = g.day), '[]'::jsonb);
END $$;

-- Per creative and per page over the range: {creatives: [{ad_id, headline, served, viewable, clicks, leads}], pages: [{page_path, ...}]}.
CREATE FUNCTION members.advertiser_breakdown(p_hash bytea, p_from date, p_to date) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE me bigint := members.my_advertiser(p_hash);
        t0 timestamptz := p_from::timestamp AT TIME ZONE 'Asia/Kolkata'; t1 timestamptz := (p_to + 1)::timestamp AT TIME ZONE 'Asia/Kolkata';
BEGIN
  IF me IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF p_from IS NULL OR p_to IS NULL OR p_from > p_to OR p_to - p_from >= 366 THEN RAISE EXCEPTION 'bad range' USING ERRCODE = '22023'; END IF;
  RETURN (
    WITH ev AS (
      SELECT e.ad_id, e.page_path,
             count(*) FILTER (WHERE e.event_type = 'impression') AS viewable, count(*) FILTER (WHERE e.event_type = 'open') AS clicks,
             count(*) FILTER (WHERE e.event_type = 'lead_submitted') AS leads
      FROM ads.ad_event e JOIN ads.ad a ON a.id = e.ad_id AND a.advertiser_id = me
      WHERE e.minute_bucket >= t0 AND e.minute_bucket < t1 GROUP BY e.ad_id, e.page_path),
    sv AS (
      SELECT p.ad_id, p.page_path, sum(d.n)::bigint AS served
      FROM ads.delivery_daily d JOIN ads.placement p ON p.id = d.placement_id JOIN ads.ad a ON a.id = p.ad_id AND a.advertiser_id = me
      WHERE d.day BETWEEN p_from AND p_to AND d.reason = 'served' GROUP BY p.ad_id, p.page_path),
    j AS (
      SELECT coalesce(ev.ad_id, sv.ad_id) AS ad_id, coalesce(ev.page_path, sv.page_path) AS page_path, coalesce(sv.served, 0) AS served,
             coalesce(ev.viewable, 0) AS viewable, coalesce(ev.clicks, 0) AS clicks, coalesce(ev.leads, 0) AS leads
      FROM ev FULL JOIN sv ON sv.ad_id = ev.ad_id AND sv.page_path = ev.page_path)
    SELECT jsonb_build_object(
      'creatives', coalesce((SELECT jsonb_agg(jsonb_build_object('ad_id', c.ad_id, 'headline', a.headline, 'served', c.served, 'viewable', c.viewable,
                              'clicks', c.clicks, 'leads', c.leads) ORDER BY c.viewable DESC, c.ad_id)
                             FROM (SELECT ad_id, sum(served)::bigint AS served, sum(viewable)::bigint AS viewable, sum(clicks)::bigint AS clicks, sum(leads)::bigint AS leads
                                   FROM j GROUP BY ad_id) c JOIN ads.ad a ON a.id = c.ad_id), '[]'::jsonb),
      'pages', coalesce((SELECT jsonb_agg(jsonb_build_object('page_path', page_path, 'served', served, 'viewable', viewable, 'clicks', clicks, 'leads', leads)
                                          ORDER BY viewable DESC, page_path)
                         FROM (SELECT page_path, sum(served)::bigint AS served, sum(viewable)::bigint AS viewable, sum(clicks)::bigint AS clicks, sum(leads)::bigint AS leads
                               FROM j GROUP BY page_path) p), '[]'::jsonb)));
END $$;

REVOKE ALL ON FUNCTION members.advertiser_daily(bytea, date, date), members.advertiser_breakdown(bytea, date, date) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION members.advertiser_daily(bytea, date, date), members.advertiser_breakdown(bytea, date, date) TO atlas_public;
