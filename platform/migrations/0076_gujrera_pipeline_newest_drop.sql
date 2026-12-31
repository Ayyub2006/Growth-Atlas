-- Tie-break fix: when two drops carry the same newest observation date for a district (MacPc re-delivers the same project observations
-- with new detail such as booking), the drop RECEIVED last wins, not the one with the larger drop id. received_at is immutable, so replaying an older drop still changes nothing public.
CREATE OR REPLACE VIEW published.gujrera_pipeline_summary AS
SELECT s.state, s.district, s.status, s.projects, s.projects_with_units, s.completion_passed, s.units_residential, s.units_commercial, s.units_other,
       s.as_of_min, s.as_of, s.drop_id, s.units_booked, s.units_unbooked, s.projects_with_booking
FROM ext_macpc.gujrera_pipeline_summary s
WHERE s.drop_id = (SELECT x.drop_id FROM ext_macpc.gujrera_pipeline_summary x LEFT JOIN intake.drop d ON d.id = x.drop_id
                   WHERE x.state = s.state AND x.district = s.district
                   GROUP BY x.drop_id, d.received_at ORDER BY max(x.as_of) DESC, d.received_at DESC NULLS LAST, x.drop_id DESC LIMIT 1);

CREATE OR REPLACE VIEW published.gujrera_pipeline_coverage AS
SELECT c.state, c.district, c.projects_total, c.projects_with_status, c.projects_with_units, c.drop_id, c.projects_with_booking
FROM ext_macpc.gujrera_pipeline_coverage c
WHERE c.drop_id = (SELECT x.drop_id FROM ext_macpc.gujrera_pipeline_summary x LEFT JOIN intake.drop d ON d.id = x.drop_id
                   WHERE x.state = c.state AND x.district = c.district
                   GROUP BY x.drop_id, d.received_at ORDER BY max(x.as_of) DESC, d.received_at DESC NULLS LAST, x.drop_id DESC LIMIT 1);

GRANT SELECT ON published.gujrera_pipeline_summary, published.gujrera_pipeline_coverage TO atlas_public;
