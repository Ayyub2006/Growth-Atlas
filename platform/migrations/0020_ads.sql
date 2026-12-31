-- Plan 3 Tasks 1-3: pilot ads, serving, measurement. No PII lives in this schema.
-- Rules enforced here (not only in Python): a project ad is servable only when its RERA number is
-- in our GujRERA import; placements never overlap per page/slot/lane; impressions must be viewable.
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE SCHEMA ads;

CREATE TABLE ads.advertiser (
  id bigserial PRIMARY KEY,
  name text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 120),
  kind text NOT NULL CHECK (kind IN ('project', 'broker')),
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'suspended')),
  created_at timestamptz NOT NULL DEFAULT now()
);

-- Advertiser staff logins arrive in Task 5; the table exists so the model is complete.
CREATE TABLE ads.advertiser_user (
  id bigserial PRIMARY KEY,
  advertiser_id bigint NOT NULL REFERENCES ads.advertiser(id),
  email text NOT NULL CHECK (email = lower(email) AND position('@' IN email) > 1),
  role text NOT NULL DEFAULT 'owner' CHECK (role IN ('owner', 'staff')),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (email)
);

CREATE TABLE ads.ad (
  id bigserial PRIMARY KEY,
  advertiser_id bigint NOT NULL REFERENCES ads.advertiser(id),
  kind text NOT NULL CHECK (kind IN ('project', 'broker')),
  slot text NOT NULL CHECK (slot IN ('strip', 'feature', 'band', 'card1', 'card2')),
  headline text NOT NULL CHECK (length(btrim(headline)) BETWEEN 1 AND 120),
  body text CHECK (length(body) <= 400),
  image_url text CHECK (image_url ~ '^https://'),
  cta_url text NOT NULL CHECK (cta_url ~ '^https://'),
  rera_project_no text,
  rera_agent_no text,
  agent_verified_at timestamptz,   -- set by an admin after checking the agent number
  agent_verified_by text,
  status text NOT NULL DEFAULT 'draft'
    CHECK (status IN ('draft', 'submitted', 'approved', 'rejected', 'paused')),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CHECK (kind <> 'project' OR rera_project_no IS NOT NULL),
  CHECK (kind <> 'broker' OR rera_agent_no IS NOT NULL),
  UNIQUE (id, slot)
);

-- Case/space-insensitive lookup of a GujRERA registration number.
CREATE INDEX observation_reg_no_idx ON public.observation (upper(btrim(fields->>'reg_no')))
  WHERE fields ? 'reg_no';

CREATE FUNCTION ads.is_verified(p_kind text, p_project text, p_agent_verified timestamptz)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT CASE p_kind
    WHEN 'project' THEN p_project IS NOT NULL AND EXISTS (
      SELECT 1 FROM public.observation o JOIN public.entity e ON e.id = o.entity_id
      WHERE e.source_id = 'gujrera' AND o.fields ? 'reg_no'
        AND upper(btrim(o.fields->>'reg_no')) = upper(btrim(p_project)))
    ELSE p_agent_verified IS NOT NULL
  END;
$$;
REVOKE ALL ON FUNCTION ads.is_verified(text, text, timestamptz) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ads.is_verified(text, text, timestamptz) TO atlas_admin;

CREATE TABLE ads.ad_approval_log (
  id bigserial PRIMARY KEY,
  ad_id bigint NOT NULL REFERENCES ads.ad(id),
  from_status text,
  to_status text NOT NULL,
  actor text,                      -- set `atlas.actor` in the session; null for scripts
  at timestamptz NOT NULL DEFAULT now()
);

CREATE FUNCTION ads.ad_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status = 'approved'
     AND NOT ads.is_verified(NEW.kind, NEW.rera_project_no, NEW.agent_verified_at) THEN
    RAISE EXCEPTION 'ad % is not verified: RERA number not found / agent not verified', NEW.id;
  END IF;
  NEW.updated_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER ad_guard BEFORE INSERT OR UPDATE ON ads.ad
  FOR EACH ROW EXECUTE FUNCTION ads.ad_guard();

CREATE FUNCTION ads.ad_log() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'UPDATE' AND NEW.status IS DISTINCT FROM OLD.status THEN
    INSERT INTO ads.ad_approval_log (ad_id, from_status, to_status, actor)
    VALUES (NEW.id, OLD.status, NEW.status, current_setting('atlas.actor', true));
  ELSIF TG_OP = 'INSERT' AND NEW.status <> 'draft' THEN
    INSERT INTO ads.ad_approval_log (ad_id, from_status, to_status, actor)
    VALUES (NEW.id, NULL, NEW.status, current_setting('atlas.actor', true));
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER ad_log AFTER INSERT OR UPDATE ON ads.ad
  FOR EACH ROW EXECUTE FUNCTION ads.ad_log();

