-- Government and market context (2026-12-01): published reference tables (Parliament replies, PMAY-U, RBI, NHB, Knight Frank) reduced to one fact per
-- indicator x place x period. Aggregates only; every row names its source. A fact belongs to a city page only when the place name matched exactly or
-- folded (never a "review" match). The published view accumulates per key: a newer drop replaces only the facts it re-delivers.
CREATE TABLE IF NOT EXISTS ext_macpc.context_fact (
    drop_id text NOT NULL, dataset text NOT NULL,
    scope text NOT NULL CHECK (scope IN ('city', 'state')),
    state text NOT NULL, city text NOT NULL DEFAULT '',              -- city is '' for a state-level fact
    indicator text NOT NULL, period text NOT NULL,                   -- period as the source states it: '2026-06', 'H1 2026', '2024-2025', 'Q4 2025-26'
    label text NOT NULL DEFAULT '',                                  -- a short qualifier (basis of a figure, the region a figure covers)
    value numeric NOT NULL, value2 numeric,
    unit text NOT NULL, source text NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (drop_id, dataset, scope, state, city, indicator, period)
);

CREATE OR REPLACE VIEW published.context_fact AS
SELECT DISTINCT ON (f.dataset, f.scope, f.state, f.city, f.indicator, f.period)
       f.dataset, f.scope, f.state, f.city, f.indicator, f.period, f.label, f.value, f.value2, f.unit, f.source, f.drop_id
FROM ext_macpc.context_fact f
LEFT JOIN intake.drop d ON d.id = f.drop_id
ORDER BY f.dataset, f.scope, f.state, f.city, f.indicator, f.period, COALESCE(d.received_at, 'epoch'::timestamptz) DESC, f.drop_id DESC;

GRANT SELECT ON published.context_fact TO atlas_public;
