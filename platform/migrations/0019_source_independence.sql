-- Codex 2026-11-25: site names are not independent families. Lineage decides.
-- 'unverified' published-rate sources pool into ONE family; 'dependent:<family>' merges into its parent.
ALTER TABLE source_registry ADD COLUMN IF NOT EXISTS independence text NOT NULL DEFAULT 'evidenced'
  CHECK (independence IN ('evidenced', 'unverified') OR independence LIKE 'dependent:%');

CREATE OR REPLACE FUNCTION effective_family(origin_family text, independence text) RETURNS text
LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE
    WHEN independence = 'unverified' THEN 'unverified_published_rates'
    WHEN independence LIKE 'dependent:%' THEN substring(independence FROM 11)
    ELSE origin_family END;
$$;
