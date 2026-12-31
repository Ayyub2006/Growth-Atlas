-- Read-only staff role `analyst` (2026-12-11). Sees the console's read pages; changes nothing, reveals no contact, manages no member.
--   * members._admin(hash) is unchanged: full admin only (every writer, the contact reveal, member and role management, the audit log, the legacy portal gate).
--   * members._admin_ro(hash) is admin OR analyst with the same live-session, 30-minute authenticator step-up and active-member checks. It is used ONLY by the
--     pure-read functions below; a test pins that exact list, so a function can never drift onto it unseen.
--   * An analyst gets the same short (admin) session lifetime and the same authenticator enrolment as an admin. Promoting or demoting always clears the
--     authenticator and signs the person out everywhere. Last-admin protection counts admins only. Only an admin can grant the role.
ALTER TABLE members.member DROP CONSTRAINT member_role_check;
ALTER TABLE members.member ADD CONSTRAINT member_role_check CHECK (role IN ('member', 'advertiser', 'analyst', 'admin'));

CREATE FUNCTION members._admin_ro(p_hash bytea) RETURNS bigint
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
  SELECT m.id FROM members.session s JOIN members.member m ON m.id = s.member_id
  WHERE s.token_hash = p_hash AND s.expires_at > now() AND s.mfa_at > now() - interval '30 minutes' AND m.status = 'active' AND m.role IN ('admin', 'analyst');
$$;
REVOKE ALL ON FUNCTION members._admin_ro(bytea) FROM PUBLIC;

-- role management: admin only (members._admin), now able to grant analyst

