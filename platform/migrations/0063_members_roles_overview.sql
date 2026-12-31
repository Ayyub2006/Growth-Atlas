-- Console (2026-12-01): a third role, `advertiser`, and the admin overview (live numbers for the Growth Atlas console dashboard).
ALTER TABLE members.member DROP CONSTRAINT IF EXISTS member_role_check;
ALTER TABLE members.member ADD CONSTRAINT member_role_check CHECK (role IN ('member', 'advertiser', 'admin'));

-- role: member | advertiser | admin (an advertiser sees the advertiser area; only an admin passes _admin()). Same safeguards as before.
CREATE OR REPLACE FUNCTION members.admin_set_role(p_hash bytea, p_target bigint, p_role text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE actor bigint := members._admin(p_hash); was text;
BEGIN
  IF actor IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF p_role NOT IN ('member', 'advertiser', 'admin') OR p_target = actor THEN RETURN false; END IF;
  PERFORM 1 FROM members.member WHERE role = 'admin' AND status = 'active' ORDER BY id FOR UPDATE;
  SELECT role INTO was FROM members.member WHERE id = p_target AND status = 'active';
  IF was IS NULL OR was = p_role THEN RETURN false; END IF;
  IF was = 'admin' AND (SELECT count(*) FROM members.member WHERE role = 'admin' AND status = 'active') <= 1 THEN RETURN false; END IF;
  UPDATE members.member SET role = p_role, totp_secret_enc = NULL, totp_confirmed_at = NULL, totp_last_step = NULL, totp_enrol_session = NULL,
         totp_enrol_until = CASE WHEN p_role = 'admin' THEN now() + interval '2 hours' END
   WHERE id = p_target;
  DELETE FROM members.session WHERE member_id = p_target;
  INSERT INTO members.audit(actor, action, target, detail) VALUES (actor, 'set_role', p_target, jsonb_build_object('role', p_role, 'was', was));
  RETURN true;
END $$;

CREATE OR REPLACE FUNCTION members.cli_set_role(p_email text, p_role text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE mid bigint;
BEGIN
  IF p_role NOT IN ('member', 'advertiser', 'admin') THEN RETURN false; END IF;
  UPDATE members.member SET role = p_role, totp_secret_enc = NULL, totp_confirmed_at = NULL, totp_last_step = NULL, totp_enrol_session = NULL,
         totp_enrol_until = CASE WHEN p_role = 'admin' THEN now() + interval '2 hours' END
   WHERE email_hash = hmac(pii._norm('email', p_email), pii._key(), 'sha256') AND status = 'active' RETURNING id INTO mid;
  IF mid IS NULL THEN RETURN false; END IF;
  DELETE FROM members.session WHERE member_id = mid;
  INSERT INTO members.audit(actor, action, target, detail) VALUES (NULL, 'cli_set_role', mid, jsonb_build_object('role', p_role));
  RETURN true;
END $$;
REVOKE ALL ON FUNCTION members.cli_set_role(text, text) FROM PUBLIC;

-- Live numbers for the console dashboard. Admin + live session + fresh authenticator step-up, checked here. Counts and names of datasets only: no address, no visitor id.
CREATE FUNCTION members.admin_overview(p_hash bytea) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN jsonb_build_object(
    'generated_at', now(),
    'members', (SELECT jsonb_build_object(
        'total', count(*), 'admins', count(*) FILTER (WHERE role = 'admin'), 'advertisers', count(*) FILTER (WHERE role = 'advertiser'),
        'disabled', count(*) FILTER (WHERE status = 'disabled'), 'new_7d', count(*) FILTER (WHERE created_at > now() - interval '7 days'),
        'new_30d', count(*) FILTER (WHERE created_at > now() - interval '30 days'), 'active_7d', count(*) FILTER (WHERE last_login_at > now() - interval '7 days'))
      FROM members.member),
    'traffic', jsonb_build_object(
      'views_7d', (SELECT count(*) FROM analytics.event WHERE event_type = 'page_view' AND NOT is_bot AND day >= current_date - 6),
      'visitors_7d', (SELECT count(DISTINCT visitor_hash) FROM analytics.event WHERE event_type = 'page_view' AND NOT is_bot AND day >= current_date - 6),
      'by_day', coalesce((SELECT jsonb_agg(jsonb_build_object('day', d, 'views', v) ORDER BY d)
                          FROM (SELECT day AS d, count(*) AS v FROM analytics.event WHERE event_type = 'page_view' AND NOT is_bot AND day >= current_date - 13 GROUP BY day) t), '[]'::jsonb),
      'top_pages', coalesce((SELECT jsonb_agg(jsonb_build_object('path', p, 'views', v) ORDER BY v DESC)
                          FROM (SELECT page_path AS p, count(*) AS v FROM analytics.event WHERE event_type = 'page_view' AND NOT is_bot AND day >= current_date - 6
                                GROUP BY page_path ORDER BY count(*) DESC LIMIT 8) t), '[]'::jsonb),
      'js_errors_7d', (SELECT count(*) FROM analytics.event WHERE event_type = 'js_error' AND NOT is_bot AND day >= current_date - 6)),
    'data', jsonb_build_object(
      'datasets', coalesce((SELECT jsonb_agg(jsonb_build_object('id', id, 'title', title, 'as_of', as_of) ORDER BY id) FROM published.dataset_catalog), '[]'::jsonb),
      'drops', coalesce((SELECT jsonb_agg(jsonb_build_object('id', id, 'status', status, 'received_at', received_at, 'tables', tables, 'rows', rows) ORDER BY received_at DESC)
                         FROM (SELECT d.id, d.status, d.received_at, count(r.id) AS tables, coalesce(sum(r.rows_loaded), 0) AS rows
                               FROM intake.drop d LEFT JOIN intake.receipt r ON r.drop_id = d.id GROUP BY d.id, d.status, d.received_at ORDER BY d.received_at DESC LIMIT 8) t), '[]'::jsonb),
      'city_listings', (SELECT jsonb_build_object('cities', count(DISTINCT city), 'listings_used', coalesce(sum(rows_used), 0)) FROM published.city_listing_coverage),
      'imports_30d', coalesce((SELECT jsonb_object_agg(outcome, n) FROM (SELECT outcome, count(*) AS n FROM public.import_ledger WHERE created_at > now() - interval '30 days' GROUP BY outcome) t), '{}'::jsonb)),
    'ads', jsonb_build_object(
      'advertisers', (SELECT count(*) FROM ads.advertiser),
      'ads_by_status', coalesce((SELECT jsonb_object_agg(status, n) FROM (SELECT status, count(*) AS n FROM ads.ad GROUP BY status) t), '{}'::jsonb),
      'live_placements', (SELECT count(*) FROM ads.placement WHERE during @> current_date AND NOT paused AND killed_at IS NULL),
      'leads', (SELECT count(*) FROM portal.lead_crm)));
END $$;
REVOKE ALL ON FUNCTION members.admin_overview(bytea) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION members.admin_overview(bytea) TO atlas_public;
