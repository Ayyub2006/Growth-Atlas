-- Global admin search: members (name or id), advertisers (name or id) and listings (title, city, locality). Admin + fresh step-up.
-- No email addresses and no contacts: members show name, role and status only.
CREATE FUNCTION members.admin_global_search(p_hash bytea, p_q text) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, ads, ext_macpc, public, pg_temp AS $$
DECLARE q text := btrim(coalesce(p_q, '')); pat text; n bigint;
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF char_length(q) < 2 THEN RETURN jsonb_build_object('members', '[]'::jsonb, 'advertisers', '[]'::jsonb, 'listings', '[]'::jsonb); END IF;
  pat := '%' || replace(replace(replace(q, '\', '\\'), '%', '\%'), '_', '\_') || '%';
  n := CASE WHEN q ~ '^[0-9]{1,15}$' THEN q::bigint END;
  RETURN jsonb_build_object(
    'members', coalesce((SELECT jsonb_agg(jsonb_build_object('id', id, 'name', display_name, 'role', role, 'status', status)) FROM (
        SELECT id, display_name, role, status FROM members.member WHERE display_name ILIKE pat OR id = n ORDER BY id DESC LIMIT 8) m), '[]'::jsonb),
    'advertisers', coalesce((SELECT jsonb_agg(jsonb_build_object('id', id, 'name', name, 'kind', kind, 'status', status)) FROM (
        SELECT id, name, kind, status FROM ads.advertiser WHERE name ILIKE pat OR id = n ORDER BY id DESC LIMIT 8) a), '[]'::jsonb),
    'listings', coalesce((SELECT jsonb_agg(jsonb_build_object('ref', ref, 'title', title, 'city', city, 'locality', locality, 'type', listing_type, 'source_id', source_id)) FROM (
        SELECT ref, title, city, locality, listing_type, source_id FROM ext_macpc.listing_detail
         WHERE title ILIKE pat OR locality ILIKE pat OR city ILIKE pat ORDER BY last_seen DESC NULLS LAST LIMIT 8) l), '[]'::jsonb));
END $$;
REVOKE ALL ON FUNCTION members.admin_global_search(bytea, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION members.admin_global_search(bytea, text) TO atlas_public;
