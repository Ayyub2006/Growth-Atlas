-- GujRERA booked / unbooked units (MacPc block inventory, 2026-12-09 drop) joined into the existing pipeline summary.
-- Aggregates only (district x status). Booked = units the promoter has declared booked on the register: not verified sales.
ALTER TABLE ext_macpc.gujrera_pipeline_summary
    ADD COLUMN IF NOT EXISTS units_booked          bigint  NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS units_unbooked        bigint  NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS projects_with_booking integer NOT NULL DEFAULT 0;  -- projects with at least one readable booked/unbooked block line

ALTER TABLE ext_macpc.gujrera_pipeline_coverage
    ADD COLUMN IF NOT EXISTS projects_with_booking integer NOT NULL DEFAULT 0;

CREATE OR REPLACE VIEW published.gujrera_pipeline_summary AS
SELECT s.state, s.district, s.status, s.projects, s.projects_with_units, s.completion_passed, s.units_residential, s.units_commercial, s.units_other,
       s.as_of_min, s.as_of, s.drop_id, s.units_booked, s.units_unbooked, s.projects_with_booking
FROM ext_macpc.gujrera_pipeline_summary s
WHERE s.drop_id = (SELECT x.drop_id FROM ext_macpc.gujrera_pipeline_summary x WHERE x.state = s.state AND x.district = s.district
                   GROUP BY x.drop_id ORDER BY max(x.as_of) DESC, x.drop_id DESC LIMIT 1);

CREATE OR REPLACE VIEW published.gujrera_pipeline_coverage AS
SELECT c.state, c.district, c.projects_total, c.projects_with_status, c.projects_with_units, c.drop_id, c.projects_with_booking
FROM ext_macpc.gujrera_pipeline_coverage c
WHERE c.drop_id = (SELECT x.drop_id FROM ext_macpc.gujrera_pipeline_summary x WHERE x.state = c.state AND x.district = c.district
                   GROUP BY x.drop_id ORDER BY max(x.as_of) DESC, x.drop_id DESC LIMIT 1);

GRANT SELECT ON published.gujrera_pipeline_summary, published.gujrera_pipeline_coverage TO atlas_public;
