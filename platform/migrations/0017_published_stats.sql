-- Source-published statistics override values derived from rounded indices (Codex 2026-11-25).
CREATE TABLE published_stat_input (
  source_id text NOT NULL REFERENCES source_registry(id),
  area_id bigint NOT NULL REFERENCES area(id),
  period text NOT NULL,
  base text NOT NULL DEFAULT '',
  metric text NOT NULL CHECK (metric IN ('yoy_pct')),
  value numeric NOT NULL,
  evidence text NOT NULL,
  PRIMARY KEY (source_id, area_id, period, base, metric)
);

CREATE OR REPLACE VIEW published.city_index AS
SELECT a.name AS city, st.name AS state, a.level::text AS level,
       sp.source_id AS measure, sp.measure_type::text AS measure_type,
       sp.base, sp.period, sp.provisional, sp.value,
       coalesce(ps.value,
                CASE WHEN prev.value > 0 THEN round((sp.value / prev.value - 1) * 100, 2) END)
         AS yoy_pct,
       period_end(sp.period) AS as_of,
       CASE WHEN ps.value IS NOT NULL THEN 'published'
            WHEN prev.value > 0 THEN 'derived_from_index' END AS yoy_basis
FROM series_point sp
JOIN source_registry s ON s.id = sp.source_id AND s.enabled
JOIN area a ON a.id = sp.area_id AND a.level IN ('city', 'country')
LEFT JOIN area st ON st.id = a.parent_id AND a.level = 'city'
LEFT JOIN series_point prev
  ON prev.source_id = sp.source_id AND prev.area_id = sp.area_id AND prev.base = sp.base
 AND period_end(prev.period) = (period_end(sp.period) - interval '1 year')::date
LEFT JOIN published_stat_input ps
  ON ps.source_id = sp.source_id AND ps.area_id = sp.area_id AND ps.period = sp.period
 AND ps.base = sp.base AND ps.metric = 'yoy_pct';
