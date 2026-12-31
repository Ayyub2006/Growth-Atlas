-- Delhi civic reference (2026-12-07): 2022 State Election Commission delimitation (ward population, colony to ward to assembly constituency) and the
-- public metro station list. Aggregates and reference only; no coordinates (the station list has none and none are invented).
-- One row per source row, keyed by its order in the staged table. The published views serve the newest delivery as a whole (a civic drop is a replace).
CREATE TABLE IF NOT EXISTS ext_macpc.delhi_ward (
    drop_id text NOT NULL, ord integer NOT NULL,
    ward_no integer NOT NULL, ward_name text NOT NULL, ac_no integer NOT NULL, ac_name text NOT NULL,
    total_population integer NOT NULL, sc_population integer,
    loaded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (drop_id, ord)
);

CREATE TABLE IF NOT EXISTS ext_macpc.delhi_colony (
    drop_id text NOT NULL, ord integer NOT NULL,
    ward_no integer NOT NULL, ward_name text NOT NULL, ac_no integer NOT NULL, ac_name text NOT NULL,
    census_ward_no text NOT NULL DEFAULT '', census_town_code text NOT NULL DEFAULT '', eb_numbers text NOT NULL DEFAULT '',
    locality text NOT NULL, total_population integer, sc_population integer,
    loaded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (drop_id, ord)
);
CREATE INDEX IF NOT EXISTS delhi_colony_ward_idx ON ext_macpc.delhi_colony (drop_id, ward_no);

CREATE TABLE IF NOT EXISTS ext_macpc.delhi_metro_station (
    drop_id text NOT NULL, ord integer NOT NULL,
    station_name text NOT NULL, line text NOT NULL, opened text NOT NULL DEFAULT '', opened_year integer, station_layout text NOT NULL DEFAULT '',
    loaded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (drop_id, ord)
);

CREATE OR REPLACE VIEW published.delhi_ward AS
SELECT w.ward_no, w.ward_name, w.ac_no, w.ac_name, w.total_population, w.sc_population, w.drop_id
FROM ext_macpc.delhi_ward w
WHERE w.drop_id = (SELECT x.drop_id FROM ext_macpc.delhi_ward x LEFT JOIN intake.drop d ON d.id = x.drop_id
                   ORDER BY COALESCE(d.received_at, 'epoch'::timestamptz) DESC, x.drop_id DESC LIMIT 1);

CREATE OR REPLACE VIEW published.delhi_colony AS
SELECT c.ward_no, c.ward_name, c.ac_no, c.ac_name, c.census_ward_no, c.census_town_code, c.eb_numbers, c.locality, c.total_population, c.sc_population, c.drop_id
FROM ext_macpc.delhi_colony c
WHERE c.drop_id = (SELECT x.drop_id FROM ext_macpc.delhi_colony x LEFT JOIN intake.drop d ON d.id = x.drop_id
                   ORDER BY COALESCE(d.received_at, 'epoch'::timestamptz) DESC, x.drop_id DESC LIMIT 1);

CREATE OR REPLACE VIEW published.delhi_metro_station AS
SELECT s.station_name, s.line, s.opened, s.opened_year, s.station_layout, s.ord, s.drop_id
FROM ext_macpc.delhi_metro_station s
WHERE s.drop_id = (SELECT x.drop_id FROM ext_macpc.delhi_metro_station x LEFT JOIN intake.drop d ON d.id = x.drop_id
                   ORDER BY COALESCE(d.received_at, 'epoch'::timestamptz) DESC, x.drop_id DESC LIMIT 1);

GRANT SELECT ON published.delhi_ward, published.delhi_colony, published.delhi_metro_station TO atlas_public;
