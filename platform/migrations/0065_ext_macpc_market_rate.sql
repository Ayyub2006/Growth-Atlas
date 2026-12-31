-- Asking-rate benchmarks (2026-12-03): tidy rows from two public listing feeds, anonymous by design (no feed name, site name or URL is stored).
-- One row per feed x place x kind x segment x period. `feed` is an internal discriminator only and is never published. The published view keeps
-- the newest delivery per key (imports accumulate; a drop replaces only what it re-delivers) and aggregates nothing: the API combines feeds.
CREATE TABLE IF NOT EXISTS ext_macpc.market_rate (
    drop_id text NOT NULL, feed text NOT NULL,
    state text NOT NULL, city text NOT NULL, locality text NOT NULL DEFAULT '',
    kind text NOT NULL, segment text NOT NULL DEFAULT '', period text NOT NULL DEFAULT '', name text NOT NULL DEFAULT '',
    low numeric, avg numeric, high numeric, change_pct numeric, n integer, unit text NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (drop_id, feed, state, city, locality, kind, segment, period, name)
);

CREATE OR REPLACE VIEW published.market_rate AS
SELECT DISTINCT ON (m.feed, m.state, m.city, m.locality, m.kind, m.segment, m.period, m.name)
       m.feed, m.state, m.city, m.locality, m.kind, m.segment, m.period, m.name, m.low, m.avg, m.high, m.change_pct, m.n, m.unit, m.drop_id
FROM ext_macpc.market_rate m
LEFT JOIN intake.drop d ON d.id = m.drop_id
ORDER BY m.feed, m.state, m.city, m.locality, m.kind, m.segment, m.period, m.name, COALESCE(d.received_at, 'epoch'::timestamptz) DESC, m.drop_id DESC;

GRANT SELECT ON published.market_rate TO atlas_public;
