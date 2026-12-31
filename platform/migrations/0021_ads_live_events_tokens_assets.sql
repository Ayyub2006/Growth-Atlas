-- Codex review of 0020: beacons count only against a LIVE placement and a server-signed view token;
-- leads reach the funnel only through a trusted server function; ad images are same-origin assets.
-- 0020 stays as shipped; everything below supersedes it.

ALTER TABLE ads.placement ADD COLUMN paused boolean NOT NULL DEFAULT false;

-- (CSP is img-src 'self') ad images are uploaded assets served from /ad-assets/<sha256>.<ext>
UPDATE ads.ad SET image_url = NULL WHERE image_url IS NOT NULL;  -- pre-pilot: no real rows exist
ALTER TABLE ads.ad DROP CONSTRAINT ad_image_url_check;
ALTER TABLE ads.ad ADD CONSTRAINT ad_image_url_check
  CHECK (image_url IS NULL OR image_url ~ '^/ad-assets/[0-9a-f]{64}\.(webp|png|jpg)$');

-- Text-only ads are first-class (Nash): image_url stays optional; a creative is advertiser name +
-- headline (<= 60) + body (<= 140) + CTA. creative_format is derived, so it can never disagree.
ALTER TABLE ads.ad DROP CONSTRAINT ad_headline_check;
ALTER TABLE ads.ad ADD CONSTRAINT ad_headline_check
  CHECK (length(btrim(headline)) BETWEEN 1 AND 60);
ALTER TABLE ads.ad DROP CONSTRAINT ad_body_check;
ALTER TABLE ads.ad ADD CONSTRAINT ad_body_check CHECK (length(body) <= 140);
ALTER TABLE ads.ad ADD COLUMN creative_format text GENERATED ALWAYS AS (
  CASE WHEN image_url IS NULL THEN 'text' ELSE 'image_text' END) STORED;

ALTER TABLE ads.ad_event ADD COLUMN placement_id bigint;
ALTER TABLE ads.ad_event ADD COLUMN view_token text;

ALTER TABLE ads.ad_daily_rollup
  ADD COLUMN pilot_client_reported_viewability boolean NOT NULL DEFAULT true
  CHECK (pilot_client_reported_viewability);  -- visibility is still measured in the browser

-- serve_page: a paused placement is not served; the creative format is returned.
DROP FUNCTION ads.serve_page(text, date);
CREATE FUNCTION ads.serve_page(p_page text, p_day date)
RETURNS TABLE (slot text, lane smallint, share integer, placement_id bigint, ad_id bigint,
               advertiser text, kind text, headline text, body text, image_url text, cta_url text,
               rera_project_no text, rera_agent_no text, creative_format text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT p.slot, p.lane, p.share, p.id, a.id, adv.name, a.kind, a.headline, a.body, a.image_url,
         a.cta_url, a.rera_project_no, a.rera_agent_no, a.creative_format
  FROM ads.placement p
  JOIN ads.ad a ON a.id = p.ad_id
  JOIN ads.advertiser adv ON adv.id = a.advertiser_id
  WHERE p.page_path = p_page AND p.during @> p_day AND NOT p.paused
    AND a.status = 'approved' AND adv.status = 'active'
    AND ads.is_verified(a.kind, a.rera_project_no, a.agent_verified_at)
  ORDER BY p.slot, p.lane, p.id
$$;

-- The old signature trusted any approved ad + slot. Replace it.
DROP FUNCTION ads.record_event(text, text, text, bigint, text, timestamptz, integer, real);

-- Counts only against the same live placement serve_page would have served on p_day (IST day):
-- matching page + slot, not paused, dates include p_day, ad approved and verified, advertiser
-- active. lead_submitted is never accepted here. The caller verifies the view token.
CREATE FUNCTION ads.record_event(p_session text, p_page text, p_slot text, p_placement bigint,
                                 p_event text, p_bucket timestamptz, p_ms integer, p_ratio real,
                                 p_token text, p_day date)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE n integer;
BEGIN
  IF p_event NOT IN ('impression', 'open', 'form_start') THEN
    RETURN false;
  END IF;
  INSERT INTO ads.ad_event (session_id, page_path, slot, ad_id, event_type, minute_bucket,
                            visible_ms, visible_ratio, placement_id, view_token)
  SELECT p_session, p.page_path, p.slot, a.id, p_event, p_bucket, p_ms, p_ratio, p.id, p_token
  FROM ads.placement p
  JOIN ads.ad a ON a.id = p.ad_id
  JOIN ads.advertiser adv ON adv.id = a.advertiser_id
  WHERE p.id = p_placement AND p.page_path = p_page AND p.slot = p_slot
    AND NOT p.paused AND p.during @> p_day
    AND a.status = 'approved' AND adv.status = 'active'
    AND ads.is_verified(a.kind, a.rera_project_no, a.agent_verified_at)
  ON CONFLICT DO NOTHING;
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n = 1;
END $$;

-- Trusted path for funnel leads (Plan 3 Task 4 calls it after OTP + delivery). Once per lead.
CREATE FUNCTION ads.record_verified_lead(p_placement bigint, p_lead bigint,
                                         p_at timestamptz DEFAULT now())
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE n integer;
BEGIN
  IF EXISTS (SELECT 1 FROM ads.ad_event
             WHERE session_id = 'lead-' || p_lead AND event_type = 'lead_submitted') THEN
    RETURN false;
  END IF;
  INSERT INTO ads.ad_event (session_id, page_path, slot, ad_id, event_type, minute_bucket,
                            placement_id)
  SELECT 'lead-' || p_lead, p.page_path, p.slot, p.ad_id, 'lead_submitted',
         date_trunc('minute', p_at), p.id
  FROM ads.placement p WHERE p.id = p_placement
  ON CONFLICT DO NOTHING;
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n = 1;
END $$;

REVOKE ALL ON FUNCTION ads.record_event(text, text, text, bigint, text, timestamptz, integer,
                                        real, text, date) FROM PUBLIC;
REVOKE ALL ON FUNCTION ads.record_verified_lead(bigint, bigint, timestamptz) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ads.record_event(text, text, text, bigint, text, timestamptz, integer,
                                           real, text, date) TO atlas_public;
GRANT EXECUTE ON FUNCTION ads.record_verified_lead(bigint, bigint, timestamptz) TO atlas_admin;
GRANT UPDATE (paused) ON ads.placement TO atlas_admin;
GRANT EXECUTE ON FUNCTION ads.serve_page(text, date) TO atlas_public;
