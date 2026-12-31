-- Plan 3 Task 7c: first-party visitor analytics (Nash 2026-11-25), self-hosted, no third-party tags.
-- DPDP frame: the raw IP is never stored (not even encrypted); without consent a visit is counted
-- under a daily-rotating keyed hash only; a persistent visitor id exists only with consent and is
-- stored as a hash; DNT/GPC means aggregate counting only. Raw events live 13 months, rollups stay.
-- atlas_public gets EXECUTE on SECURITY DEFINER functions and no table access at all.
CREATE SCHEMA analytics;
REVOKE ALL ON SCHEMA analytics FROM PUBLIC;
GRANT USAGE ON SCHEMA analytics TO atlas_public, atlas_admin;

-- One random salt per IST day. The anonymous id is HMAC(salt, ip|ua|site) computed in the API
-- process; yesterday's salt is deleted by the maintenance job, so an old id cannot be recomputed.
CREATE TABLE analytics.daily_salt (
  day date PRIMARY KEY,
  salt bytea NOT NULL CHECK (length(salt) = 32),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE FUNCTION analytics.salt_for(p_day date) RETURNS bytea
LANGUAGE plpgsql SECURITY DEFINER SET search_path = analytics, public, pg_catalog AS $$
DECLARE s bytea;
BEGIN
  IF abs(p_day - (now() AT TIME ZONE 'Asia/Kolkata')::date) > 2 THEN
    RAISE EXCEPTION 'salt day out of range';
  END IF;
  SELECT salt INTO s FROM analytics.daily_salt WHERE day = p_day;
  IF FOUND THEN RETURN s; END IF;
  INSERT INTO analytics.daily_salt(day, salt) VALUES (p_day, gen_random_bytes(32))
  ON CONFLICT (day) DO NOTHING;
  SELECT salt INTO s FROM analytics.daily_salt WHERE day = p_day;
  RETURN s;
END $$;

CREATE SEQUENCE analytics.event_id_seq;

-- The raw event stream, partitioned monthly by receipt time. `day` is the IST calendar day.
-- A bot is stored flagged and excluded from rollups and reports. visitor_hash is set ONLY with
-- consent; account_id ONLY for a signed-in account with ad_interest consent and no DNT/GPC.
CREATE TABLE analytics.event (
  id bigint NOT NULL DEFAULT nextval('analytics.event_id_seq'),
  received_at timestamptz NOT NULL DEFAULT now(),
  day date NOT NULL,
  event_type text NOT NULL CHECK (event_type IN (
    'page_view', 'engaged_time', 'scroll_depth', 'search', 'map_open', 'locality_select',
    'compare_add', 'budget_lens_use', 'why_status_open', 'project_open', 'lead_form_start',
    'lead_form_submit', 'save_area', 'alert_signup', 'outbound_click', 'not_found', 'js_error',
    'web_vital')),
  page_path text NOT NULL CHECK (length(page_path) BETWEEN 1 AND 200),
  area_path text CHECK (area_path ~ '^[a-z0-9-]{1,40}/[a-z0-9-]{1,40}/[a-z0-9-]{1,40}$'),
  project text CHECK (length(project) <= 80),
  -- daily keyed hash; NULL for DNT/GPC visitors: their events count as events and page views only,
  -- never as unique visitors, and share no identifier at all (Codex 2026-11-25)
  anon_id text CHECK (length(anon_id) BETWEEN 1 AND 64),
  visitor_hash bytea,                -- sha256 of the consent-cookie id; NULL without consent
  account_id bigint REFERENCES accounts.account(id) ON DELETE CASCADE,
  consent text NOT NULL CHECK (consent IN ('none', 'granted', 'dnt')),
  device text, browser text, os text, referrer_domain text,
  utm_source text, utm_medium text, utm_campaign text,
  city text, state text,
  is_bot boolean NOT NULL DEFAULT false,
  search_query text CHECK (length(search_query) <= 120),  -- already redacted by the collector
  results integer CHECK (results >= 0),
  metric double precision CHECK (metric >= 0),            -- ms, scroll percent or vital value
  vital text CHECK (vital IN ('LCP', 'CLS', 'INP')),
  props jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(props) = 'object')
) PARTITION BY RANGE (received_at);

CREATE TABLE analytics.event_default PARTITION OF analytics.event DEFAULT;
CREATE INDEX event_day_type_idx ON analytics.event (day, event_type);
CREATE INDEX event_visitor_idx ON analytics.event (visitor_hash) WHERE visitor_hash IS NOT NULL;
CREATE INDEX event_account_idx ON analytics.event (account_id) WHERE account_id IS NOT NULL;

