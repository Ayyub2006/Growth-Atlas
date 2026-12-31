-- Data operations: how fresh is what we hold. Recent deliveries (with any table that did not load cleanly) and listing freshness per city.
-- Admin + fresh step-up. Counts, dates and ids only; no row content.
CREATE FUNCTION members.admin_data_ops(p_hash bytea) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, intake, ext_macpc, public, pg_temp AS $$
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN jsonb_build_object(
    'drops', coalesce((SELECT jsonb_agg(x ORDER BY x->>'received_at' DESC) FROM (
        SELECT jsonb_build_object('id', d.id, 'status', d.status, 'received_at', d.received_at, 'staged_at', d.staged_at,
               'tables', count(r.id), 'rows', coalesce(sum(r.rows_loaded), 0),
               'problems', count(r.id) FILTER (WHERE r.status <> 'loaded' OR r.rows_loaded IS DISTINCT FROM r.rows_expected)) x
          FROM intake.drop d LEFT JOIN intake.receipt r ON r.drop_id = d.id GROUP BY d.id ORDER BY d.received_at DESC LIMIT 25) s), '[]'::jsonb),
    'listing_total', (SELECT count(*) FROM ext_macpc.listing_detail),
    'listing_newest', (SELECT max(last_seen) FROM ext_macpc.listing_detail),
    'cities', coalesce((SELECT jsonb_agg(x ORDER BY (x->>'newest') ASC) FROM (
        SELECT jsonb_build_object('city', city, 'listings', count(*), 'usable', count(*) FILTER (WHERE usable), 'newest', max(last_seen),
               'days_old', (current_date - max(last_seen)::date)) x
          FROM ext_macpc.listing_detail WHERE city IS NOT NULL GROUP BY city) s), '[]'::jsonb));
END $$;
REVOKE ALL ON FUNCTION members.admin_data_ops(bytea) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION members.admin_data_ops(bytea) TO atlas_public;
