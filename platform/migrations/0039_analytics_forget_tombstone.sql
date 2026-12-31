-- Withdrawal must survive out-of-order delivery (Codex, 2026-11-25): a granted sendBeacon batch can reach the server AFTER the
-- /forget that followed it. forget_visitor now leaves a tombstone (hash only, no content); ingest() drops rows for a tombstoned id,
-- serialised per id by an advisory lock so a batch in flight cannot slip in between the delete and the tombstone. Tombstones expire
-- after 30 days (analytics.purge_forgotten, run by the maintenance loop): far longer than any beacon delay. A new grant MUST mint a
-- new random id (the consent cookie is deleted on withdrawal), or its events would be dropped as the old id's.
CREATE TABLE analytics.forgotten_visitor (
  visitor_hash bytea PRIMARY KEY CHECK (octet_length(visitor_hash) = 32),
  forgotten_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX forgotten_visitor_age_idx ON analytics.forgotten_visitor (forgotten_at);
REVOKE ALL ON analytics.forgotten_visitor FROM PUBLIC;

CREATE OR REPLACE FUNCTION analytics.forget_visitor(p_hash bytea) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = analytics, pg_catalog AS $$
DECLARE n integer;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended(encode(p_hash, 'hex'), 36));
  INSERT INTO analytics.forgotten_visitor (visitor_hash) VALUES (p_hash) ON CONFLICT DO NOTHING;
  DELETE FROM analytics.event WHERE visitor_hash = p_hash;
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $$;

CREATE FUNCTION analytics.purge_forgotten() RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = analytics, pg_catalog AS $$
DECLARE n integer;
BEGIN
  DELETE FROM analytics.forgotten_visitor WHERE forgotten_at < now() - interval '30 days';
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $$;
REVOKE ALL ON FUNCTION analytics.purge_forgotten() FROM PUBLIC;

CREATE OR REPLACE FUNCTION analytics.ingest(p_rows jsonb) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = analytics, public, pg_catalog AS $$
DECLARE n integer; h bytea;
BEGIN
  IF jsonb_typeof(p_rows) <> 'array' OR jsonb_array_length(p_rows) > 20 THEN
    RAISE EXCEPTION 'batch too large';
  END IF;
  -- Serialise with forget_visitor() per visitor id: after this lock a committed tombstone is visible to the INSERT below
  -- (its own statement snapshot), so a late sendBeacon batch can never recreate rows for a withdrawn id.
  FOR h IN SELECT DISTINCT decode(r.visitor_hash, 'hex')
           FROM jsonb_to_recordset(p_rows) AS r(visitor_hash text)
           WHERE r.visitor_hash IS NOT NULL ORDER BY 1 LOOP
    PERFORM pg_advisory_xact_lock(hashtextextended(encode(h, 'hex'), 36));
  END LOOP;
  INSERT INTO analytics.event (received_at, day, event_type, page_path, area_path, project,
    anon_id, visitor_hash, account_id, consent, device, browser, os, referrer_domain,
    utm_source, utm_medium, utm_campaign, city, state, is_bot, search_query, results, metric,
    vital, props)
  SELECT r.received_at, r.day, r.event_type, r.page_path, r.area_path, r.project, r.anon_id,
         decode(r.visitor_hash, 'hex'), r.account_id, r.consent, r.device, r.browser, r.os,
         r.referrer_domain, r.utm_source, r.utm_medium, r.utm_campaign, r.city, r.state,
         r.is_bot, r.search_query, r.results, r.metric, r.vital, coalesce(r.props, '{}')
  FROM jsonb_to_recordset(p_rows) AS r(
    received_at timestamptz, day date, event_type text, page_path text, area_path text,
    project text, anon_id text, visitor_hash text, account_id bigint, consent text, device text,
    browser text, os text, referrer_domain text, utm_source text, utm_medium text,
    utm_campaign text, city text, state text, is_bot boolean, search_query text, results integer,
    metric double precision, vital text, props jsonb)
  WHERE r.visitor_hash IS NULL
     OR NOT EXISTS (SELECT 1 FROM analytics.forgotten_visitor f WHERE f.visitor_hash = decode(r.visitor_hash, 'hex'));
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $$;
REVOKE ALL ON FUNCTION analytics.ingest(jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION analytics.ingest(jsonb), analytics.forget_visitor(bytea) TO atlas_public;
