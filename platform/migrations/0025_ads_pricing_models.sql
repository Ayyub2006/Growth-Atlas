-- Plan 3 A4: pricing models are schema-ready; only flat is enabled for the pilot (spec 12a).
-- cpm / cpc / cpl switch on behind feature flags, after pilot evidence, with an audit entry.
CREATE TABLE ads.feature_flag (
  id serial PRIMARY KEY,
  name text NOT NULL UNIQUE,
  enabled boolean NOT NULL DEFAULT false,
  updated_at timestamptz NOT NULL DEFAULT now(),
  updated_by text
);
INSERT INTO ads.feature_flag (name) VALUES ('pricing_cpm'), ('pricing_cpc'), ('pricing_cpl');

-- rate_inr meaning by model: flat = INR per week, cpm = INR per 1000 viewable impressions,
-- cpc = INR per open (card open), cpl = INR per verified lead. NULL = unpriced (free pilot).
ALTER TABLE ads.line_item
  ADD COLUMN pricing_model text NOT NULL DEFAULT 'flat'
    CHECK (pricing_model IN ('flat', 'cpm', 'cpc', 'cpl')),
  ADD COLUMN rate_inr numeric(12, 2) CHECK (rate_inr IS NULL OR rate_inr >= 0);

CREATE FUNCTION ads.line_item_pricing_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.pricing_model <> 'flat' AND NOT coalesce(
       (SELECT enabled FROM ads.feature_flag WHERE name = 'pricing_' || NEW.pricing_model),
       false) THEN
    RAISE EXCEPTION 'pricing model % is not enabled (flag pricing_%)',
      NEW.pricing_model, NEW.pricing_model;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER pricing_guard BEFORE INSERT OR UPDATE OF pricing_model ON ads.line_item
  FOR EACH ROW EXECUTE FUNCTION ads.line_item_pricing_guard();

CREATE FUNCTION ads.set_flag(p_name text, p_enabled boolean, p_actor text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE fid integer;
BEGIN
  IF nullif(btrim(coalesce(p_actor, '')), '') IS NULL THEN
    RAISE EXCEPTION 'a flag change needs an actor';
  END IF;
  UPDATE ads.feature_flag SET enabled = p_enabled, updated_at = now(), updated_by = p_actor
  WHERE name = p_name RETURNING id INTO fid;
  IF fid IS NULL THEN
    RAISE EXCEPTION 'unknown feature flag %', p_name;
  END IF;
  INSERT INTO ads.audit_log (actor, action, scope, target_id, detail)
  VALUES (p_actor, 'flag', 'feature_flag', fid,
          jsonb_build_object('flag', p_name, 'enabled', p_enabled));
END $$;
REVOKE ALL ON FUNCTION ads.set_flag(text, boolean, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ads.set_flag(text, boolean, text) TO atlas_admin;
GRANT SELECT ON ads.feature_flag TO atlas_admin;
