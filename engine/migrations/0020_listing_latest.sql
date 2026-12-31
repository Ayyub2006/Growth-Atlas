-- One current row per listing: the same card seen again (a re-crawl, a re-parse with a newer adapter version, an overlapping page)
-- collapses to its latest observation. Observation history stays in listing_observation; consumers read this view.
CREATE VIEW listing_latest AS
SELECT DISTINCT ON (source_id, listing_key) *
FROM (
    SELECT lo.*,
           md5(coalesce(lo.raw ->> 'link', '') || '|' || coalesce(lo.title, '') || '|' || coalesce(lo.area_sqft::text, '')) AS listing_key,
           r.adapter_version
    FROM listing_observation lo
    JOIN record r ON r.id = lo.record_id
) observed
ORDER BY source_id, listing_key, observed_at DESC, adapter_version DESC, id DESC;
