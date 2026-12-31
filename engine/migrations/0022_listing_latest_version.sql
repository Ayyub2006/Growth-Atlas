-- listing_latest: within one page snapshot the newest adapter version wins (a re-parse stamps its rows a moment earlier than the original
-- crawl, so ordering by timestamp alone kept the stale parse); across snapshots the latest sighting still wins.
CREATE OR REPLACE VIEW listing_latest AS
SELECT DISTINCT ON (source_id, listing_key) *
FROM (
    SELECT DISTINCT ON (lo.source_id, lo.snapshot_sha256, md5(coalesce(lo.raw ->> 'link', '') || '|' || coalesce(lo.title, '') || '|' || coalesce(lo.area_sqft::text, '')))
           lo.*,
           md5(coalesce(lo.raw ->> 'link', '') || '|' || coalesce(lo.title, '') || '|' || coalesce(lo.area_sqft::text, '')) AS listing_key,
           r.adapter_version
    FROM listing_observation lo
    JOIN record r ON r.id = lo.record_id
    ORDER BY lo.source_id, lo.snapshot_sha256, md5(coalesce(lo.raw ->> 'link', '') || '|' || coalesce(lo.title, '') || '|' || coalesce(lo.area_sqft::text, '')), r.adapter_version DESC, lo.id DESC
) per_snapshot
ORDER BY source_id, listing_key, observed_at DESC, id DESC;
