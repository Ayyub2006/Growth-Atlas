-- A2 accounting fix (Codex): caps are enforced by an atomic reservation at decision time, not by a
-- 60 s cached read. Counters count SERVES (decisions that showed the ad), the conservative side of
-- a viewable-impression cap: delivery can fall short of a cap, never exceed it.
CREATE TABLE ads.line_item_served (
  line_item_id bigint PRIMARY KEY REFERENCES ads.line_item(id),
  served bigint NOT NULL DEFAULT 0
);

-- Random per-tab session ids only; no PII. Rows older than 2 days are purged by the ads job.
CREATE TABLE ads.session_served (
  day date NOT NULL,
  session_id text NOT NULL CHECK (length(session_id) BETWEEN 8 AND 64),
  ad_id bigint NOT NULL REFERENCES ads.ad(id),
  n integer NOT NULL,
  PRIMARY KEY (day, session_id, ad_id)
);

-- 'ok' | 'capped_session' | 'capped_total'. Each guard is one conditional upsert, so concurrent
-- callers cannot both take the last unit. p_session NULL = no per-session cap (DNT / no session).
CREATE FUNCTION ads.reserve_serve(p_session text, p_ad bigint, p_freq integer,
                                  p_line_item bigint, p_cap bigint, p_day date)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE got bigint;
BEGIN
  IF p_line_item IS NOT NULL AND p_cap IS NOT NULL THEN
    INSERT INTO ads.line_item_served AS s (line_item_id, served) VALUES (p_line_item, 1)
    ON CONFLICT (line_item_id) DO UPDATE SET served = s.served + 1 WHERE s.served < p_cap
    RETURNING served INTO got;
    IF got IS NULL THEN
      RETURN 'capped_total';
    END IF;
  END IF;
  IF p_session IS NOT NULL AND p_freq IS NOT NULL THEN
    got := NULL;
    INSERT INTO ads.session_served AS s (day, session_id, ad_id, n) VALUES (p_day, p_session, p_ad, 1)
    ON CONFLICT (day, session_id, ad_id) DO UPDATE SET n = s.n + 1 WHERE s.n < p_freq
    RETURNING n INTO got;
    IF got IS NULL THEN
      IF p_line_item IS NOT NULL AND p_cap IS NOT NULL THEN  -- give the total-cap unit back
        UPDATE ads.line_item_served SET served = served - 1 WHERE line_item_id = p_line_item;
      END IF;
      RETURN 'capped_session';
    END IF;
  END IF;
  RETURN 'ok';
END $$;

REVOKE ALL ON FUNCTION ads.reserve_serve(text, bigint, integer, bigint, bigint, date) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ads.reserve_serve(text, bigint, integer, bigint, bigint, date)
  TO atlas_public;
GRANT SELECT ON ads.line_item_served, ads.session_served TO atlas_admin;
GRANT DELETE ON ads.session_served TO atlas_admin;
