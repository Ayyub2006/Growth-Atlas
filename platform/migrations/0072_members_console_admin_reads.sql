-- Console parity, slice A (2026-12-07): the old admin's READ pages as signed-in console reads.
-- Every function takes the session token hash, re-checks in the database that it is a live admin with a step-up under 30 minutes old
-- (members._admin, 42501 otherwise), and returns exactly what the old page showed. Nothing here reads a lead, a contact table or a
-- member address; the import report reads staging_row.raw only (mapped, contact-free columns, redacted at stage time) and counts.
-- Read-only: no INSERT/UPDATE/DELETE anywhere in this file's functions.

-- The gate for reads that are computed outside SQL (the Lighthouse results are files, not rows).
CREATE FUNCTION members.admin_read_gate(p_hash bytea) RETURNS boolean
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN true;
END $$;

-- Import ledger: newest 200, optionally one source (old GET /admin/ledger).
CREATE FUNCTION members.admin_ledger(p_hash bytea, p_source text DEFAULT '') RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN coalesce((SELECT jsonb_agg(jsonb_build_object('batch_id', l.batch_id, 'source_id', l.source_id, 'outcome', l.outcome, 'reason', l.reason,
            'sha', l.file_sha256, 'as_of', l.as_of, 'date_basis', l.date_basis, 'rows_in', l.rows_in, 'inserted', l.inserted,
            'quarantined', l.quarantined, 'held', l.held, 'operator', l.operator, 'created_at', l.created_at) ORDER BY l.created_at DESC)
          FROM (SELECT * FROM import_ledger i WHERE (coalesce(p_source, '') = '' OR i.source_id = p_source) ORDER BY i.created_at DESC LIMIT 200) l),
    '[]'::jsonb);
END $$;

-- Source registry with the last committed import, plus the newest public-refresh run (old GET /admin/sources and the banner on every old page).
CREATE FUNCTION members.admin_sources(p_hash bytea) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE refresh jsonb;
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  SELECT jsonb_build_object('status', r.status, 'requested_at', r.requested_at, 'finished_at', r.finished_at, 'reason', r.reason,
                            'changed_pages', r.changed_pages) INTO refresh FROM publish_run r ORDER BY r.id DESC LIMIT 1;
  RETURN jsonb_build_object('refresh', refresh, 'sources', coalesce((SELECT jsonb_agg(jsonb_build_object('id', s.id, 'family', s.origin_family,
            'measure', s.measure_type::text, 'enabled', s.enabled, 'has_mapping', s.routes ? 'mapping',
            'last_committed', (SELECT max(created_at) FROM import_ledger l WHERE l.source_id = s.id AND l.outcome = 'committed')) ORDER BY s.id)
          FROM source_registry s), '[]'::jsonb));
END $$;

-- Expansion view: every registry source with the records it holds for a state or city, and the choices for the picker (old GET /admin/expansion).
-- The checklist gaps are derived from this output by the API (they need only measure, enabled and records).
CREATE FUNCTION members.admin_expansion(p_hash bytea, p_area text) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE fnd record; scope bigint[]; district_n bigint := 0; srcs jsonb := '[]'::jsonb;
  choices jsonb := coalesce((SELECT jsonb_agg(a.name ORDER BY a.name) FROM area a WHERE a.level IN ('state', 'city')), '[]'::jsonb);
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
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
END $$;

-- Coverage per property type x area basis for one city (old GET /admin/coverage), read from the published locality card = the last public refresh,
-- plus the address-matching QA row and the GujRERA export line. 0.4 mirrors atlas_platform.report.GATE_SHARE (a test pins them together).
CREATE FUNCTION members.admin_coverage(p_hash bytea, p_city text) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE cities jsonb; rows jsonb; qa jsonb; export jsonb; computed timestamptz;
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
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
END $$;

-- Locality review queue: newest 200 unmatched names, optional literal filter, the total, and the locality names per city (old GET /admin/review).
CREATE FUNCTION members.admin_review(p_hash bytea, p_q text DEFAULT '') RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE pat text := '%' || replace(replace(replace(coalesce(p_q, ''), '\', '\\'), '%', '\%'), '_', '\_') || '%';
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  RETURN jsonb_build_object(
    'total', (SELECT count(*) FROM locality_review),
    'rows', coalesce((SELECT jsonb_agg(jsonb_build_object('raw_name', r.raw_name, 'city_area_id', r.city_area_id, 'city', c.name,
              'source_id', r.source_id, 'first_seen', r.first_seen) ORDER BY r.first_seen DESC, r.raw_name)
            FROM (SELECT * FROM locality_review x WHERE x.raw_name ILIKE pat ORDER BY x.first_seen DESC, x.raw_name LIMIT 200) r
            LEFT JOIN area c ON c.id = r.city_area_id), '[]'::jsonb),
    'names', coalesce((SELECT jsonb_agg(jsonb_build_object('parent_id', a.parent_id, 'name', a.name) ORDER BY a.name)
            FROM area a WHERE a.level = 'locality' AND a.parent_id IN (SELECT DISTINCT city_area_id FROM locality_review WHERE raw_name ILIKE pat)), '[]'::jsonb));
END $$;

-- One import batch: ledger line + the counts the old report showed (rebuilt exactly like importer.report_for). NULL when the batch is unknown.
CREATE FUNCTION members.admin_import_report(p_hash bytea, p_batch uuid) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE l import_ledger%ROWTYPE; c jsonb; held jsonb;
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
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
END $$;

-- The staged rows of one verdict group, for the group CSV. Capped at 100000 rows (truncated says so). NULL when the batch is unknown.
CREATE FUNCTION members.admin_import_group(p_hash bytea, p_batch uuid, p_group text) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, members, public, pg_temp AS $$
DECLARE n bigint;
BEGIN
  IF members._admin(p_hash) IS NULL THEN RAISE EXCEPTION 'not allowed' USING ERRCODE = '42501'; END IF;
  IF NOT EXISTS (SELECT 1 FROM import_ledger WHERE batch_id = p_batch) THEN RETURN NULL; END IF;
  SELECT count(*) INTO n FROM staging_row WHERE batch_id = p_batch AND verdict = p_group;
  RETURN jsonb_build_object('truncated', n > 100000, 'rows', coalesce((SELECT jsonb_agg(jsonb_build_object('row_no', s.row_no, 'raw', s.raw, 'reason', s.norm ->> 'reason') ORDER BY s.row_no)
    FROM (SELECT row_no, raw, norm FROM staging_row WHERE batch_id = p_batch AND verdict = p_group ORDER BY row_no LIMIT 100000) s), '[]'::jsonb));
END $$;

REVOKE ALL ON FUNCTION members.admin_read_gate(bytea), members.admin_ledger(bytea, text), members.admin_sources(bytea), members.admin_expansion(bytea, text),
  members.admin_coverage(bytea, text), members.admin_review(bytea, text), members.admin_import_report(bytea, uuid), members.admin_import_group(bytea, uuid, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION members.admin_read_gate(bytea), members.admin_ledger(bytea, text), members.admin_sources(bytea), members.admin_expansion(bytea, text),
  members.admin_coverage(bytea, text), members.admin_review(bytea, text), members.admin_import_report(bytea, uuid), members.admin_import_group(bytea, uuid, text) TO atlas_public;
