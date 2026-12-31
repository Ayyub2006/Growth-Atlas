-- Plan 3 A5: creative A/B within a booking. An arm is a placement of a line item labelled A-D.
ALTER TABLE ads.placement ADD COLUMN arm text CHECK (arm IN ('A', 'B', 'C', 'D')),
  ADD CONSTRAINT placement_arm_needs_line_item CHECK (arm IS NULL OR line_item_id IS NOT NULL);
CREATE UNIQUE INDEX placement_arm_unique ON ads.placement (line_item_id, page_path, slot, arm)
  WHERE arm IS NOT NULL;

CREATE OR REPLACE FUNCTION ads.serve_page(p_page text, p_day date) RETURNS SETOF jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT jsonb_build_object(
    'slot', p.slot, 'lane', p.lane, 'share', p.share, 'placement_id', p.id, 'ad_id', a.id,
    'advertiser_id', adv.id, 'advertiser', adv.name, 'category', adv.category, 'kind', a.kind,
    'headline', a.headline, 'body', a.body, 'image_url', a.image_url, 'cta_url', a.cta_url,
    'rera_project_no', a.rera_project_no, 'rera_qr_asset', a.rera_qr_asset, 'rera_agent_no', a.rera_agent_no,
    'creative_format', a.creative_format, 'arm', p.arm, 'line_item_id', li.id,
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
