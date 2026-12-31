-- Fourth merged intake dataset: Jantri (Gujarat statutory land-rate) village x land type aggregates from the v6 rates export.
-- Statutory rates are CONTEXT, never a market price and never blended with asking prices. Aggregates only (survey-level rows are not republished).
-- The export names its rate columns j1 / j2 and states no unit: they are kept under those source names; the statutory convention is rupees per sq m (unverified here).
CREATE TABLE IF NOT EXISTS ext_macpc.jantri_village_rate (
    drop_id    text NOT NULL,
    state      text NOT NULL,
    district   text NOT NULL,
    taluka     text NOT NULL,
    village    text NOT NULL,           -- the source village name with any TPS / draft suffix removed ("Nikol - draft submitted T.P.S. 101" -> "Nikol")
    land_type  text NOT NULL,           -- the source's land / use class, as published ("Residential - Flat / Apartment", "Non-Agriculture Land (Open Plot)", ...)
    survey_rows integer NOT NULL,       -- survey-level rows with a usable rate behind this aggregate
    j1_min     numeric NOT NULL,
    j1_median  numeric NOT NULL,
    j1_max     numeric NOT NULL,
    j2_median  numeric,                 -- the second rate column of the source; its meaning is not stated in the export
    as_of_min  date NOT NULL,
    as_of      date NOT NULL,           -- newest observation of a row behind this aggregate
    loaded_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (drop_id, state, district, taluka, village, land_type)
);

CREATE TABLE IF NOT EXISTS ext_macpc.jantri_coverage_district (
    drop_id        text NOT NULL,
    state          text NOT NULL,
    district       text NOT NULL,
    rows_total     integer NOT NULL,    -- survey-level rows delivered for the district
    rows_with_rate integer NOT NULL,    -- status ok and a numeric j1 above zero
    villages_total integer NOT NULL,
    villages_with_rate integer NOT NULL,
    PRIMARY KEY (drop_id, state, district)
);

-- PER (state, district) the drop with the newest observation wins (tie: drop id): a later partial drop never erases another district's last valid rows.
CREATE OR REPLACE VIEW published.jantri_village_rate AS
SELECT s.state, s.district, s.taluka, s.village, s.land_type, s.survey_rows, s.j1_min, s.j1_median, s.j1_max, s.j2_median, s.as_of_min, s.as_of, s.drop_id
FROM ext_macpc.jantri_village_rate s
WHERE s.drop_id = (SELECT x.drop_id FROM ext_macpc.jantri_village_rate x WHERE x.state = s.state AND x.district = s.district
                   GROUP BY x.drop_id ORDER BY max(x.as_of) DESC, x.drop_id DESC LIMIT 1);

CREATE OR REPLACE VIEW published.jantri_village_coverage AS
SELECT c.state, c.district, c.rows_total, c.rows_with_rate, c.villages_total, c.villages_with_rate, c.drop_id
FROM ext_macpc.jantri_coverage_district c
WHERE c.drop_id = (SELECT x.drop_id FROM ext_macpc.jantri_village_rate x WHERE x.state = c.state AND x.district = c.district
                   GROUP BY x.drop_id ORDER BY max(x.as_of) DESC, x.drop_id DESC LIMIT 1);

GRANT SELECT ON published.jantri_village_rate, published.jantri_village_coverage TO atlas_public;
