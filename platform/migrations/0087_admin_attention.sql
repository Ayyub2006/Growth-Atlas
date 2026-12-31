-- What needs an admin now: ads waiting for review (oldest first), stale listing cities, and recent deliveries with a table that did not load cleanly.
-- Admin + fresh step-up. Counts and ids only.
CREATE FUNCTION members.admin_attention(p_hash bytea) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, ads, intake, ext_macpc, public, pg_temp AS $$
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN jsonb_build_object(
    'creatives_waiting', (SELECT count(*) FROM ads.ad WHERE status = 'submitted'),
    'oldest_waiting', (SELECT min(updated_at) FROM ads.ad WHERE status = 'submitted'),
    'stale_cities', coalesce((SELECT jsonb_agg(jsonb_build_object('city', city, 'days_old', d) ORDER BY d DESC) FROM (
        SELECT city, (current_date - max(last_seen)::date) AS d FROM ext_macpc.listing_detail WHERE city IS NOT NULL GROUP BY city HAVING (current_date - max(last_seen)::date) > 7) s), '[]'::jsonb),
    'problem_deliveries', coalesce((SELECT jsonb_agg(jsonb_build_object('id', id, 'problems', p) ORDER BY received_at DESC) FROM (
        SELECT d.id, d.received_at, count(*) AS p FROM intake.drop d JOIN intake.receipt r ON r.drop_id = d.id
         WHERE d.received_at > now() - interval '30 days' AND (r.status <> 'loaded' OR r.rows_loaded IS DISTINCT FROM r.rows_expected) GROUP BY d.id, d.received_at) s), '[]'::jsonb));
END $$;
REVOKE ALL ON FUNCTION members.admin_attention(bytea) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION members.admin_attention(bytea) TO atlas_public;
