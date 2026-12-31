-- Codex 2026-11-25: typed price role per observation. Detection happens once, at write time (stored),
-- and every asking-price consumer filters on price_role='asking', never on name strings.
DO $$ BEGIN
  CREATE TYPE price_role AS ENUM ('asking', 'auction_reserve');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE FUNCTION detect_price_role(f jsonb) RETURNS price_role LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE
    WHEN f->>'price_role' = 'auction_reserve' THEN 'auction_reserve'::price_role
    WHEN coalesce(f->>'project', '') ILIKE '%bank auction%' THEN 'auction_reserve'::price_role
    ELSE 'asking'::price_role END;
$$;

ALTER TABLE observation
  ADD COLUMN price_role price_role GENERATED ALWAYS AS (detect_price_role(fields)) STORED;
CREATE INDEX observation_price_role_idx ON observation(price_role);
