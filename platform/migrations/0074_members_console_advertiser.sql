-- Console single sign-in, slice C (2026-12-07): the rest of the advertiser portal inside the signed-in console, so the old `portal` service can be retired.
-- Every function here takes ONLY the session hash and reads the advertiser from it (members.my_advertiser, 0069). None takes an advertiser id, so a request
-- cannot name another advertiser's creative, lead, placement or funnel row; a creative id of someone else's answers NULL / false exactly like a missing one.
-- Account setup decision: advertiser accounts stay INVITE-ONLY member accounts (members.cli_bind_advertiser, owner-run, 0069). The old portal's
-- emailed invite-token / password / TOTP setup is not ported: the member sign-in (password + authenticator) replaces it, and a stored invite token is one more credential to leak.

-- Name and kind (broker | project) of the signed-in advertiser: the builder needs the kind to decide which RERA fields apply.
CREATE FUNCTION members.advertiser_profile(p_hash bytea) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE me bigint := members.my_advertiser(p_hash);
BEGIN
  IF me IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN (SELECT jsonb_build_object('advertiser', a.name, 'kind', a.kind) FROM ads.advertiser a WHERE a.id = me);
END $$;

-- The creative list, now with the creative format (0071 omitted it). Same keys otherwise; one more key is additive for the existing page.
CREATE OR REPLACE FUNCTION members.advertiser_creatives(p_hash bytea) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE me bigint := members.my_advertiser(p_hash);
BEGIN
  IF me IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN coalesce((SELECT jsonb_agg(jsonb_build_object('ad_id', a.id, 'slot', a.slot, 'kind', a.kind, 'headline', a.headline, 'status', a.status,
                     'reject_reason', a.reject_reason, 'updated_at', a.updated_at, 'creative_format', a.creative_format) ORDER BY a.updated_at DESC, a.id DESC)
                   FROM ads.ad a WHERE a.advertiser_id = me), '[]'::jsonb);
END $$;

-- One of the signed-in advertiser's creatives, or NULL when it is not theirs (or does not exist: the two are indistinguishable).
CREATE FUNCTION members.advertiser_creative_get(p_hash bytea, p_ad bigint) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE me bigint := members.my_advertiser(p_hash);
BEGIN
  IF me IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN (SELECT jsonb_build_object(
    'ad_id', a.id, 'slot', a.slot, 'ad_kind', a.kind, 'advertiser', v.name,
    'headline', a.headline, 'body', a.body, 'image_url', a.image_url, 'cta_url', a.cta_url,
    'rera_project_no', a.rera_project_no, 'rera_agent_no', a.rera_agent_no,
    'rera_qr_asset', a.rera_qr_asset, 'creative_format', a.creative_format,
    'status', a.status, 'reject_reason', a.reject_reason,
    'agent_verified', a.agent_verified_at IS NOT NULL,
    'qr_verified', a.rera_qr_verified_at IS NOT NULL)
    FROM ads.ad a JOIN ads.advertiser v ON v.id = a.advertiser_id WHERE a.id = p_ad AND a.advertiser_id = me);
END $$;

-- Create (p_ad NULL) or edit a DRAFT / REJECTED creative of the session's advertiser. Same rules as portal.ad_save (0037): the kind is the
-- advertiser's own, verification stamps are cleared (an admin re-checks), NULL = not yours or not editable, table CHECKs raise on bad values.
CREATE FUNCTION members.advertiser_creative_save(p_hash bytea, p_ad bigint, p_slot text, p_headline text, p_body text, p_cta_url text,
    p_image_url text, p_rera_project_no text, p_rera_agent_no text, p_rera_qr_asset text) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE me bigint := members.my_advertiser(p_hash); mid bigint; k text; new_id bigint;
BEGIN
  IF me IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  SELECT s.member_id INTO mid FROM members.session s WHERE s.token_hash = p_hash;
  SELECT kind INTO k FROM ads.advertiser WHERE id = me;
  PERFORM set_config('atlas.actor', 'advertiser-member:' || mid, true);
  IF p_ad IS NULL THEN
    INSERT INTO ads.ad (advertiser_id, kind, slot, headline, body, cta_url, image_url, rera_project_no, rera_agent_no, rera_qr_asset)
    VALUES (me, k, p_slot, p_headline, nullif(btrim(p_body), ''), p_cta_url, nullif(p_image_url, ''),
            CASE WHEN k = 'project' THEN nullif(btrim(p_rera_project_no), '') END,
            CASE WHEN k = 'broker' THEN nullif(btrim(p_rera_agent_no), '') END,
            CASE WHEN k = 'project' THEN nullif(p_rera_qr_asset, '') END)
    RETURNING id INTO new_id;
    RETURN new_id;
  END IF;
  UPDATE ads.ad SET slot = p_slot, headline = p_headline, body = nullif(btrim(p_body), ''), cta_url = p_cta_url, image_url = nullif(p_image_url, ''),
    rera_project_no = CASE WHEN k = 'project' THEN nullif(btrim(p_rera_project_no), '') END,
    rera_agent_no = CASE WHEN k = 'broker' THEN nullif(btrim(p_rera_agent_no), '') END,
    rera_qr_asset = CASE WHEN k = 'project' THEN nullif(p_rera_qr_asset, '') END,
    agent_verified_at = NULL, agent_verified_by = NULL, reject_reason = NULL, status = 'draft'
  WHERE id = p_ad AND advertiser_id = me AND status IN ('draft', 'rejected')
  RETURNING id INTO new_id;
  RETURN new_id;
