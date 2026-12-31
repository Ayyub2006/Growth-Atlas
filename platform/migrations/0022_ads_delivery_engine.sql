-- Plan 3 A2: campaign -> line item -> creative + placement; delivery counters; richer serve_page.
ALTER TABLE ads.advertiser ADD COLUMN category text
  CHECK (category IS NULL OR category ~ '^[a-z0-9_-]{1,40}$');

CREATE TABLE ads.campaign (
  id bigserial PRIMARY KEY,
  advertiser_id bigint NOT NULL REFERENCES ads.advertiser(id),
  name text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 120),
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'ended')),
  created_at timestamptz NOT NULL DEFAULT now()
);

-- The unit that is sold and delivered. targeting keys: devices [mobile|desktop], dayparts
-- [morning|afternoon|evening|night] (IST), property_types [..]; exclusions key: categories [..]
-- (advertiser categories this line item must not share a page view with). Contextual only.
CREATE TABLE ads.line_item (
  id bigserial PRIMARY KEY,
  campaign_id bigint NOT NULL REFERENCES ads.campaign(id),
  name text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 120),
  priority text NOT NULL DEFAULT 'standard' CHECK (priority IN ('sponsorship', 'standard')),
  flight daterange NOT NULL CHECK (NOT isempty(flight) AND NOT lower_inf(flight)
                                   AND NOT upper_inf(flight)),
  freq_cap_per_day integer DEFAULT 6 CHECK (freq_cap_per_day IS NULL OR freq_cap_per_day >= 1),
  impression_cap bigint CHECK (impression_cap IS NULL OR impression_cap > 0),
  goal_impressions bigint CHECK (goal_impressions IS NULL OR goal_impressions > 0),
  pacing text NOT NULL DEFAULT 'even' CHECK (pacing IN ('even', 'asap')),
  targeting jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(targeting) = 'object'),
  exclusions jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(exclusions) = 'object'),
  created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE ads.placement ADD COLUMN line_item_id bigint REFERENCES ads.line_item(id);

CREATE OR REPLACE FUNCTION ads.placement_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM ads.ad WHERE id = NEW.ad_id AND status = 'approved') THEN
    RAISE EXCEPTION 'ad % is not approved; it cannot be placed', NEW.ad_id;
  END IF;
  IF NEW.line_item_id IS NOT NULL AND NOT EXISTS (
       SELECT 1 FROM ads.line_item li JOIN ads.campaign c ON c.id = li.campaign_id
       JOIN ads.ad a ON a.advertiser_id = c.advertiser_id
       WHERE li.id = NEW.line_item_id AND a.id = NEW.ad_id) THEN
    RAISE EXCEPTION 'line item % does not belong to the advertiser of ad %',
      NEW.line_item_id, NEW.ad_id;
  END IF;
  RETURN NEW;
END $$;

CREATE INDEX ad_event_placement_idx ON ads.ad_event (placement_id, event_type, minute_bucket);

-- One row per serve decision outcome, aggregated per IST day. placement_id 0 = no placement
-- (house fallback). Written in batches by the API (ads.flush_delivery), read by reporting.
CREATE TABLE ads.delivery_daily (
  day date NOT NULL,
  page_path text NOT NULL,
  slot text NOT NULL,
  placement_id bigint NOT NULL,
  reason text NOT NULL CHECK (reason IN ('served', 'not_eligible:targeting', 'capped', 'paced',
    'excluded', 'killed', 'fallback_house', 'lost_rotation', 'measurable')),
  n bigint NOT NULL CHECK (n > 0),
  PRIMARY KEY (day, page_path, slot, placement_id, reason)
);

CREATE FUNCTION ads.flush_delivery(p_rows jsonb) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE n integer;
BEGIN
  INSERT INTO ads.delivery_daily (day, page_path, slot, placement_id, reason, n)
  SELECT r.day, r.page_path, r.slot, r.placement_id, r.reason, r.n
  FROM jsonb_to_recordset(p_rows)
    AS r(day date, page_path text, slot text, placement_id bigint, reason text, n bigint)
  ON CONFLICT (day, page_path, slot, placement_id, reason)
  DO UPDATE SET n = ads.delivery_daily.n + EXCLUDED.n;
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $$;

