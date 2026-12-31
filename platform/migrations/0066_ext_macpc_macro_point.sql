-- National and state housing-finance and economy points (2026-12-03): policy rates, interest-rate structure, bank credit, GDP by sector, CPI, housing loans by
-- lender, region and state, state finances. One tidy row per dataset x series x group x period x state. The published view keeps the newest delivery per key
-- (imports accumulate; a drop replaces only what it re-delivers).
CREATE TABLE IF NOT EXISTS ext_macpc.macro_point (
    drop_id text NOT NULL, dataset text NOT NULL, series text NOT NULL, grp text NOT NULL DEFAULT '', period text NOT NULL, state text NOT NULL DEFAULT '',
    value numeric NOT NULL, value2 numeric, unit text NOT NULL, note text NOT NULL DEFAULT '', source text NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (drop_id, dataset, series, grp, period, state)
);

CREATE OR REPLACE VIEW published.macro_point AS
SELECT DISTINCT ON (m.dataset, m.series, m.grp, m.period, m.state)
       m.dataset, m.series, m.grp, m.period, m.state, m.value, m.value2, m.unit, m.note, m.source, m.drop_id
FROM ext_macpc.macro_point m
LEFT JOIN intake.drop d ON d.id = m.drop_id
ORDER BY m.dataset, m.series, m.grp, m.period, m.state, COALESCE(d.received_at, 'epoch'::timestamptz) DESC, m.drop_id DESC;

GRANT SELECT ON published.macro_point TO atlas_public;