END $$;

-- draft/rejected -> submitted, after the A3 policy check (identical to portal.ad_submit). NULL = not yours or not submittable.
CREATE FUNCTION members.advertiser_creative_submit(p_hash bytea, p_ad bigint) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE me bigint := members.my_advertiser(p_hash); mid bigint; a ads.ad%ROWTYPE; bad text[];
BEGIN
  IF me IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  SELECT s.member_id INTO mid FROM members.session s WHERE s.token_hash = p_hash;
  SELECT * INTO a FROM ads.ad WHERE id = p_ad AND advertiser_id = me AND status IN ('draft', 'rejected') FOR UPDATE;
  IF NOT FOUND THEN RETURN NULL; END IF;
  bad := ads.policy_violations(a.headline, a.body);
  IF cardinality(bad) > 0 THEN RAISE EXCEPTION 'creative policy: %', array_to_string(bad, ', '); END IF;
  IF a.kind = 'project' AND a.rera_qr_asset IS NULL THEN RAISE EXCEPTION 'creative policy: a project ad needs the GujRERA QR image'; END IF;
  PERFORM set_config('atlas.actor', 'advertiser-member:' || mid, true);
  UPDATE ads.ad SET status = 'submitted', reject_reason = NULL WHERE id = p_ad;
  RETURN 'submitted';
END $$;

