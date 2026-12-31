-- Codex: (4) a kill/pause must stop serving at once, not after the 60 s candidate cache;
-- (5) project creatives need the RERA number AND the GujRERA QR (same-origin /ad-assets/ image).

ALTER TABLE ads.ad ADD COLUMN rera_qr_asset text
  CHECK (rera_qr_asset IS NULL OR rera_qr_asset ~ '^/ad-assets/[0-9a-f]{64}\.(webp|png|jpg)$');

CREATE OR REPLACE FUNCTION ads.ad_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE bad text[];
BEGIN
  IF NEW.status = 'approved' THEN
    IF NOT ads.is_verified(NEW.kind, NEW.rera_project_no, NEW.agent_verified_at) THEN
      RAISE EXCEPTION 'ad % is not verified: RERA number not found / agent not verified', NEW.id;
    END IF;
    IF NEW.kind = 'project' AND NEW.rera_qr_asset IS NULL THEN
      RAISE EXCEPTION 'ad % needs the GujRERA QR (rera_qr_asset) before approval', NEW.id;
    END IF;
    bad := ads.policy_violations(NEW.headline, NEW.body);
    IF cardinality(bad) > 0 THEN
      RAISE EXCEPTION 'ad % violates creative policy: %', NEW.id, array_to_string(bad, ', ');
    END IF;
  END IF;
  NEW.updated_at := now();
  RETURN NEW;
END $$;


-- (4) One indexed read per request: of these placements, which are still servable right now?
-- Anything not returned is treated as killed by the engine, whatever the cached candidates say.
CREATE FUNCTION ads.placements_live(p_ids bigint[]) RETURNS SETOF bigint
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT p.id
  FROM ads.placement p
  JOIN ads.ad a ON a.id = p.ad_id
  JOIN ads.advertiser adv ON adv.id = a.advertiser_id
  LEFT JOIN ads.line_item li ON li.id = p.line_item_id
  WHERE p.id = ANY(p_ids) AND NOT p.paused
    AND p.killed_at IS NULL AND a.killed_at IS NULL AND adv.killed_at IS NULL
    AND li.killed_at IS NULL
    AND a.status = 'approved' AND adv.status = 'active'
$$;
REVOKE ALL ON FUNCTION ads.placements_live(bigint[]) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ads.placements_live(bigint[]) TO atlas_public;

CREATE OR REPLACE FUNCTION ads.serve_page(p_page text, p_day date) RETURNS SETOF jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT jsonb_build_object(
    'slot', p.slot, 'lane', p.lane, 'share', p.share, 'placement_id', p.id, 'ad_id', a.id,
    'advertiser_id', adv.id, 'advertiser', adv.name, 'category', adv.category, 'kind', a.kind,
    'headline', a.headline, 'body', a.body, 'image_url', a.image_url, 'cta_url', a.cta_url,
    'rera_project_no', a.rera_project_no, 'rera_qr_asset', a.rera_qr_asset, 'rera_agent_no', a.rera_agent_no,
    'creative_format', a.creative_format, 'line_item_id', li.id,
    'priority', coalesce(li.priority, 'standard'),
    'freq_cap', CASE WHEN li.id IS NULL THEN 6 ELSE li.freq_cap_per_day END,
    'impression_cap', li.impression_cap, 'goal', li.goal_impressions,
    'pacing', coalesce(li.pacing, 'even'),
    'flight_lo', lower(coalesce(li.flight, p.during)),
    'flight_hi', upper(coalesce(li.flight, p.during)),
    'targeting', coalesce(li.targeting, '{}'::jsonb),
    'exclusions', coalesce(li.exclusions, '{}'::jsonb),
    'killed', (a.killed_at IS NOT NULL OR adv.killed_at IS NOT NULL OR p.killed_at IS NOT NULL
               OR li.killed_at IS NOT NULL))
  FROM ads.placement p
  JOIN ads.ad a ON a.id = p.ad_id
  JOIN ads.advertiser adv ON adv.id = a.advertiser_id
  LEFT JOIN ads.line_item li ON li.id = p.line_item_id
  WHERE p.page_path = p_page AND p.during @> p_day AND NOT p.paused
    AND a.status = 'approved' AND adv.status = 'active'
    AND ads.is_verified(a.kind, a.rera_project_no, a.agent_verified_at)
  ORDER BY p.slot, p.lane, p.id
$$;