-- A lane is a rotation seat: two advertisers that share a slot's dates take lanes 0 and 1 and
-- rotate by `share`. Within one lane, dates never overlap (half-open ranges: back-to-back is fine).
CREATE TABLE ads.placement (
  id bigserial PRIMARY KEY,
  ad_id bigint NOT NULL,
  page_path text NOT NULL CHECK (page_path ~ '^[a-z0-9][a-z0-9/_-]{0,199}$'),
  slot text NOT NULL,
  lane smallint NOT NULL DEFAULT 0 CHECK (lane BETWEEN 0 AND 4),
  share integer NOT NULL DEFAULT 1 CHECK (share BETWEEN 1 AND 100),
  during daterange NOT NULL CHECK (NOT isempty(during) AND NOT lower_inf(during)
                                   AND NOT upper_inf(during)),
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (ad_id, slot) REFERENCES ads.ad (id, slot),
  EXCLUDE USING gist (page_path WITH =, slot WITH =, lane WITH =, during WITH &&)
);
CREATE INDEX placement_page_idx ON ads.placement (page_path, slot);

CREATE FUNCTION ads.placement_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM ads.ad WHERE id = NEW.ad_id AND status = 'approved') THEN
    RAISE EXCEPTION 'ad % is not approved; it cannot be placed', NEW.ad_id;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER placement_guard BEFORE INSERT ON ads.placement
  FOR EACH ROW EXECUTE FUNCTION ads.placement_guard();

-- Raw events, one partition per UTC month. The primary key is the dedupe rule (session, slot, ad,
-- event type, minute) and includes the partition key as Postgres requires. Rows outside the
-- pre-made months land in the default partition; run ads.ensure_event_partitions() monthly.
CREATE TABLE ads.ad_event (
  session_id text NOT NULL CHECK (length(session_id) BETWEEN 1 AND 64),
  page_path text NOT NULL CHECK (length(page_path) BETWEEN 1 AND 200),
  slot text NOT NULL CHECK (slot IN ('strip', 'feature', 'band', 'card1', 'card2')),
  ad_id bigint NOT NULL REFERENCES ads.ad(id),
  event_type text NOT NULL CHECK (event_type IN ('impression', 'open', 'form_start',
                                                 'lead_submitted')),
  minute_bucket timestamptz NOT NULL,
  visible_ms integer CHECK (visible_ms BETWEEN 0 AND 3600000),
  visible_ratio real CHECK (visible_ratio BETWEEN 0 AND 1),
  received_at timestamptz NOT NULL DEFAULT now(),
  CHECK (event_type <> 'impression'
         OR (coalesce(visible_ms, 0) >= 1000 AND coalesce(visible_ratio, 0) >= 0.5)),
  PRIMARY KEY (session_id, slot, ad_id, event_type, minute_bucket)
) PARTITION BY RANGE (minute_bucket);

CREATE TABLE ads.ad_event_default PARTITION OF ads.ad_event DEFAULT;

CREATE FUNCTION ads.ensure_event_partitions(p_from date, p_months integer) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE m date; n integer := 0;
BEGIN
  FOR i IN 0 .. p_months - 1 LOOP
    m := (date_trunc('month', p_from) + make_interval(months => i))::date;
    IF to_regclass(format('ads.ad_event_y%sm%s', to_char(m, 'YYYY'), to_char(m, 'MM'))) IS NULL THEN
      EXECUTE format(
        'CREATE TABLE ads.ad_event_y%sm%s PARTITION OF ads.ad_event '
        'FOR VALUES FROM (%L) TO (%L)',
        to_char(m, 'YYYY'), to_char(m, 'MM'),
        (m::timestamp AT TIME ZONE 'UTC'),
        ((m + interval '1 month')::timestamp AT TIME ZONE 'UTC'));
      n := n + 1;
    END IF;
  END LOOP;
  RETURN n;
END $$;
SELECT ads.ensure_event_partitions(date '2026-11-01', 14);

-- Range scans for the daily rollup read one IST day of minute buckets.
CREATE INDEX ad_event_rollup_idx ON ads.ad_event (minute_bucket, ad_id, page_path, slot, event_type);