CREATE FUNCTION analytics.ensure_event_partitions(p_from date, p_months integer) RETURNS integer
LANGUAGE plpgsql SET search_path = analytics, pg_catalog AS $$
DECLARE m date; n integer := 0;
BEGIN
  FOR i IN 0 .. p_months - 1 LOOP
    m := (date_trunc('month', p_from) + make_interval(months => i))::date;
    IF to_regclass(format('analytics.event_y%sm%s', to_char(m, 'YYYY'), to_char(m, 'MM'))) IS NULL THEN
      EXECUTE format(
        'CREATE TABLE analytics.event_y%sm%s PARTITION OF analytics.event '
        'FOR VALUES FROM (%L) TO (%L)',
        to_char(m, 'YYYY'), to_char(m, 'MM'),
        (m::timestamp AT TIME ZONE 'UTC'),
        ((m + interval '1 month')::timestamp AT TIME ZONE 'UTC'));
      n := n + 1;
    END IF;
  END LOOP;
  RETURN n;
END $$;
SELECT analytics.ensure_event_partitions(date '2026-11-01', 14);

-- Rollups (kept after raw events expire): by page, area, source, device and event type. Bots are
-- excluded. `visitors` counts distinct DAILY ids (DNT/GPC events have none, so they add to `events` only);
-- summing across days counts visit-days, not people.
CREATE TABLE analytics.rollup_hour (
  hour timestamptz NOT NULL,  -- UTC hour
  page_path text NOT NULL, area_path text NOT NULL DEFAULT '', source text NOT NULL,
  device text NOT NULL, event_type text NOT NULL,
  events integer NOT NULL, visitors integer NOT NULL,
  PRIMARY KEY (hour, page_path, area_path, source, device, event_type)
);
CREATE TABLE analytics.rollup_day (
  day date NOT NULL,  -- IST calendar day
  page_path text NOT NULL, area_path text NOT NULL DEFAULT '', source text NOT NULL,
  device text NOT NULL, event_type text NOT NULL,
  events integer NOT NULL, visitors integer NOT NULL,
  PRIMARY KEY (day, page_path, area_path, source, device, event_type)
);

-- Recompute one IST day (daily rows) and the UTC hours it spans (hourly rows). Idempotent.
CREATE FUNCTION analytics.rollup_for_day(p_day date) RETURNS integer
LANGUAGE plpgsql SET search_path = analytics, pg_catalog AS $$
DECLARE n integer; k integer; h0 timestamptz; h1 timestamptz;
BEGIN
  h0 := date_trunc('hour', (p_day::timestamp AT TIME ZONE 'Asia/Kolkata'), 'UTC');
  h1 := date_trunc('hour', ((p_day + 1)::timestamp AT TIME ZONE 'Asia/Kolkata'), 'UTC') + interval '1 hour';
  DELETE FROM analytics.rollup_day WHERE day = p_day;
  INSERT INTO analytics.rollup_day
  SELECT day, page_path, coalesce(area_path, ''), coalesce(referrer_domain, 'direct'),
         coalesce(device, 'unknown'), event_type, count(*), count(DISTINCT anon_id)
  FROM analytics.event WHERE day = p_day AND NOT is_bot
  GROUP BY 1, 2, 3, 4, 5, 6;
  GET DIAGNOSTICS n = ROW_COUNT;
  DELETE FROM analytics.rollup_hour WHERE hour >= h0 AND hour < h1;
  INSERT INTO analytics.rollup_hour
  SELECT date_trunc('hour', received_at, 'UTC'), page_path, coalesce(area_path, ''),
         coalesce(referrer_domain, 'direct'), coalesce(device, 'unknown'), event_type,
         count(*), count(DISTINCT anon_id)
  FROM analytics.event WHERE received_at >= h0 AND received_at < h1 AND NOT is_bot
  GROUP BY 1, 2, 3, 4, 5, 6;
  GET DIAGNOSTICS k = ROW_COUNT;
  RETURN n + k;
END $$;

-- Retention: raw events 13 months (a wholly expired month is dropped, the rest deleted); salts
-- older than two days are deleted so a past daily id can never be recomputed.
CREATE FUNCTION analytics.purge(p_today date) RETURNS bigint
LANGUAGE plpgsql SET search_path = analytics, pg_catalog AS $$
DECLARE n bigint := 0; k bigint; r record; mstart date; cutoff timestamptz;
BEGIN
  cutoff := ((p_today::timestamp - interval '13 months') AT TIME ZONE 'UTC');
  FOR r IN SELECT c.relname FROM pg_inherits i JOIN pg_class c ON c.oid = i.inhrelid
           WHERE i.inhparent = 'analytics.event'::regclass
             AND c.relname ~ '^event_y[0-9]{4}m[0-9]{2}$' LOOP
    mstart := to_date(substr(r.relname, 8, 4) || substr(r.relname, 13, 2) || '01', 'YYYYMMDD');
    IF ((mstart + interval '1 month')::timestamp AT TIME ZONE 'UTC') <= cutoff THEN
      EXECUTE format('SELECT count(*) FROM analytics.%I', r.relname) INTO k;
      n := n + k;
      EXECUTE format('DROP TABLE analytics.%I', r.relname);
    END IF;
  END LOOP;
  DELETE FROM analytics.event WHERE received_at < cutoff;
  GET DIAGNOSTICS k = ROW_COUNT;
  DELETE FROM analytics.daily_salt WHERE day < p_today - 2;
  RETURN n + k;
