-- Places: the area / city / district / state hierarchy, spellings, and the wiring from listings to places (docs/PLACES.md).
CREATE TABLE place (
    id          text PRIMARY KEY,                      -- readable path: gj, gj/gandhinagar, gj/gandhinagar/gift-city
    name        text        NOT NULL,
    kind        text        NOT NULL CHECK (kind IN ('state', 'district', 'city', 'area')),
    parent_id   text        REFERENCES place (id),     -- the real administrative parent
    district_id text,                                  -- geo id from config/geo (informational)
    verified    boolean     NOT NULL DEFAULT false,
    origin      text        NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX place_parent ON place (parent_id);

CREATE TABLE place_alias (
    alias    text NOT NULL,                            -- folded spelling
    place_id text NOT NULL REFERENCES place (id),
    scope_id text NOT NULL DEFAULT '',                 -- '' = anywhere, else only under this place
    origin   text NOT NULL,
    PRIMARY KEY (alias, place_id, scope_id)
);
CREATE INDEX place_alias_alias ON place_alias (alias);

CREATE TABLE place_link (
    place_id   text NOT NULL REFERENCES place (id),
    related_id text NOT NULL REFERENCES place (id),
    relation   text NOT NULL,                          -- listed_under
    PRIMARY KEY (place_id, related_id, relation)
);

CREATE TABLE listing_place (
    listing_key   text        NOT NULL,
    source_id     text        NOT NULL,
    place_id      text        NOT NULL REFERENCES place (id),
    role          text        NOT NULL CHECK (role IN ('canonical', 'ancestor', 'claimed')),
    method        text        NOT NULL,
    score         real        NOT NULL,
    raw_locality  text        NOT NULL DEFAULT '',
    claimed_city  text        NOT NULL DEFAULT '',
    resolved_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (listing_key, place_id, role)
);
CREATE INDEX listing_place_place ON listing_place (place_id, role);

CREATE TABLE place_unresolved (
    source_id  text        NOT NULL,
    raw_norm   text        NOT NULL,
    raw_sample text        NOT NULL,
    city_hint  text        NOT NULL DEFAULT '',
    n          integer     NOT NULL DEFAULT 1,
    last_seen  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (source_id, raw_norm, city_hint)
);
