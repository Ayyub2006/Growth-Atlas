-- A city may belong to a district that is not its own name (GIFT City is a city under Gujarat in Gandhinagar district).
-- publish assigns a city's GujRERA projects by this district; a city with no row here uses its own name, as before.
-- exclude_phrases: word runs that must never count as a place name (e.g. "Shree Hari Gift City", an unrelated development).
CREATE TABLE IF NOT EXISTS city_district (
  city_area_id bigint PRIMARY KEY REFERENCES area(id),
  district_norm text NOT NULL CHECK (district_norm = lower(btrim(district_norm)) AND district_norm <> ''),
  exclude_phrases text[] NOT NULL DEFAULT '{}',
  fallback_area_id bigint REFERENCES area(id)  -- matched only when no other locality of the city is named ("GIFT City (zone not stated)")
);

GRANT SELECT ON city_district TO atlas_admin;  -- the importer and publish run as atlas_admin and read it when matching addresses
