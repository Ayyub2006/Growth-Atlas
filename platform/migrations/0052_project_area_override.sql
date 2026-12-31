-- Source-cited project -> locality placements for a district-tagged city (GIFT City zones), from the gazetteer YAML
-- (project_zones). Applied ONLY when the address matcher yields the fallback zone ("zone not stated"); an explicit zone or
-- an excluded/outside address wins and goes to locality_review. Every row carries its sources.
CREATE TABLE IF NOT EXISTS project_area_override (
  reg_no       text PRIMARY KEY,
  city_area_id integer NOT NULL REFERENCES area(id),
  area_id      integer NOT NULL REFERENCES area(id),
  sources      text[] NOT NULL CHECK (cardinality(sources) > 0)
);
