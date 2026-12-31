-- listing_latest: a listing is identified by its link and title; the area is a value that a re-parse can correct (for example
-- Square Yards sq-yd listings whose unit was first assumed to be sqft), so it must not be part of the identity.
CREATE OR REPLACE VIEW listing_latest AS
SELECT DISTINCT ON (source_id, listing_key) *
FROM (
    SELECT DISTINCT ON (lo.source_id, lo.snapshot_sha256, md5(coalesce(lo.raw ->> 'link', '') || '|' || coalesce(lo.title, '')))
           lo.*,
           md5(coalesce(lo.raw ->> 'link', '') || '|' || coalesce(lo.title, '')) AS listing_key,
           r.adapter_version
    FROM listing_observation lo
    JOIN record r ON r.id = lo.record_id
    ORDER BY lo.source_id, lo.snapshot_sha256, md5(coalesce(lo.raw ->> 'link', '') || '|' || coalesce(lo.title, '')), r.adapter_version DESC, lo.id DESC
) per_snapshot
ORDER BY source_id, listing_key, observed_at DESC, id DESC;