END $$;

-- DNT / Sec-GPC visitors are aggregated AT INGEST (Codex 2026-11-25): their events are never
-- inserted into analytics.event. Only a count per (UTC hour, page, event type, device class, coarse
-- city) is kept: no id, no timestamp finer than the hour, no referrer, no user agent, no search text.
-- Counts are events, never visitors. Admin reports hide cells under 5 (reports.DNT_MIN_CELL).
CREATE TABLE analytics.dnt_hour (
  hour timestamptz NOT NULL,
  page_path text NOT NULL CHECK (length(page_path) BETWEEN 1 AND 200),
  event_type text NOT NULL,
  device text NOT NULL,
  city text NOT NULL DEFAULT '',
  events integer NOT NULL CHECK (events > 0),
  PRIMARY KEY (hour, page_path, event_type, device, city)
);

CREATE TABLE analytics.job_run (
  id bigserial PRIMARY KEY,
  job text NOT NULL,
  started_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz NOT NULL DEFAULT now(),
  ok boolean NOT NULL,
  detail jsonb NOT NULL DEFAULT '{}'
);
CREATE INDEX job_run_job_finished_idx ON analytics.job_run (job, finished_at DESC);

-- ---- the collector's write path (the only thing the public role may call) -----------------------

-- Insert a prepared batch (at most 20 rows). The collector computes every value; the table CHECKs
-- repeat the shape rules so no code path can store a malformed row.
CREATE FUNCTION analytics.ingest(p_rows jsonb) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = analytics, public, pg_catalog AS $$
DECLARE n integer;
BEGIN
  IF jsonb_typeof(p_rows) <> 'array' OR jsonb_array_length(p_rows) > 20 THEN
    RAISE EXCEPTION 'batch too large';
  END IF;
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
    metric double precision, vital text, props jsonb);
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $$;

CREATE FUNCTION analytics.count_dnt(p_rows jsonb) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = analytics, public, pg_catalog AS $$
DECLARE n integer;
BEGIN
  IF jsonb_typeof(p_rows) <> 'array' OR jsonb_array_length(p_rows) > 20 THEN
    RAISE EXCEPTION 'batch too large';
  END IF;
  INSERT INTO analytics.dnt_hour (hour, page_path, event_type, device, city, events)
  SELECT date_trunc('hour', r.received_at, 'UTC'), r.page_path, r.event_type, r.device,
         coalesce(r.city, ''), count(*)
  FROM jsonb_to_recordset(p_rows) AS r(received_at timestamptz, page_path text, event_type text,
                                       device text, city text)
  GROUP BY 1, 2, 3, 4, 5
  ON CONFLICT (hour, page_path, event_type, device, city)
  DO UPDATE SET events = analytics.dnt_hour.events + EXCLUDED.events;
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN jsonb_array_length(p_rows);
END $$;

-- The account behind a live session, only while consent (b) `ad_interest` is active, so a
-- withdrawal stops linking on the very next event. Read-only: it never rotates the session.
CREATE FUNCTION analytics.account_for_session(p_hash bytea) RETURNS bigint
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = analytics, accounts, public, pg_catalog AS $$
  SELECT s.account_id FROM accounts.session s
  WHERE s.token_hash = p_hash AND s.expires_at > now()
    AND accounts.consent_active(s.account_id, 'ad_interest');
$$;

-- Withdrawal of the persistent id: delete everything stored under that visitor hash.
CREATE FUNCTION analytics.forget_visitor(p_hash bytea) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = analytics, pg_catalog AS $$
DECLARE n integer;
BEGIN
  DELETE FROM analytics.event WHERE visitor_hash = p_hash;
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $$;

REVOKE ALL ON ALL TABLES IN SCHEMA analytics FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA analytics FROM PUBLIC;
GRANT EXECUTE ON FUNCTION analytics.ingest(jsonb), analytics.salt_for(date),
  analytics.account_for_session(bytea), analytics.forget_visitor(bytea),
  analytics.count_dnt(jsonb) TO atlas_public;
-- Admin: read-only reports over events and rollups (visitor-level rows are admin-only, never
-- reachable by an advertiser role).
GRANT SELECT ON ALL TABLES IN SCHEMA analytics TO atlas_admin;
