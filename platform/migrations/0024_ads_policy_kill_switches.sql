-- Plan 3 A3: brand safety. Policy blocks approval of banned claims; kill switches per ad,
-- advertiser, placement and line item stop serving AND counting at once; every override is audited.

CREATE TABLE ads.banned_claim (
  id serial PRIMARY KEY,
  label text NOT NULL,
  pattern text NOT NULL   -- case-insensitive POSIX regex
);
INSERT INTO ads.banned_claim (label, pattern) VALUES
  ('guaranteed returns', 'guarantee[ds]?[[:space:]]+(returns?|profits?|income|appreciation|rental)'),
  ('assured returns', 'assured[[:space:]]+(returns?|profits?|income|appreciation|rental)'),
  ('risk free', '(risk[[:space:]-]?free|no[[:space:]]+risk|zero[[:space:]]+risk|100[[:space:]]*%[[:space:]]*(safe|secure))'),
  ('double your money', 'double[[:space:]]+(your|the)[[:space:]]+(money|investment)'),
  ('sure-shot profit', 'sure[[:space:]-]?shot');

CREATE FUNCTION ads.policy_violations(p_headline text, p_body text) RETURNS text[]
LANGUAGE sql STABLE AS $$
  SELECT coalesce(array_agg(label ORDER BY id), '{}')
  FROM ads.banned_claim
  WHERE coalesce(p_headline, '') || ' ' || coalesce(p_body, '') ~* pattern
$$;

CREATE OR REPLACE FUNCTION ads.ad_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE bad text[];
BEGIN
  IF NEW.status = 'approved' THEN
    IF NOT ads.is_verified(NEW.kind, NEW.rera_project_no, NEW.agent_verified_at) THEN
      RAISE EXCEPTION 'ad % is not verified: RERA number not found / agent not verified', NEW.id;
    END IF;
    bad := ads.policy_violations(NEW.headline, NEW.body);
    IF cardinality(bad) > 0 THEN
      RAISE EXCEPTION 'ad % violates creative policy: %', NEW.id, array_to_string(bad, ', ');
    END IF;
  END IF;
  NEW.updated_at := now();
  RETURN NEW;
END $$;

ALTER TABLE ads.ad ADD COLUMN killed_at timestamptz, ADD COLUMN killed_reason text;
ALTER TABLE ads.advertiser ADD COLUMN killed_at timestamptz, ADD COLUMN killed_reason text;
ALTER TABLE ads.placement ADD COLUMN killed_at timestamptz, ADD COLUMN killed_reason text;
ALTER TABLE ads.line_item ADD COLUMN killed_at timestamptz, ADD COLUMN killed_reason text;

CREATE TABLE ads.audit_log (
  id bigserial PRIMARY KEY,
  at timestamptz NOT NULL DEFAULT now(),
  actor text NOT NULL CHECK (length(btrim(actor)) > 0),
  action text NOT NULL,
  scope text NOT NULL,
  target_id bigint NOT NULL,
  detail jsonb NOT NULL DEFAULT '{}'
);

CREATE FUNCTION ads.audit_kill() RETURNS trigger LANGUAGE plpgsql
SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE who text := nullif(btrim(coalesce(current_setting('atlas.actor', true), '')), '');
BEGIN
  IF (NEW.killed_at IS NULL) IS DISTINCT FROM (OLD.killed_at IS NULL) THEN
    IF who IS NULL THEN
      RAISE EXCEPTION 'a kill switch change needs an actor (set atlas.actor)';
    END IF;
    INSERT INTO ads.audit_log (actor, action, scope, target_id, detail)
    VALUES (who, CASE WHEN NEW.killed_at IS NULL THEN 'unkill' ELSE 'kill' END,
            TG_TABLE_NAME, NEW.id,
            jsonb_build_object('reason', coalesce(NEW.killed_reason, current_setting('atlas.reason', true))));
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER audit_kill BEFORE UPDATE OF killed_at ON ads.ad
  FOR EACH ROW EXECUTE FUNCTION ads.audit_kill();
CREATE TRIGGER audit_kill BEFORE UPDATE OF killed_at ON ads.advertiser
  FOR EACH ROW EXECUTE FUNCTION ads.audit_kill();
CREATE TRIGGER audit_kill BEFORE UPDATE OF killed_at ON ads.placement
  FOR EACH ROW EXECUTE FUNCTION ads.audit_kill();
CREATE TRIGGER audit_kill BEFORE UPDATE OF killed_at ON ads.line_item
  FOR EACH ROW EXECUTE FUNCTION ads.audit_kill();

