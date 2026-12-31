-- City-scoped locality aliases (Plan 1 Task 6). area_alias is global per (alias, source), so a
-- locality name reused by two cities would collide there; this table is scoped by city.
CREATE TABLE locality_alias (
  city_area_id bigint NOT NULL REFERENCES area(id),
  alias_spaced text NOT NULL,   -- folded tokens joined by single spaces (address matching)
  alias_norm text NOT NULL,     -- folded with spaces removed (field matching)
  area_id bigint NOT NULL REFERENCES area(id),
  PRIMARY KEY (city_area_id, alias_spaced)
);
CREATE INDEX locality_alias_norm_idx ON locality_alias(city_area_id, alias_norm);
