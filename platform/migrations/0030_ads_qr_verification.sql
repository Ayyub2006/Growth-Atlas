-- Codex: the GujRERA QR must be DECODED and match the ad's RERA number before approval. The
-- decoding runs in Python (ads/qr.py, zxing-cpp); the database refuses approval unless the stored
-- verification still matches the current QR asset and RERA number, and logs what was decoded.
ALTER TABLE ads.ad
  ADD COLUMN rera_qr_decoded text,
  ADD COLUMN rera_qr_verified_at timestamptz,
  ADD COLUMN rera_qr_verified_asset text,   -- the asset that was decoded
  ADD COLUMN rera_qr_verified_for text;     -- the RERA number it was checked against

ALTER TABLE ads.ad_approval_log ADD COLUMN detail jsonb NOT NULL DEFAULT '{}';

CREATE OR REPLACE FUNCTION ads.ad_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE bad text[];
BEGIN
  IF NEW.status = 'approved' THEN
    IF NOT ads.is_verified(NEW.kind, NEW.rera_project_no, NEW.agent_verified_at) THEN
      RAISE EXCEPTION 'ad % is not verified: RERA number not found / agent not verified', NEW.id;
    END IF;
    IF NEW.kind = 'project' AND (
         NEW.rera_qr_asset IS NULL OR NEW.rera_qr_verified_at IS NULL
         OR NEW.rera_qr_verified_asset IS DISTINCT FROM NEW.rera_qr_asset
         OR NEW.rera_qr_verified_for IS DISTINCT FROM NEW.rera_project_no) THEN
      RAISE EXCEPTION 'ad % needs a decoded and verified GujRERA QR for its RERA number', NEW.id;
    END IF;
    bad := ads.policy_violations(NEW.headline, NEW.body);
    IF cardinality(bad) > 0 THEN
      RAISE EXCEPTION 'ad % violates creative policy: %', NEW.id, array_to_string(bad, ', ');
    END IF;
  END IF;
  NEW.updated_at := now();
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION ads.ad_log() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d jsonb := '{}';
BEGIN
  IF NEW.status = 'approved' AND NEW.kind = 'project' THEN
    d := jsonb_build_object('rera_project_no', NEW.rera_project_no,
                            'rera_qr_asset', NEW.rera_qr_asset,
                            'rera_qr_decoded', NEW.rera_qr_decoded,
                            'rera_qr_verified_at', NEW.rera_qr_verified_at);
  END IF;
  IF TG_OP = 'UPDATE' AND NEW.status IS DISTINCT FROM OLD.status THEN
    INSERT INTO ads.ad_approval_log (ad_id, from_status, to_status, actor, detail)
    VALUES (NEW.id, OLD.status, NEW.status, current_setting('atlas.actor', true), d);
  ELSIF TG_OP = 'INSERT' AND NEW.status <> 'draft' THEN
    INSERT INTO ads.ad_approval_log (ad_id, from_status, to_status, actor, detail)
    VALUES (NEW.id, NULL, NEW.status, current_setting('atlas.actor', true), d);
  END IF;
  RETURN NULL;
END $$;
