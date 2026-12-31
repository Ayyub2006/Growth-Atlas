-- Developer research intake (Nash 2026-12-12, plan Task 5). MacPc collects public facts about a builder; Atlas shows them on /gujarat/developers/{slug}.
-- developer_id is the web/data/promoters.json id ("name-slug|type-slug"); the page also needs the district, so a builder is keyed by (developer_id, district).
-- Deliveries accumulate (per-key newest wins, like every other ext_macpc dataset); nothing here is read until a delivery exists, and the page says so.
-- Rules baked into the schema, not left to the page:
--   * a quote is at most 15 words and 120 characters (a short excerpt with its link, never a copy of the post);
--   * mentions are shown only for a builder with at least 5 of them from at least 2 different sources (otherwise the view returns nothing);
--   * no contact column exists anywhere in these tables.
CREATE TABLE IF NOT EXISTS ext_macpc.developer_web (
    drop_id        text NOT NULL,
    developer_id   text NOT NULL,
    district       text NOT NULL,
    website_url    text,
    founded_year   integer CHECK (founded_year IS NULL OR founded_year BETWEEN 1900 AND 2100),
    group_name     text,
    summary        text,
    source_url     text NOT NULL,
    fetched_at     timestamptz NOT NULL,
    loaded_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (drop_id, developer_id, district)
);

CREATE TABLE IF NOT EXISTS ext_macpc.developer_project_ext (
    drop_id           text NOT NULL,
    developer_id      text NOT NULL,
    district          text NOT NULL,
    project_key       text NOT NULL,   -- reg_no when the project is in GujRERA, else lower(project name || '|' || city)
    project_name      text NOT NULL,
    city              text,
    status            text NOT NULL CHECK (status IN ('completed', 'ongoing', 'planned')),
    units_total       integer CHECK (units_total IS NULL OR units_total >= 0),
    units_sold        integer CHECK (units_sold IS NULL OR units_sold >= 0),
    units_built       integer CHECK (units_built IS NULL OR units_built >= 0),
    area_planned_sqft numeric CHECK (area_planned_sqft IS NULL OR area_planned_sqft >= 0),
    area_built_sqft   numeric CHECK (area_built_sqft IS NULL OR area_built_sqft >= 0),
    area_sold_sqft    numeric CHECK (area_sold_sqft IS NULL OR area_sold_sqft >= 0),
    source_url        text NOT NULL,
    as_of             date NOT NULL,
    loaded_at         timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (drop_id, developer_id, district, project_key)
);

CREATE TABLE IF NOT EXISTS ext_macpc.developer_mention (
    drop_id        text NOT NULL,
    developer_id   text NOT NULL,
    district       text NOT NULL,
    source_site    text NOT NULL,
    url            text NOT NULL,
    mentioned_on   date NOT NULL,
    excerpt        text NOT NULL CHECK (length(excerpt) <= 120 AND cardinality(regexp_split_to_array(btrim(excerpt), '\s+')) <= 15),
    topic          text,
    polarity       text CHECK (polarity IS NULL OR polarity IN ('positive', 'negative', 'neutral', 'mixed')),
    fetched_at     timestamptz NOT NULL,
    loaded_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (drop_id, developer_id, district, url)
);

CREATE OR REPLACE VIEW published.developer_web AS
SELECT DISTINCT ON (developer_id, district) developer_id, district, website_url, founded_year, group_name, summary, source_url, fetched_at
FROM ext_macpc.developer_web ORDER BY developer_id, district, fetched_at DESC, drop_id DESC;

CREATE OR REPLACE VIEW published.developer_project_ext AS
SELECT DISTINCT ON (developer_id, district, project_key) developer_id, district, project_key, project_name, city, status, units_total, units_sold, units_built,
       area_planned_sqft, area_built_sqft, area_sold_sqft, source_url, as_of
FROM ext_macpc.developer_project_ext ORDER BY developer_id, district, project_key, as_of DESC, drop_id DESC;

-- Mentions: the newest copy of each link, and only for a builder with at least 5 of them from at least 2 sources.
CREATE OR REPLACE VIEW published.developer_mention AS
WITH latest AS (
  SELECT DISTINCT ON (developer_id, district, url) developer_id, district, source_site, url, mentioned_on, excerpt, topic, polarity, fetched_at
  FROM ext_macpc.developer_mention ORDER BY developer_id, district, url, fetched_at DESC, drop_id DESC
), enough AS (
  SELECT developer_id, district FROM latest GROUP BY developer_id, district HAVING count(*) >= 5 AND count(DISTINCT source_site) >= 2
)
SELECT l.* FROM latest l JOIN enough e USING (developer_id, district);

GRANT SELECT ON published.developer_web, published.developer_project_ext, published.developer_mention TO atlas_public;
