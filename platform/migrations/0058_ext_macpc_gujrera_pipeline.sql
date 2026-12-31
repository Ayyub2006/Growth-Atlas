-- Third merged intake dataset: GujRERA project pipeline (v6 enrichment of the register for four districts).
-- Aggregates only (district x status). It sits NEXT TO the public register (public.gujrera_latest) and replaces nothing.
-- months_delayed is NOT summarised: in this export it is 0 on every project that carries it.
CREATE TABLE IF NOT EXISTS ext_macpc.gujrera_pipeline_summary (
    drop_id             text NOT NULL,
    state               text NOT NULL,
    district            text NOT NULL,
    status              text NOT NULL,           -- the source's recorded registration status: new | ongoing | completed | other (NOT construction progress)
    projects            integer NOT NULL,
    projects_with_units integer NOT NULL,
    completion_passed   integer NOT NULL,        -- declared completion date has passed while the recorded status is not 'completed' (two register fields compared; NOT verified late delivery)
    units_residential   bigint NOT NULL,         -- units as declared by promoters in the unit inventory
    units_commercial    bigint NOT NULL,
    units_other         bigint NOT NULL,         -- plot, mixed, other
    as_of_min           date NOT NULL,           -- the OLDEST project observation in this row
    as_of               date NOT NULL,           -- the NEWEST project observation in this row (observation dates vary across projects: show the range)
    loaded_at           timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (drop_id, state, district, status)
);

CREATE TABLE IF NOT EXISTS ext_macpc.gujrera_pipeline_coverage (
    drop_id              text NOT NULL,
    state                text NOT NULL,
    district             text NOT NULL,
    projects_total       integer NOT NULL,       -- projects delivered for this district
    projects_with_status integer NOT NULL,       -- status is one of new / ongoing / completed
    projects_with_units  integer NOT NULL,       -- a unit inventory exists
    PRIMARY KEY (drop_id, state, district)
);

-- The site reads, PER (state, district), the drop with the newest observation date (deterministic tie-break on the drop id): a partial later drop
-- improves its own districts and never removes another district's last valid rows. A replay of an older drop changes nothing public.
CREATE OR REPLACE VIEW published.gujrera_pipeline_summary AS
SELECT s.state, s.district, s.status, s.projects, s.projects_with_units, s.completion_passed, s.units_residential, s.units_commercial, s.units_other,
       s.as_of_min, s.as_of, s.drop_id
FROM ext_macpc.gujrera_pipeline_summary s
WHERE s.drop_id = (SELECT x.drop_id FROM ext_macpc.gujrera_pipeline_summary x WHERE x.state = s.state AND x.district = s.district
                   GROUP BY x.drop_id ORDER BY max(x.as_of) DESC, x.drop_id DESC LIMIT 1);

CREATE OR REPLACE VIEW published.gujrera_pipeline_coverage AS
SELECT c.state, c.district, c.projects_total, c.projects_with_status, c.projects_with_units, c.drop_id
FROM ext_macpc.gujrera_pipeline_coverage c
WHERE c.drop_id = (SELECT x.drop_id FROM ext_macpc.gujrera_pipeline_summary x WHERE x.state = c.state AND x.district = c.district
                   GROUP BY x.drop_id ORDER BY max(x.as_of) DESC, x.drop_id DESC LIMIT 1);

GRANT SELECT ON published.gujrera_pipeline_summary, published.gujrera_pipeline_coverage TO atlas_public;