-- The one supported way to flip a kill switch: sets the actor, the reason and the timestamp.
CREATE FUNCTION ads.set_kill(p_scope text, p_id bigint, p_on boolean, p_reason text, p_actor text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
  IF p_scope NOT IN ('ad', 'advertiser', 'placement', 'line_item') THEN
    RAISE EXCEPTION 'unknown kill scope %', p_scope;
  END IF;
  PERFORM set_config('atlas.actor', coalesce(p_actor, ''), true);
  EXECUTE format('UPDATE ads.%I SET killed_at = %s, killed_reason = %L WHERE id = %L',
                 p_scope, CASE WHEN p_on THEN 'now()' ELSE 'NULL' END,
                 CASE WHEN p_on THEN p_reason END, p_id);
  IF NOT p_on THEN  -- the unkill reason lives in the audit log, not on the row
    UPDATE ads.audit_log SET detail = jsonb_build_object('reason', p_reason)
    WHERE id = (SELECT max(id) FROM ads.audit_log WHERE scope = p_scope AND target_id = p_id
                AND action = 'unkill');
  END IF;
END $$;

-- serve_page now reports killed candidates (so the engine can log reason `killed`).
CREATE OR REPLACE FUNCTION ads.serve_page(p_page text, p_day date) RETURNS SETOF jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT jsonb_build_object(
    'slot', p.slot, 'lane', p.lane, 'share', p.share, 'placement_id', p.id, 'ad_id', a.id,
    'advertiser_id', adv.id, 'advertiser', adv.name, 'category', adv.category, 'kind', a.kind,
    'headline', a.headline, 'body', a.body, 'image_url', a.image_url, 'cta_url', a.cta_url,
    'rera_project_no', a.rera_project_no, 'rera_agent_no', a.rera_agent_no,
    'creative_format', a.creative_format, 'line_item_id', li.id,
    'priority', coalesce(li.priority, 'standard'),
    'freq_cap', CASE WHEN li.id IS NULL THEN 6 ELSE li.freq_cap_per_day END,
    'impression_cap', li.impression_cap, 'goal', li.goal_impressions,
    'pacing', coalesce(li.pacing, 'even'),
    'flight_lo', lower(coalesce(li.flight, p.during)),
    'flight_hi', upper(coalesce(li.flight, p.during)),
    'targeting', coalesce(li.targeting, '{}'::jsonb),
    'exclusions', coalesce(li.exclusions, '{}'::jsonb),
    'killed', (a.killed_at IS NOT NULL OR adv.killed_at IS NOT NULL OR p.killed_at IS NOT NULL
               OR li.killed_at IS NOT NULL))
  FROM ads.placement p
  JOIN ads.ad a ON a.id = p.ad_id
  JOIN ads.advertiser adv ON adv.id = a.advertiser_id
  LEFT JOIN ads.line_item li ON li.id = p.line_item_id
  WHERE p.page_path = p_page AND p.during @> p_day AND NOT p.paused
    AND a.status = 'approved' AND adv.status = 'active'
    AND ads.is_verified(a.kind, a.rera_project_no, a.agent_verified_at)
  ORDER BY p.slot, p.lane, p.id
$$;

-- record_event: a killed ad, advertiser, placement or line item counts nothing.
CREATE OR REPLACE FUNCTION ads.record_event(p_session text, p_page text, p_slot text,
    p_placement bigint, p_event text, p_bucket timestamptz, p_ms integer, p_ratio real,
    p_token text, p_day date)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE n integer;
BEGIN
  IF p_event NOT IN ('impression', 'open', 'form_start') THEN
    RETURN false;
  END IF;
  INSERT INTO ads.ad_event (session_id, page_path, slot, ad_id, event_type, minute_bucket,
                            visible_ms, visible_ratio, placement_id, view_token)
  SELECT p_session, p.page_path, p.slot, a.id, p_event, p_bucket, p_ms, p_ratio, p.id, p_token
  FROM ads.placement p
  JOIN ads.ad a ON a.id = p.ad_id
  JOIN ads.advertiser adv ON adv.id = a.advertiser_id
  LEFT JOIN ads.line_item li ON li.id = p.line_item_id
  WHERE p.id = p_placement AND p.page_path = p_page AND p.slot = p_slot
    AND NOT p.paused AND p.during @> p_day
    AND p.killed_at IS NULL AND a.killed_at IS NULL AND adv.killed_at IS NULL
    AND li.killed_at IS NULL
    AND a.status = 'approved' AND adv.status = 'active'
    AND ads.is_verified(a.kind, a.rera_project_no, a.agent_verified_at)
  ON CONFLICT DO NOTHING;
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n = 1;
END $$;

REVOKE ALL ON FUNCTION ads.set_kill(text, bigint, boolean, text, text) FROM PUBLIC;
GRANT SELECT ON ads.audit_log, ads.banned_claim TO atlas_admin;
GRANT EXECUTE ON FUNCTION ads.set_kill(text, bigint, boolean, text, text),
  ads.policy_violations(text, text) TO atlas_admin;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA ads TO atlas_admin;
