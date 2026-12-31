# v6 MagicBricks Gujarat sale `listings_latest` vs the live `fact.listing` feed (2026-11-28, read-only)

Join: `'mb:sale:' || listing_id_native` = `fact.listing.identity_key` (family magicbricks, listing_type sale). Nothing merged or published.

## The headline correction: "latest" is not one row per listing
- v6 table: **49,030 rows but only 24,856 distinct listing ids** (10,994 ids once, 7,369 twice, 6,493 three to seven times). The same listing appears on several search pages and on both capture days (25 and 26 Nov), each with its own `listing_key` and URL. Counting rows overstates supply about 2x. Any adapter must keep one row per `listing_id_native` (newest `observed_at`).
- Priced distinct listings: 23,390 (23,377 inside the Rs 1 lakh to Rs 500 crore bounds).

- Confirmed by an independent check: 49,030 distinct `listing_key` (an internal key per search-page row) but 24,856 distinct `listing_id`. Of the 13,862 ids that repeat, only 3 change city and only 8 change price (all 8 between the two capture days), so a deterministic "newest `observed_at`, then `listing_key`" pick per `listing_id_native` loses almost nothing. Dedupe key: `listing_id_native` (+ transaction type; city only as a tie check).

## Identity overlap (distinct listings)
| | listings |
|---|---|
| v6 | 24,856 |
| live fact feed (MagicBricks sale) | 19,100 |
| in both | 14,840 (60% of v6) |
| v6 only | 10,016 (flats 9,000+, mostly Ahmedabad, Gandhinagar, Vadodara) |
| fact only | 4,260 (listings not in this capture) |
Price agrees on the overlap: 29,369 equal; 12 differ (of the joined pairs).

## Price distribution, Ahmedabad flats for sale (asking, Rs)
| source | listings | p10 | median | p90 |
|---|---|---|---|---|
| v6 latest, deduplicated | 8,549 | 4,600,000 | 10,000,000 | 33,500,000 |
| live fact feed | 2,782 | 4,500,000 | 11,000,000 | 37,500,000 |
The shapes agree (median within 10%); v6 simply has about 3x the listings. The live feed keeps only listings that pass its link/quality tiers (tier A 3,683, C 14,295, X 1,122; 1,048 `no_price`), so it is a locality-linked subset, while v6 also carries city-level listings with no locality link.

## What this means
- v6 listings is **not** a replacement and not a duplicate: it is a larger, differently scoped capture (city-level volume, 25 to 26 Nov) of the same source.
- **Best use:** a separate, labelled **Gujarat city asking-summary** (same model as the five-city dataset: source x capture date x type x bedrooms, n >= 5, exclusion receipt), built from `listings_latest` only (never `observations`, which is history), deduplicated by `listing_id_native`. It adds city-level Gujarat coverage next to, never over, the current locality ranges.
- Before building: add a `gujarat_city_listings` contract (key `listing_id_native`, dedupe rule, `pii_reviewed` for `price_inr`), generalise `merge_city_listings` to take the staged table name and dedupe key, rehearse on the throwaway DB, then publish as a second dataset with its own catalog row.