CREATE TABLE ads.ad_daily_rollup (
  day date NOT NULL,                -- Asia/Kolkata calendar day
  page_path text NOT NULL,
  slot text NOT NULL,
  ad_id bigint NOT NULL REFERENCES ads.ad(id),
  impressions integer NOT NULL,
  opens integer NOT NULL,
  form_starts integer NOT NULL,
  leads integer NOT NULL,
  PRIMARY KEY (day, page_path, slot, ad_id)
);

-- Idempotent: recomputes one IST day from raw events. Returns rows written.
CREATE FUNCTION ads.rollup_day(p_day date) RETURNS integer LANGUAGE plpgsql AS $$
DECLARE n integer;
BEGIN
  INSERT INTO ads.ad_daily_rollup (day, page_path, slot, ad_id, impressions, opens, form_starts,
                                   leads)
  SELECT p_day, page_path, slot, ad_id,
         count(*) FILTER (WHERE event_type = 'impression'),
         count(*) FILTER (WHERE event_type = 'open'),
         count(*) FILTER (WHERE event_type = 'form_start'),
         count(*) FILTER (WHERE event_type = 'lead_submitted')
  FROM ads.ad_event
  WHERE minute_bucket >= (p_day::timestamp AT TIME ZONE 'Asia/Kolkata')
    AND minute_bucket < ((p_day + 1)::timestamp AT TIME ZONE 'Asia/Kolkata')
  GROUP BY page_path, slot, ad_id
  ON CONFLICT (day, page_path, slot, ad_id) DO UPDATE SET
    impressions = EXCLUDED.impressions, opens = EXCLUDED.opens,
    form_starts = EXCLUDED.form_starts, leads = EXCLUDED.leads;
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $$;

-- The only things the public API role may do: ask what to show, and report a beacon. Both run as
-- the function owner, so atlas_public never gets table access.
CREATE FUNCTION ads.serve_page(p_page text, p_day date)
RETURNS TABLE (slot text, lane smallint, share integer, placement_id bigint, ad_id bigint,
               advertiser text, kind text, headline text, body text, image_url text, cta_url text,
               rera_project_no text, rera_agent_no text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT p.slot, p.lane, p.share, p.id, a.id, adv.name, a.kind, a.headline, a.body, a.image_url,
         a.cta_url, a.rera_project_no, a.rera_agent_no
  FROM ads.placement p
  JOIN ads.ad a ON a.id = p.ad_id
  JOIN ads.advertiser adv ON adv.id = a.advertiser_id
  WHERE p.page_path = p_page AND p.during @> p_day
    AND a.status = 'approved' AND adv.status = 'active'
    AND ads.is_verified(a.kind, a.rera_project_no, a.agent_verified_at)
  ORDER BY p.slot, p.lane, p.id
$$;

-- True when a row was stored; false for a duplicate (same session/slot/ad/event/minute) or for an
-- ad that is unknown, unapproved or in a different slot.
CREATE FUNCTION ads.record_event(p_session text, p_page text, p_slot text, p_ad bigint,
                                 p_event text, p_bucket timestamptz, p_ms integer, p_ratio real)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE n integer;
BEGIN
  INSERT INTO ads.ad_event (session_id, page_path, slot, ad_id, event_type, minute_bucket,
                            visible_ms, visible_ratio)
  SELECT p_session, p_page, p_slot, a.id, p_event, p_bucket, p_ms, p_ratio
  FROM ads.ad a WHERE a.id = p_ad AND a.slot = p_slot AND a.status = 'approved'
  ON CONFLICT DO NOTHING;
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n = 1;
END $$;

REVOKE ALL ON FUNCTION ads.serve_page(text, date) FROM PUBLIC;
REVOKE ALL ON FUNCTION ads.record_event(text, text, text, bigint, text, timestamptz, integer, real)
  FROM PUBLIC;
GRANT USAGE ON SCHEMA ads TO atlas_public, atlas_admin;
GRANT EXECUTE ON FUNCTION ads.serve_page(text, date) TO atlas_public;
GRANT EXECUTE ON FUNCTION ads.record_event(text, text, text, bigint, text, timestamptz, integer,
                                           real) TO atlas_public;
GRANT SELECT ON ALL TABLES IN SCHEMA ads TO atlas_admin;
GRANT INSERT, UPDATE ON ads.advertiser, ads.advertiser_user, ads.ad, ads.placement,
  ads.ad_approval_log, ads.ad_daily_rollup TO atlas_admin;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA ads TO atlas_admin;
GRANT EXECUTE ON FUNCTION ads.rollup_day(date), ads.ensure_event_partitions(date, integer)
  TO atlas_admin;