-- serve_page now returns one jsonb document per live candidate so later fields never change the
-- signature. Targeting, caps and flight come from the line item (defaults when there is none).
DROP FUNCTION ads.serve_page(text, date);
CREATE FUNCTION ads.serve_page(p_page text, p_day date) RETURNS SETOF jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT jsonb_build_object(
    'slot', p.slot, 'lane', p.lane, 'share', p.share, 'placement_id', p.id, 'ad_id', a.id,
    'advertiser_id', adv.id, 'advertiser', adv.name, 'category', adv.category, 'kind', a.kind,
    'headline', a.headline, 'body', a.body, 'image_url', a.image_url, 'cta_url', a.cta_url,
    'rera_project_no', a.rera_project_no, 'rera_agent_no', a.rera_agent_no,
    'creative_format', a.creative_format, 'line_item_id', li.id,
    'priority', coalesce(li.priority, 'standard'),
    'freq_cap', CASE WHEN li.id IS NULL THEN 6 ELSE li.freq_cap_per_day END,
    'impression_cap', li.impression_cap, 'goal', li.goal_impressions,
    'pacing', coalesce(li.pacing, 'even'),
    'flight_lo', lower(coalesce(li.flight, p.during)), 'flight_hi', upper(coalesce(li.flight, p.during)),
    'targeting', coalesce(li.targeting, '{}'::jsonb), 'exclusions', coalesce(li.exclusions, '{}'::jsonb))
  FROM ads.placement p
  JOIN ads.ad a ON a.id = p.ad_id
  JOIN ads.advertiser adv ON adv.id = a.advertiser_id
  LEFT JOIN ads.line_item li ON li.id = p.line_item_id
  WHERE p.page_path = p_page AND p.during @> p_day AND NOT p.paused
    AND a.status = 'approved' AND adv.status = 'active'
    AND ads.is_verified(a.kind, a.rera_project_no, a.agent_verified_at)
  ORDER BY p.slot, p.lane, p.id
$$;

-- Viewable impressions and opens per placement (all time) for the placements live on p_day:
-- feeds impression caps, even pacing and A/B weights.
CREATE FUNCTION ads.delivery_totals(p_day date)
RETURNS TABLE (placement_id bigint, line_item_id bigint, impressions bigint, opens bigint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT p.id, p.line_item_id,
         count(*) FILTER (WHERE e.event_type = 'impression'),
         count(*) FILTER (WHERE e.event_type = 'open')
  FROM ads.placement p JOIN ads.ad_event e ON e.placement_id = p.id
  WHERE p.during @> p_day AND e.event_type IN ('impression', 'open')
  GROUP BY p.id, p.line_item_id
$$;

-- Viewable impressions this session has had today (IST), per ad: the frequency-cap input.
CREATE FUNCTION ads.session_impressions(p_session text, p_day date)
RETURNS TABLE (ad_id bigint, n bigint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT e.ad_id, count(*) FROM ads.ad_event e
  WHERE e.session_id = p_session AND e.event_type = 'impression'
    AND e.minute_bucket >= (p_day::timestamp AT TIME ZONE 'Asia/Kolkata')
    AND e.minute_bucket < ((p_day + 1)::timestamp AT TIME ZONE 'Asia/Kolkata')
  GROUP BY e.ad_id
$$;

REVOKE ALL ON FUNCTION ads.flush_delivery(jsonb), ads.serve_page(text, date),
  ads.delivery_totals(date), ads.session_impressions(text, date) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ads.flush_delivery(jsonb), ads.serve_page(text, date),
  ads.delivery_totals(date), ads.session_impressions(text, date) TO atlas_public;
GRANT SELECT ON ads.campaign, ads.line_item, ads.delivery_daily TO atlas_admin;
GRANT INSERT, UPDATE ON ads.campaign, ads.line_item TO atlas_admin;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA ads TO atlas_admin;
