-- Advertiser lead management (P1-5), 2026-12-10: search, filter, page and bulk status change over the signed-in advertiser's OWN leads.
-- Scoped ONLY by members.my_advertiser(session); no function takes an advertiser id. The rows carry exactly what members.advertiser_leads (0071) already
-- returns (time, creative, page, status, notes, follow-up): no name, phone or address is added or searchable. The search text matches the advertiser's own
-- notes, the creative headline and the page path.

CREATE FUNCTION members.advertiser_leads_search(p_hash bytea, p_q text, p_status text, p_ad bigint, p_from date, p_to date, p_limit int, p_offset int) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE adv bigint := members.my_advertiser(p_hash); q text := nullif(btrim(coalesce(p_q, '')), ''); pat text;
BEGIN
  IF adv IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF p_status IS NOT NULL AND p_status NOT IN ('new', 'contacted', 'site_visit', 'won', 'lost') THEN RAISE EXCEPTION 'bad status' USING ERRCODE = '22023'; END IF;
  IF p_limit IS NULL OR p_limit < 1 OR p_limit > 50000 OR p_offset IS NULL OR p_offset < 0 OR length(coalesce(q, '')) > 100 THEN RAISE EXCEPTION 'bad paging' USING ERRCODE = '22023'; END IF;
  pat := CASE WHEN q IS NULL THEN NULL ELSE '%' || replace(replace(replace(q, '\', '\\'), '%', '\%'), '_', '\_') || '%' END;
  RETURN (
    WITH hits AS (
      SELECT l.id, l.received_at, l.ad_id, a.headline, p.page_path, l.status, l.notes, l.follow_up
      FROM portal.lead_crm l LEFT JOIN ads.ad a ON a.id = l.ad_id LEFT JOIN ads.placement p ON p.id = l.placement_id
      WHERE l.advertiser_id = adv
        AND (p_status IS NULL OR l.status = p_status) AND (p_ad IS NULL OR l.ad_id = p_ad)
        AND (p_from IS NULL OR l.received_at >= (p_from::timestamp AT TIME ZONE 'Asia/Kolkata'))
        AND (p_to IS NULL OR l.received_at < ((p_to + 1)::timestamp AT TIME ZONE 'Asia/Kolkata'))
        AND (pat IS NULL OR l.notes ILIKE pat OR a.headline ILIKE pat OR p.page_path ILIKE pat)),
    pg AS (SELECT * FROM hits ORDER BY received_at DESC, id DESC LIMIT p_limit OFFSET p_offset)
    SELECT jsonb_build_object('total', (SELECT count(*) FROM hits),
      'leads', coalesce((SELECT jsonb_agg(jsonb_build_object('lead_id', id, 'received_at', received_at, 'ad_id', ad_id, 'headline', headline,
                         'page_path', page_path, 'status', status, 'notes', notes, 'follow_up', follow_up) ORDER BY received_at DESC, id DESC) FROM pg), '[]'::jsonb)));
END $$;

-- Set one status on up to 100 of the advertiser's own leads. Ids that are not theirs are skipped silently (counted as not updated), exactly like the
-- single update answers false. One members.audit row per lead whose status really changed (same shape as advertiser_lead_update). Returns the number changed.
CREATE FUNCTION members.advertiser_leads_bulk_status(p_hash bytea, p_ids bigint[], p_status text) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE adv bigint := members.my_advertiser(p_hash); mid bigint; n integer := 0; r record;
BEGIN
  IF adv IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF p_status NOT IN ('new', 'contacted', 'site_visit', 'won', 'lost') OR p_ids IS NULL OR cardinality(p_ids) < 1 OR cardinality(p_ids) > 100 THEN
    RAISE EXCEPTION 'bad bulk update' USING ERRCODE = '22023';
  END IF;
  SELECT s.member_id INTO mid FROM members.session s WHERE s.token_hash = p_hash;
  FOR r IN SELECT id, status FROM portal.lead_crm WHERE id = ANY (p_ids) AND advertiser_id = adv AND status IS DISTINCT FROM p_status ORDER BY id FOR UPDATE LOOP
    UPDATE portal.lead_crm SET status = p_status, updated_at = now() WHERE id = r.id;
    INSERT INTO members.audit(actor, action, target, detail) VALUES (mid, 'advertiser_lead_update', r.id,
      jsonb_build_object('from', r.status, 'to', p_status, 'notes_changed', false, 'follow_up_changed', false, 'bulk', true));
    n := n + 1;
  END LOOP;
  RETURN n;
END $$;

REVOKE ALL ON FUNCTION members.advertiser_leads_search(bytea, text, text, bigint, date, date, int, int), members.advertiser_leads_bulk_status(bytea, bigint[], text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION members.advertiser_leads_search(bytea, text, text, bigint, date, date, int, int), members.advertiser_leads_bulk_status(bytea, bigint[], text) TO atlas_public;