-- The banned-claim check and the "is this RERA number in our data" hint the builder shows as the advertiser types. Session required.
CREATE FUNCTION members.advertiser_policy_check(p_hash bytea, p_headline text, p_body text) RETURNS text[]
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
BEGIN
  IF members.my_advertiser(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN ads.policy_violations(p_headline, p_body);
END $$;

CREATE FUNCTION members.advertiser_rera_known(p_hash bytea, p_no text) RETURNS boolean
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
BEGIN
  IF members.my_advertiser(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN ads.is_verified('project', p_no, NULL);
END $$;

-- The advertiser's placements and their review/run state (the old dashboard).
CREATE FUNCTION members.advertiser_placements(p_hash bytea) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE me bigint := members.my_advertiser(p_hash);
BEGIN
  IF me IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN coalesce((SELECT jsonb_agg(row_to_json(r)::jsonb ORDER BY r."from" DESC, r.placement_id) FROM (
    SELECT p.id AS placement_id, p.page_path, p.slot, p.lane, lower(p.during) AS "from", upper(p.during) - 1 AS last_day,
           CASE WHEN p.killed_at IS NOT NULL OR a.killed_at IS NOT NULL THEN 'killed'
                WHEN p.paused THEN 'paused'
                WHEN upper(p.during) <= (now() AT TIME ZONE 'Asia/Kolkata')::date THEN 'ended'
                WHEN lower(p.during) > (now() AT TIME ZONE 'Asia/Kolkata')::date THEN 'scheduled'
                ELSE 'live' END AS state,
           a.id AS ad_id, a.headline, a.status AS ad_status, a.creative_format
    FROM ads.ad a JOIN ads.placement p ON p.ad_id = a.id WHERE a.advertiser_id = me) r), '[]'::jsonb);
END $$;

-- The A6 funnel for the session's advertiser over IST days p_from..p_to (at most 366): the same stages and rules as portal.my_funnel (0037).
CREATE FUNCTION members.advertiser_funnel(p_hash bytea, p_from date, p_to date) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE me bigint := members.my_advertiser(p_hash); today date := (now() AT TIME ZONE 'Asia/Kolkata')::date;
BEGIN
  IF me IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF p_from IS NULL OR p_to IS NULL OR p_from > p_to OR p_to - p_from >= 366 THEN RAISE EXCEPTION 'bad range' USING ERRCODE = '22023'; END IF;
  RETURN coalesce((SELECT jsonb_agg(row_to_json(f)::jsonb ORDER BY f.page_path, f.slot, f.placement_id) FROM (
    WITH pl AS (
      SELECT p.id, p.page_path, p.slot, p.ad_id, a.headline
      FROM ads.ad a JOIN ads.placement p ON p.ad_id = a.id
      WHERE a.advertiser_id = me AND p.during && daterange(p_from, p_to + 1)),
    rs AS (
      SELECT d.placement_id,
        coalesce(sum(d.n) FILTER (WHERE d.reason IN ('served', 'lost_rotation', 'capped', 'paced', 'excluded')), 0) AS eligible,
        coalesce(sum(d.n) FILTER (WHERE d.reason = 'served'), 0) AS served,
        coalesce(sum(d.n) FILTER (WHERE d.reason = 'measurable'), 0) AS measurable
      FROM ads.delivery_daily d WHERE d.day BETWEEN p_from AND p_to AND d.placement_id IN (SELECT id FROM pl) GROUP BY d.placement_id),
    ev AS (
      SELECT e.placement_id,
        count(*) FILTER (WHERE e.event_type = 'impression') AS viewable,
        count(*) FILTER (WHERE e.event_type = 'open') AS opens,
        count(*) FILTER (WHERE e.event_type = 'form_start') AS form_starts,
        count(*) FILTER (WHERE e.event_type = 'lead_submitted') AS leads
      FROM ads.ad_event e
      WHERE e.minute_bucket >= (p_from::timestamp AT TIME ZONE 'Asia/Kolkata') AND e.minute_bucket < ((p_to + 1)::timestamp AT TIME ZONE 'Asia/Kolkata')
        AND e.placement_id IN (SELECT id FROM pl) GROUP BY e.placement_id),
    pg AS (
      SELECT e.page_path, (min(e.minute_bucket) AT TIME ZONE 'Asia/Kolkata')::date AS first_day,
        count(*) FILTER (WHERE e.minute_bucket >= (((today) - 27)::timestamp AT TIME ZONE 'Asia/Kolkata')) AS last28
      FROM ads.ad_event e WHERE e.event_type = 'impression' AND e.page_path IN (SELECT page_path FROM pl) GROUP BY e.page_path)
    SELECT pl.id AS placement_id, pl.page_path, pl.slot, pl.ad_id, pl.headline,
           coalesce(rs.eligible, 0) AS eligible, coalesce(rs.served, 0) AS served, coalesce(rs.measurable, 0) AS measurable,
           coalesce(ev.viewable, 0) AS viewable, coalesce(ev.opens, 0) AS opens, coalesce(ev.form_starts, 0) AS form_starts,
           coalesce(ev.leads, 0) AS verified_leads, pg.first_day AS page_first_day,
           CASE WHEN pg.first_day IS NULL OR today - pg.first_day < 28 THEN NULL ELSE round(pg.last28 / 28.0, 1) END AS forecast_per_day
    FROM pl LEFT JOIN rs ON rs.placement_id = pl.id LEFT JOIN ev ON ev.placement_id = pl.id LEFT JOIN pg ON pg.page_path = pl.page_path) f), '[]'::jsonb);
END $$;

-- Every lead of the signed-in advertiser for the CSV export (the old /advertiser/leads.csv had no cap; this one stops at 50,000 rows).
CREATE FUNCTION members.advertiser_leads_export(p_hash bytea) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE me bigint := members.my_advertiser(p_hash);
BEGIN
  IF me IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN coalesce((SELECT jsonb_agg(jsonb_build_object('lead_id', l.id, 'received_at', l.received_at, 'headline', a.headline, 'page_path', p.page_path,
                     'status', l.status, 'notes', l.notes, 'follow_up', l.follow_up) ORDER BY l.received_at DESC, l.id DESC)
                   FROM (SELECT * FROM portal.lead_crm WHERE advertiser_id = me ORDER BY received_at DESC, id DESC LIMIT 50000) l
                   LEFT JOIN ads.ad a ON a.id = l.ad_id LEFT JOIN ads.placement p ON p.id = l.placement_id), '[]'::jsonb);
END $$;

REVOKE ALL ON FUNCTION members.advertiser_profile(bytea), members.advertiser_creative_get(bytea, bigint),
  members.advertiser_creative_save(bytea, bigint, text, text, text, text, text, text, text, text), members.advertiser_creative_submit(bytea, bigint),
  members.advertiser_policy_check(bytea, text, text), members.advertiser_rera_known(bytea, text), members.advertiser_placements(bytea),
  members.advertiser_funnel(bytea, date, date), members.advertiser_leads_export(bytea) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION members.advertiser_profile(bytea), members.advertiser_creative_get(bytea, bigint),
  members.advertiser_creative_save(bytea, bigint, text, text, text, text, text, text, text, text), members.advertiser_creative_submit(bytea, bigint),
  members.advertiser_policy_check(bytea, text, text), members.advertiser_rera_known(bytea, text), members.advertiser_placements(bytea),
  members.advertiser_funnel(bytea, date, date), members.advertiser_leads_export(bytea) TO atlas_public;
