-- Console admin: the creative review queue (P0-1), 2026-12-10.
-- Same pattern as every members.admin_* function: SECURITY DEFINER, members._admin() (live admin session + authenticator step-up under 30 minutes)
-- checked INSIDE the database, and a members.admin_write_log row in the same transaction for a write. No contact, address or token is returned or logged.

-- The queue: creatives by review state (default: waiting for review, oldest first) with everything the old pilot page showed (headline, body, image,
-- CTA, RERA numbers, verification, policy flags) plus the status history from ads.ad_approval_log. At most 100 rows.
CREATE FUNCTION members.admin_creative_queue(p_hash bytea, p_status text DEFAULT 'submitted') RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF p_status NOT IN ('submitted', 'approved', 'rejected', 'draft', 'paused', 'all') THEN RAISE EXCEPTION 'bad status' USING ERRCODE = '22023'; END IF;
  RETURN coalesce((SELECT jsonb_agg(row_to_json(q)::jsonb ORDER BY CASE WHEN p_status = 'submitted' THEN q.updated_at END ASC, q.updated_at DESC, q.ad_id DESC) FROM (
    SELECT a.id AS ad_id, adv.name AS advertiser, a.kind, a.slot, a.headline, a.body, a.image_url, a.cta_url,
           a.rera_project_no, a.rera_agent_no, a.rera_qr_asset, a.creative_format, a.status, a.reject_reason, a.created_at, a.updated_at,
           ads.is_verified(a.kind, a.rera_project_no, a.agent_verified_at) AS verified,
           a.agent_verified_at IS NOT NULL AS agent_verified, a.rera_qr_verified_at IS NOT NULL AS qr_verified,
           to_jsonb(ads.policy_violations(a.headline, a.body)) AS violations,
           coalesce((SELECT jsonb_agg(jsonb_build_object('at', l.at, 'from', l.from_status, 'to', l.to_status, 'actor', l.actor) ORDER BY l.id DESC)
                     FROM (SELECT * FROM ads.ad_approval_log WHERE ad_id = a.id ORDER BY id DESC LIMIT 20) l), '[]'::jsonb) AS history
    FROM ads.ad a JOIN ads.advertiser adv ON adv.id = a.advertiser_id
    WHERE p_status = 'all' OR a.status = p_status
    ORDER BY CASE WHEN p_status = 'submitted' THEN a.updated_at END ASC, a.updated_at DESC, a.id DESC LIMIT 100) q), '[]'::jsonb);
END $$;

REVOKE ALL ON FUNCTION members.admin_creative_queue(bytea, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION members.admin_creative_queue(bytea, text) TO atlas_public;
