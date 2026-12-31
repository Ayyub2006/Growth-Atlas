# Analysis of gujarat_real_estate_atlas_complete.csv (Drive, "Atlas Data", created 2026-11-25)

File: 12,312 rows x 30 columns, 5,299,087 bytes, SHA-256 067cadf3b8a13a6554cd5d65401f78401df429bbba921a6b715fe19c9787ea8a.
Sources: MagicBricks 7,704; SquareYards 3,937; OpenData-PyPI 499; five builder sites 172. Cities: 29 (Ahmedabad 3,140, Surat 2,060, Vadodara 1,941, Gandhinagar 1,135, Rajkot 1,046).

## What is missing against the plans
- No listing date, first-seen date or as-of date on any row (data contract: dates, dated versions, as-of).
- MagicBricks (62% of rows): url is the junk string `https://www.magicbricks.comjavascript:void(0)` on 7,703 rows, no project, no bedrooms, bathrooms, floor, seller. No listing-level identity, so no dedupe, no cross-source overlap check, no lineage.
- SquareYards: 641 rows share one generic category URL; 47% have bedrooms, 30% project name.
- No latitude or longitude, no RERA registration number, no area basis (carpet / built-up / super built-up), no price basis (asking vs other), no locality id (names only).
- 35% of Ahmedabad rows (1,102 of 3,140) have locality = "Ahmedabad" (no real locality); only 1,620 of 3,140 match our 80-locality gazetteer; 103 distinct localities unmatched (Dholera, Rancharda, Chandlodia, Vatva ...).
- Only 47 of 365 named Ahmedabad projects match a crawled GujRERA project by name (1,143 of 4,881 Ahmedabad projects crawled so far; no RERA numbers to join on).

## Corruption and contamination
- Price per sq ft: 368 MagicBricks and 55 SquareYards rows above 100,000 per sq ft (max 222,400,000); 93 below 500. The file's own state average of 204,023 per sq ft is therefore wrong. Likely area unit or price scale errors (Sq.Yd. 911 rows, Acre 17 rows, Sq.Mt. 507 rows).
- 139 rows have a blank or zero price although price_per_sqft is filled on every row (derived or imputed).
- 1,069 exact duplicates (same source, locality, price, area).
- Modelled columns filled on 100% of rows: estimated_gross_rental_yield_pct (7 distinct values; 3.5 on 11,049 rows), estimated_monthly_rent_inr, institutional_corridor, institutional_tier, institutional_rating, benchmark_rate_locality_sqft (80%). These are assigned, not observed; they must not enter any observed-price blend.
- builder_name is the placeholder "Private Developer / Resale" on 11,796 rows and "View Number" (a masked contact) on 172; seller_name "View Number" on 353. No real person names found.
- OpenData-PyPI (499 rows): every field filled including bedrooms, floor; price per sq ft range is narrow (median 5,143, max 16,250). Looks like a generated sample set; provenance unverified.

## Recommendation
Treat as an unverified intake, not a source. Keep raw; load only rows with a listing-level identity; flag outliers; drop modelled columns from the observed layer; ask the producer for per-listing URLs, scrape dates and locality ids before MagicBricks rows are used.
