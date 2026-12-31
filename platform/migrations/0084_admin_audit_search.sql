-- Audit-log explorer: one searchable, paged view over the three append-only logs (admin writes, ads, members).
-- Admin + fresh step-up. Rows carry the log name, time, actor, action/route, target and the (already vetted) detail; the route redacts detail again.
CREATE FUNCTION members.admin_audit_search(p_hash bytea, p_log text, p_q text, p_from timestamptz, p_to timestamptz, p_limit int, p_offset int)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, ads, public, pg_temp AS $$
DECLARE out jsonb;
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF p_log NOT IN ('all', 'admin', 'ads', 'members') THEN RAISE EXCEPTION 'bad log' USING ERRCODE = '22023'; END IF;
  WITH u AS (
    SELECT 'admin'::text AS log, l.id, l.at, l.actor_member_id::text AS actor, l.route AS action, l.target, l.detail
      FROM members.admin_write_log l WHERE p_log IN ('all', 'admin')
    UNION ALL
    SELECT 'ads', a.id, a.at, a.actor, a.action, a.scope || ':' || a.target_id, a.detail
      FROM ads.audit_log a WHERE p_log IN ('all', 'ads')
    UNION ALL
    SELECT 'members', m.id, m.at, m.actor::text, m.action, m.target::text, m.detail
      FROM members.audit m WHERE p_log IN ('all', 'members')
  ), f AS (
    SELECT * FROM u
     WHERE (p_from IS NULL OR at >= p_from) AND (p_to IS NULL OR at < p_to)
       AND (coalesce(p_q, '') = '' OR action ILIKE '%' || p_q || '%' OR coalesce(target, '') ILIKE '%' || p_q || '%' OR coalesce(actor, '') = p_q)
  ), page AS (SELECT * FROM f ORDER BY at DESC, id DESC LIMIT least(greatest(p_limit, 1), 500) OFFSET greatest(p_offset, 0))
  SELECT jsonb_build_object('total', (SELECT count(*) FROM f),
    'rows', coalesce((SELECT jsonb_agg(jsonb_build_object('log', log, 'at', at, 'actor', actor, 'action', action, 'target', target, 'detail', detail) ORDER BY at DESC, id DESC) FROM page), '[]'::jsonb))
    INTO out;
  RETURN out;
END $$;
REVOKE ALL ON FUNCTION members.admin_audit_search(bytea, text, text, timestamptz, timestamptz, int, int) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION members.admin_audit_search(bytea, text, text, timestamptz, timestamptz, int, int) TO atlas_public;