-- (admin_creative_queue and admin_data_tables stay on the admin-only gate: no analyst route reaches them.)
-- The re-created bodies come from the live definitions; admin_attention, admin_data_ops and admin_global_search keep the pinned safe search_path of 0088.
-- pure-read functions moved onto the read-only gate (the exact list is pinned by tests/test_analyst_role.py)
CREATE OR REPLACE FUNCTION members.admin_attention(p_hash bytea)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO 'pg_catalog', 'members', 'public', 'pg_temp'
AS $function$
BEGIN
  IF members._admin_ro(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN jsonb_build_object(
    'creatives_waiting', (SELECT count(*) FROM ads.ad WHERE status = 'submitted'),
    'oldest_waiting', (SELECT min(updated_at) FROM ads.ad WHERE status = 'submitted'),
    'stale_cities', coalesce((SELECT jsonb_agg(jsonb_build_object('city', city, 'days_old', d) ORDER BY d DESC) FROM (
        SELECT city, (current_date - max(last_seen)::date) AS d FROM ext_macpc.listing_detail WHERE city IS NOT NULL GROUP BY city HAVING (current_date - max(last_seen)::date) > 7) s), '[]'::jsonb),
    'problem_deliveries', coalesce((SELECT jsonb_agg(jsonb_build_object('id', id, 'problems', p) ORDER BY received_at DESC) FROM (
        SELECT d.id, d.received_at, count(*) AS p FROM intake.drop d JOIN intake.receipt r ON r.drop_id = d.id
         WHERE d.received_at > now() - interval '30 days' AND (r.status <> 'loaded' OR r.rows_loaded IS DISTINCT FROM r.rows_expected) GROUP BY d.id, d.received_at) s), '[]'::jsonb));
END $function$;

CREATE OR REPLACE FUNCTION members.admin_coverage(p_hash bytea, p_city text)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO 'pg_catalog', 'members', 'public', 'pg_temp'
AS $function$
DECLARE cities jsonb; rows jsonb; qa jsonb; export jsonb; computed timestamptz;
BEGIN
  IF members._admin_ro(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  SELECT coalesce(jsonb_agg(n ORDER BY n), '[]'::jsonb) INTO cities FROM (SELECT DISTINCT c.name AS n FROM area c JOIN area l ON l.parent_id = c.id AND l.level = 'locality' WHERE c.level = 'city') x;
  IF NOT (cities ? p_city) THEN RETURN jsonb_build_object('cities', cities, 'known', false); END IF;
  SELECT coalesce(jsonb_agg(jsonb_build_object('ptype', pt.ptype, 'area_basis', ab.area_basis, 'localities_known', coalesce(g.known, 0),
      'localities_with_data', coalesce(g.with_data, 0), 'range', coalesce(g.range_n, 0), 'coming_soon', coalesce(g.coming_soon, 0),
      'updating', coalesce(g.updating, 0),
      'share_range_or_better', CASE WHEN coalesce(g.known, 0) > 0 THEN g.range_n::numeric / g.known ELSE 0 END,
      'gate_passed', coalesce(g.known, 0) > 0 AND g.range_n::numeric / g.known >= 0.4) ORDER BY pt.o, ab.o), '[]'::jsonb) INTO rows
    FROM (VALUES ('flat', 1), ('house', 2), ('plot', 3)) AS pt(ptype, o)
    CROSS JOIN (VALUES ('carpet', 1), ('built_up', 2), ('super_built_up', 3), ('unknown', 4)) AS ab(area_basis, o)
    LEFT JOIN (SELECT ptype, area_basis, count(*) known, count(*) FILTER (WHERE families_used > 0) with_data, count(*) FILTER (WHERE tier = 'range') range_n,
                      count(*) FILTER (WHERE tier = 'coming_soon') coming_soon, count(*) FILTER (WHERE tier NOT IN ('range', 'coming_soon')) updating
               FROM published.locality_card WHERE city = p_city GROUP BY 1, 2) g ON g.ptype = pt.ptype AND g.area_basis = ab.area_basis;
  SELECT max(computed_at) INTO computed FROM published.locality_card WHERE city = p_city;
  SELECT jsonb_build_object('projects', q.projects_in_district, 'matched', q.matched, 'unmatched_address', q.unmatched_address,
                            'ambiguous_address', q.ambiguous_address, 'no_address', q.no_address) INTO qa
    FROM city_address_qa q JOIN area c ON c.id = q.city_area_id WHERE c.name = p_city LIMIT 1;
  SELECT jsonb_build_object('rows_in_export', e.rows_in_export, 'site_reported', e.site_reported, 'as_of', e.as_of) INTO export
    FROM published.export_coverage e WHERE e.source = 'gujrera';
  RETURN jsonb_build_object('known', true, 'city', p_city, 'cities', cities, 'rows', rows, 'qa', qa, 'export', export, 'computed_at', computed);
END $function$;


CREATE OR REPLACE FUNCTION members.admin_data_ops(p_hash bytea)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO 'pg_catalog', 'members', 'public', 'pg_temp'
AS $function$
BEGIN
  IF members._admin_ro(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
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
END $function$;


CREATE OR REPLACE FUNCTION members.admin_expansion(p_hash bytea, p_area text)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO 'pg_catalog', 'members', 'public', 'pg_temp'
AS $function$
DECLARE fnd record; scope bigint[]; district_n bigint := 0; srcs jsonb := '[]'::jsonb;
  choices jsonb := coalesce((SELECT jsonb_agg(a.name ORDER BY a.name) FROM area a WHERE a.level IN ('state', 'city')), '[]'::jsonb);
BEGIN
  IF members._admin_ro(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  SELECT a.id, a.level::text AS level, a.name INTO fnd FROM area a
    WHERE a.level IN ('state', 'city') AND lower(a.name) = lower(p_area) ORDER BY a.level LIMIT 1;
  IF NOT FOUND THEN RETURN jsonb_build_object('choices', choices, 'found', NULL, 'sources', srcs); END IF;
  IF fnd.level = 'city' THEN scope := ARRAY[fnd.id];
  ELSE scope := ARRAY(SELECT a.id FROM area a WHERE a.parent_id = fnd.id); END IF;
  SELECT count(*) INTO district_n FROM gujrera_latest g JOIN district_alias da ON da.norm = g.fields ->> 'district_norm'
    JOIN area d ON d.id = da.area_id
    WHERE CASE WHEN fnd.level = 'state' THEN d.parent_id = fnd.id ELSE d.name = fnd.name END;
  SELECT coalesce(jsonb_agg(jsonb_build_object('id', s.id, 'measure', s.measure_type::text, 'enabled', s.enabled,
      'records', coalesce(sn.n, 0) + coalesce(en.n, 0) + CASE WHEN s.id = 'gujrera' THEN district_n ELSE 0 END,
      'last_ok', (SELECT max(created_at) FROM import_ledger WHERE source_id = s.id AND outcome = 'committed'),
      'route', (SELECT route FROM import_ledger WHERE source_id = s.id AND outcome = 'committed' ORDER BY created_at DESC LIMIT 1),
      'last_fail', (SELECT max(created_at) FROM import_ledger WHERE source_id = s.id AND outcome IN ('failed', 'blocked')),
      'fail_reason', (SELECT reason FROM import_ledger WHERE source_id = s.id AND outcome IN ('failed', 'blocked') ORDER BY created_at DESC LIMIT 1))
      ORDER BY s.id), '[]'::jsonb) INTO srcs
    FROM source_registry s
    LEFT JOIN (SELECT source_id, count(*) n FROM series_point WHERE area_id = ANY(scope || fnd.id) GROUP BY 1) sn ON sn.source_id = s.id
    LEFT JOIN (SELECT e.source_id, count(*) n FROM entity e JOIN area l ON l.id = e.area_id WHERE l.parent_id = ANY(scope) GROUP BY 1) en ON en.source_id = s.id;
  RETURN jsonb_build_object('choices', choices, 'found', jsonb_build_object('id', fnd.id, 'level', fnd.level, 'name', fnd.name), 'sources', srcs);
END $function$;

CREATE OR REPLACE FUNCTION members.admin_global_search(p_hash bytea, p_q text)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO 'pg_catalog', 'members', 'public', 'pg_temp'
AS $function$
DECLARE q text := btrim(coalesce(p_q, '')); pat text; n bigint;
BEGIN
  IF members._admin_ro(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF char_length(q) < 2 THEN RETURN jsonb_build_object('members', '[]'::jsonb, 'advertisers', '[]'::jsonb, 'listings', '[]'::jsonb); END IF;
  pat := '%' || replace(replace(replace(q, '\', '\\'), '%', '\%'), '_', '\_') || '%';
  n := CASE WHEN q ~ '^[0-9]{1,15}$' THEN q::bigint END;
  RETURN jsonb_build_object(
    'members', CASE WHEN members._admin(p_hash) IS NULL THEN '[]'::jsonb ELSE coalesce((SELECT jsonb_agg(jsonb_build_object('id', id, 'name', display_name, 'role', role, 'status', status)) FROM (
        SELECT id, display_name, role, status FROM members.member WHERE display_name ILIKE pat OR id = n ORDER BY id DESC LIMIT 8) m), '[]'::jsonb) END,
    'advertisers', coalesce((SELECT jsonb_agg(jsonb_build_object('id', id, 'name', name, 'kind', kind, 'status', status)) FROM (
        SELECT id, name, kind, status FROM ads.advertiser WHERE name ILIKE pat OR id = n ORDER BY id DESC LIMIT 8) a), '[]'::jsonb),
    'listings', coalesce((SELECT jsonb_agg(jsonb_build_object('ref', ref, 'title', title, 'city', city, 'locality', locality, 'type', listing_type, 'source_id', source_id)) FROM (
        SELECT ref, title, city, locality, listing_type, source_id FROM ext_macpc.listing_detail
         WHERE title ILIKE pat OR locality ILIKE pat OR city ILIKE pat ORDER BY last_seen DESC NULLS LAST LIMIT 8) l), '[]'::jsonb));
END $function$;

CREATE OR REPLACE FUNCTION members.admin_import_group(p_hash bytea, p_batch uuid, p_group text)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO 'pg_catalog', 'members', 'public', 'pg_temp'
AS $function$
DECLARE n bigint;
BEGIN
  IF members._admin_ro(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF NOT EXISTS (SELECT 1 FROM import_ledger WHERE batch_id = p_batch) THEN RETURN NULL; END IF;
  SELECT count(*) INTO n FROM staging_row WHERE batch_id = p_batch AND verdict = p_group;
  RETURN jsonb_build_object('truncated', n > 100000, 'rows', coalesce((SELECT jsonb_agg(jsonb_build_object('row_no', s.row_no, 'raw', s.raw, 'reason', s.norm ->> 'reason') ORDER BY s.row_no)
    FROM (SELECT row_no, raw, norm FROM staging_row WHERE batch_id = p_batch AND verdict = p_group ORDER BY row_no LIMIT 100000) s), '[]'::jsonb));
END $function$;

CREATE OR REPLACE FUNCTION members.admin_import_report(p_hash bytea, p_batch uuid)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO 'pg_catalog', 'members', 'public', 'pg_temp'
AS $function$
DECLARE l import_ledger%ROWTYPE; c jsonb; held jsonb;
BEGIN
  IF members._admin_ro(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  SELECT * INTO l FROM import_ledger WHERE batch_id = p_batch;
  IF NOT FOUND THEN RETURN NULL; END IF;
  SELECT coalesce(jsonb_object_agg(verdict, n), '{}'::jsonb) INTO c FROM (SELECT verdict, count(*) n FROM staging_row WHERE batch_id = p_batch GROUP BY 1) v;
  SELECT coalesce(jsonb_object_agg(coalesce(r, ''), n), '{}'::jsonb) INTO held
    FROM (SELECT norm ->> 'reason' r, count(*) n FROM staging_row WHERE batch_id = p_batch AND verdict = 'held' GROUP BY 1) h;
  RETURN jsonb_build_object(
    'batch', jsonb_build_object('batch_id', l.batch_id, 'source_id', l.source_id, 'outcome', l.outcome, 'reason', l.reason, 'as_of', l.as_of,
      'date_basis', l.date_basis, 'sha', l.file_sha256, 'operator', l.operator, 'created_at', l.created_at, 'rows_in', l.rows_in,
      'evidence_note', l.evidence_note, 'acquired_at', l.acquired_at),
    'rep', jsonb_build_object('rows_in', l.rows_in, 'blocked_reason', CASE WHEN l.outcome = 'blocked' THEN l.reason END, 'reobserved', l.reobserved,
      'exact_dupes', CASE WHEN l.outcome = 'blocked' THEN 0 ELSE coalesce((c ->> 'exact_dupe')::int, 0) END,
      'already_present', CASE WHEN l.outcome = 'blocked' THEN 0 ELSE coalesce((c ->> 'present')::int, 0) END,
      'versioned', CASE WHEN l.outcome = 'blocked' THEN 0 ELSE coalesce((c ->> 'version')::int, 0) END,
      'held', CASE WHEN l.outcome = 'blocked' THEN 0 ELSE coalesce((c ->> 'held')::int, 0) END,
      'quarantined', CASE WHEN l.outcome = 'blocked' THEN 0 ELSE coalesce((c ->> 'quarantined')::int, 0) END,
      'linked', CASE WHEN l.outcome = 'blocked' THEN 0 ELSE coalesce((c ->> 'linked')::int, 0) END,
      'to_insert', CASE WHEN l.outcome = 'blocked' THEN 0 ELSE coalesce((c ->> 'new')::int, 0) + coalesce((c ->> 'linked')::int, 0) END,
      'held_reasons', CASE WHEN l.outcome = 'blocked' THEN '{}'::jsonb ELSE held END));
END $function$;

CREATE OR REPLACE FUNCTION members.admin_ledger(p_hash bytea, p_source text DEFAULT ''::text)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO 'pg_catalog', 'members', 'public', 'pg_temp'
AS $function$
BEGIN
  IF members._admin_ro(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN coalesce((SELECT jsonb_agg(jsonb_build_object('batch_id', l.batch_id, 'source_id', l.source_id, 'outcome', l.outcome, 'reason', l.reason,
            'sha', l.file_sha256, 'as_of', l.as_of, 'date_basis', l.date_basis, 'rows_in', l.rows_in, 'inserted', l.inserted,
            'quarantined', l.quarantined, 'held', l.held, 'operator', l.operator, 'created_at', l.created_at) ORDER BY l.created_at DESC)
          FROM (SELECT * FROM import_ledger i WHERE (coalesce(p_source, '') = '' OR i.source_id = p_source) ORDER BY i.created_at DESC LIMIT 200) l),
    '[]'::jsonb);
END $function$;

CREATE OR REPLACE FUNCTION members.admin_listing_facets(p_hash bytea)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO 'pg_catalog', 'members', 'public', 'pg_temp'
AS $function$
BEGIN
  IF members._admin_ro(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN jsonb_build_object(
    'total', (SELECT count(*) FROM ext_macpc.listing_detail),
    'with_contacts', (SELECT count(DISTINCT lkey) FROM pii.listing_contact),
    'cities', coalesce((SELECT jsonb_agg(x ORDER BY x->>'n' DESC) FROM (SELECT jsonb_build_object('city', city, 'n', count(*)) x FROM ext_macpc.listing_detail WHERE city IS NOT NULL GROUP BY city ORDER BY count(*) DESC LIMIT 60) s), '[]'::jsonb),
    'types', coalesce((SELECT jsonb_agg(DISTINCT listing_type) FROM ext_macpc.listing_detail), '[]'::jsonb),
    'sources', coalesce((SELECT jsonb_agg(DISTINCT source_id) FROM ext_macpc.listing_detail), '[]'::jsonb),
    'bhks', coalesce((SELECT jsonb_agg(b ORDER BY b) FROM (SELECT DISTINCT bhk AS b FROM ext_macpc.listing_detail WHERE bhk IS NOT NULL) t), '[]'::jsonb));
END $function$;

CREATE OR REPLACE FUNCTION members.admin_listing_search(p_hash bytea, p_q text DEFAULT ''::text, p_city text DEFAULT ''::text, p_type text DEFAULT ''::text, p_source text DEFAULT ''::text, p_min numeric DEFAULT NULL::numeric, p_max numeric DEFAULT NULL::numeric, p_bhk text DEFAULT ''::text, p_usable text DEFAULT ''::text, p_sort text DEFAULT 'recent'::text, p_limit integer DEFAULT 50, p_offset integer DEFAULT 0)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO 'pg_catalog', 'members', 'public', 'pg_temp'
AS $function$
DECLARE out jsonb; lim int := LEAST(GREATEST(coalesce(p_limit, 50), 1), 200);
BEGIN
  IF members._admin_ro(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  WITH f AS (
    SELECT d.* FROM ext_macpc.listing_detail d
    WHERE (coalesce(p_city, '') = '' OR lower(d.city) = lower(p_city))
      AND (coalesce(p_type, '') = '' OR d.listing_type = p_type)
      AND (coalesce(p_source, '') = '' OR d.source_id = p_source)
      AND (p_min IS NULL OR d.price_inr >= p_min) AND (p_max IS NULL OR d.price_inr <= p_max)
      AND (coalesce(p_bhk, '') = '' OR d.bhk = p_bhk)
      AND (coalesce(p_usable, '') = '' OR d.usable = (p_usable = 'yes'))
      AND (coalesce(p_q, '') = '' OR to_tsvector('simple', coalesce(d.title, '') || ' ' || coalesce(d.locality, '')) @@ plainto_tsquery('simple', p_q)
           OR d.native_id = p_q OR d.ref = p_q))
  SELECT jsonb_build_object('total', (SELECT count(*) FROM f), 'rows', coalesce((SELECT jsonb_agg(q.r ORDER BY q.o) FROM (
    SELECT jsonb_build_object('ref', l.ref, 'source_id', l.source_id, 'listing_type', l.listing_type, 'city', l.city, 'locality', l.locality,
        'property_type', l.property_type, 'title', l.title, 'price_inr', l.price_inr, 'price_per_sqft', l.price_per_sqft, 'area_sqft', l.area_sqft,
        'bhk', l.bhk, 'usable', l.usable, 'last_seen', l.last_seen,
        'contacts', (SELECT count(*) FROM pii.listing_contact c WHERE c.lkey = l.lkey)) AS r,
      row_number() OVER (ORDER BY CASE p_sort WHEN 'price_asc' THEN l.price_inr END ASC NULLS LAST, CASE p_sort WHEN 'price_desc' THEN l.price_inr END DESC NULLS LAST,
        l.last_seen DESC NULLS LAST, l.ref) AS o
    FROM f l ORDER BY o LIMIT lim OFFSET greatest(coalesce(p_offset, 0), 0)) q), '[]'::jsonb)) INTO out;
  RETURN out;
END $function$;

CREATE OR REPLACE FUNCTION members.admin_review(p_hash bytea, p_q text DEFAULT ''::text)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO 'pg_catalog', 'members', 'public', 'pg_temp'
AS $function$
DECLARE pat text := '%' || replace(replace(replace(coalesce(p_q, ''), '\', '\\'), '%', '\%'), '_', '\_') || '%';
BEGIN
  IF members._admin_ro(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN jsonb_build_object(
    'total', (SELECT count(*) FROM locality_review),
    'rows', coalesce((SELECT jsonb_agg(jsonb_build_object('raw_name', r.raw_name, 'city_area_id', r.city_area_id, 'city', c.name,
              'source_id', r.source_id, 'first_seen', r.first_seen) ORDER BY r.first_seen DESC, r.raw_name)
            FROM (SELECT * FROM locality_review x WHERE x.raw_name ILIKE pat ORDER BY x.first_seen DESC, x.raw_name LIMIT 200) r
            LEFT JOIN area c ON c.id = r.city_area_id), '[]'::jsonb),
    'names', coalesce((SELECT jsonb_agg(jsonb_build_object('parent_id', a.parent_id, 'name', a.name) ORDER BY a.name)
            FROM area a WHERE a.level = 'locality' AND a.parent_id IN (SELECT DISTINCT city_area_id FROM locality_review WHERE raw_name ILIKE pat)), '[]'::jsonb));
END $function$;

CREATE OR REPLACE FUNCTION members.admin_sources(p_hash bytea)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO 'pg_catalog', 'members', 'public', 'pg_temp'
AS $function$
DECLARE refresh jsonb;
BEGIN
  IF members._admin_ro(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  SELECT jsonb_build_object('status', r.status, 'requested_at', r.requested_at, 'finished_at', r.finished_at, 'reason', r.reason,
                            'changed_pages', r.changed_pages) INTO refresh FROM publish_run r ORDER BY r.id DESC LIMIT 1;
  RETURN jsonb_build_object('refresh', refresh, 'sources', coalesce((SELECT jsonb_agg(jsonb_build_object('id', s.id, 'family', s.origin_family,
            'measure', s.measure_type::text, 'enabled', s.enabled, 'has_mapping', s.routes ? 'mapping',
            'last_committed', (SELECT max(created_at) FROM import_ledger l WHERE l.source_id = s.id AND l.outcome = 'committed')) ORDER BY s.id)
          FROM source_registry s), '[]'::jsonb));
END $function$;

CREATE OR REPLACE FUNCTION members.admin_set_role(p_hash bytea, p_target bigint, p_role text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE actor bigint := members._admin(p_hash); was text;
BEGIN
  IF actor IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF p_role NOT IN ('member', 'analyst', 'admin') OR p_target = actor THEN RETURN false; END IF;
  PERFORM 1 FROM members.member WHERE role = 'admin' AND status = 'active' ORDER BY id FOR UPDATE;
  SELECT role INTO was FROM members.member WHERE id = p_target AND status = 'active';
  IF was IS NULL OR was = p_role THEN RETURN false; END IF;
  IF was = 'admin' AND (SELECT count(*) FROM members.member WHERE role = 'admin' AND status = 'active') <= 1 THEN RETURN false; END IF;
  UPDATE members.member SET role = p_role, advertiser_id = NULL, totp_secret_enc = NULL, totp_confirmed_at = NULL, totp_last_step = NULL, totp_enrol_session = NULL,
         totp_enrol_until = CASE WHEN p_role IN ('admin', 'analyst') THEN now() + interval '2 hours' END
   WHERE id = p_target;
  DELETE FROM members.session WHERE member_id = p_target;
  INSERT INTO members.audit(actor, action, target, detail) VALUES (actor, 'set_role', p_target, jsonb_build_object('role', p_role, 'was', was));
  RETURN true;
END $$;

CREATE OR REPLACE FUNCTION members.cli_set_role(p_email text, p_role text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE mid bigint;
BEGIN
  IF p_role NOT IN ('member', 'analyst', 'admin') THEN RETURN false; END IF;
  UPDATE members.member SET role = p_role, advertiser_id = NULL, totp_secret_enc = NULL, totp_confirmed_at = NULL, totp_last_step = NULL, totp_enrol_session = NULL,
         totp_enrol_until = CASE WHEN p_role IN ('admin', 'analyst') THEN now() + interval '2 hours' END
   WHERE email_hash = hmac(pii._norm('email', p_email), pii._key(), 'sha256') AND status = 'active' RETURNING id INTO mid;
  IF mid IS NULL THEN RETURN false; END IF;
  DELETE FROM members.session WHERE member_id = mid;
  INSERT INTO members.audit(actor, action, target, detail) VALUES (NULL, 'cli_set_role', mid, jsonb_build_object('role', p_role));
  RETURN true;
END $$;

-- session lifetime and authenticator enrolment / step-up apply to both staff roles
CREATE OR REPLACE FUNCTION members.login_ok(p_member bigint, p_email text, p_session_hash bytea, p_ip_hash bytea, p_ttl interval, p_admin_ttl interval) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE r text;
BEGIN
  SELECT role INTO r FROM members.member WHERE id = p_member AND status = 'active';
  IF r IS NULL THEN RAISE EXCEPTION 'member not active'; END IF;
  INSERT INTO members.session(token_hash, member_id, expires_at, ip_hash)
  VALUES (p_session_hash, p_member, now() + CASE WHEN r IN ('admin', 'analyst') THEN p_admin_ttl ELSE p_ttl END, p_ip_hash);
  UPDATE members.member SET last_login_at = now() WHERE id = p_member;
  DELETE FROM members.attempt WHERE kind = 'login_email' AND key_hash = hmac(pii._norm('email', p_email), pii._key(), 'sha256');
  DELETE FROM members.session WHERE member_id = p_member AND expires_at < now();
  INSERT INTO members.audit(actor, action, target) VALUES (p_member, 'login', p_member);
END $$;

CREATE OR REPLACE FUNCTION members.totp_begin(p_hash bytea, p_secret_hex text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE mid bigint;
BEGIN
  IF p_secret_hex !~ '^[0-9a-f]{20,64}$' THEN RETURN false; END IF;
  SELECT m.id INTO mid FROM members.session s JOIN members.member m ON m.id = s.member_id
  WHERE s.token_hash = p_hash AND s.expires_at > now() AND m.status = 'active' AND m.role IN ('admin', 'analyst') AND m.totp_confirmed_at IS NULL
    AND m.totp_enrol_until > now() AND (m.totp_enrol_session IS NULL OR m.totp_enrol_session = p_hash)
  FOR UPDATE OF m;
  IF mid IS NULL THEN RETURN false; END IF;
  UPDATE members.member SET totp_secret_enc = pgp_sym_encrypt(p_secret_hex, pii._key()), totp_enrol_session = p_hash WHERE id = mid;
  RETURN true;
END $$;

CREATE OR REPLACE FUNCTION members.totp_verify(p_hash bytea, p_code text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE mid bigint; k bytea; last_step bigint; cur bigint := floor(extract(epoch FROM now()) / 30)::bigint; st bigint; n int;
BEGIN
  SELECT m.id INTO mid FROM members.session s JOIN members.member m ON m.id = s.member_id
  WHERE s.token_hash = p_hash AND s.expires_at > now() AND m.status = 'active' AND m.role IN ('admin', 'analyst') AND m.totp_secret_enc IS NOT NULL;
  IF mid IS NULL THEN RETURN 'none'; END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended(mid::text, 17));
  SELECT decode(pgp_sym_decrypt(totp_secret_enc, pii._key()), 'hex'), totp_last_step INTO k, last_step FROM members.member WHERE id = mid;
  SELECT count(*) INTO n FROM members.attempt WHERE kind = 'totp' AND key_hash = int8send(mid) AND at > now() - interval '15 minutes';
  IF n >= 5 THEN RETURN 'limited'; END IF;
  FOR st IN cur - 1 .. cur + 1 LOOP
    IF p_code ~ '^[0-9]{6}$' AND members._totp(k, st) = p_code AND st > coalesce(last_step, -1) THEN
      UPDATE members.member SET totp_last_step = st, totp_confirmed_at = coalesce(totp_confirmed_at, now()), totp_enrol_until = NULL, totp_enrol_session = NULL WHERE id = mid;
      UPDATE members.session SET mfa_at = now() WHERE token_hash = p_hash;
      DELETE FROM members.attempt WHERE kind = 'totp' AND key_hash = int8send(mid);
      INSERT INTO members.audit(actor, action, target) VALUES (mid, 'admin_step_up', mid);
      RETURN 'ok';
    END IF;
  END LOOP;
  INSERT INTO members.attempt(kind, key_hash) VALUES ('totp', int8send(mid));
  RETURN 'bad';
END $$;

-- the listing detail: an analyst gets everything EXCEPT contacts (contacts stay admin-only; the page says they are hidden)
CREATE OR REPLACE FUNCTION members.admin_listing_get(p_hash bytea, p_ref text) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE d ext_macpc.listing_detail; full_admin boolean;
BEGIN
  IF members._admin_ro(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  full_admin := members._admin(p_hash) IS NOT NULL;
  SELECT * INTO d FROM ext_macpc.listing_detail WHERE ref = p_ref;
  IF NOT FOUND THEN RETURN NULL; END IF;
  RETURN jsonb_build_object('listing', to_jsonb(d) - 'loaded_at' - 'lkey',
    'history', coalesce((SELECT jsonb_agg(jsonb_build_object('on', o.observed_on, 'price_inr', o.price_inr, 'area_sqft', o.area_sqft) ORDER BY o.observed_on)
                          FROM ext_macpc.listing_observation o WHERE o.lkey = d.lkey), '[]'::jsonb),
    'contacts_hidden', NOT full_admin,
    'contacts', CASE WHEN full_admin THEN coalesce((SELECT jsonb_agg(jsonb_build_object('id', c.id, 'kind', c.kind, 'name', c.contact_name, 'role', c.contact_role,
                          'company', c.company_name, 'agent_reg_no', c.agent_reg_no, 'observed_at', c.observed_at) ORDER BY c.id)
                          FROM pii.listing_contact c WHERE c.lkey = d.lkey), '[]'::jsonb) ELSE '[]'::jsonb END);
END $$;
