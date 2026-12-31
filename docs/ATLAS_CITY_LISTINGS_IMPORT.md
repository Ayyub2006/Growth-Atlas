# Import: complete listing snapshot for 5 non-Gujarat cities (for the Atlas main DB)

**What it is:** 85,292 listings for Chandigarh (8,175), Jaipur (26,912), Kanpur (5,074), Lucknow (42,316) and Thiruvananthapuram (2,815), from MagicBricks (55,620) and Square Yards (29,672); 54,288 for sale, 31,004 for rent. One snapshot taken 26-27 Nov 2026 (`as_of_date`). Supplied as a JSON sheet by Nash, collected by someone else; every listing and every column is here except what is listed under "Removed".

**Files:** `listings_other_cities_2026-11-27.csv` (73 MB, UTF-8, header row, quoted newlines inside descriptions), `schema.sql` (table `external_listing_snapshot`, types inferred, primary key `(source_platform, property_id)`), `import.sh` (psql `\copy`, idempotent per batch), `verify.sql`, `MANIFEST.json` (row count, per-column non-null counts, SHA-256 of CSV and of the source file).

**Load:** `DATABASE_URL=postgres://... ./import.sh`. It was rehearsed on a Postgres 16-class database: 85,292 rows, 85,292 distinct keys, per-city counts as above, 0 errors. Rename the table to the Atlas convention if needed.

## Removed (the only differences from the source sheet)
- `seller_name` column (broker / owner names): dropped. `seller_type` (Broker / Owner / Builder) is kept.
- Phone numbers and e-mail addresses in free text: in `description` the whole sentence that holds one is replaced by `[contact detail removed]` (this also removes a name written next to a number); if a number is split across sentences the whole description becomes `[contact detail removed]`; in `title`, `project_name`, `address`, `locality` the number is replaced by `[removed]`. 216 rows are affected; they have `contact_redacted = true`.
- Added: `contact_redacted` (boolean) and `import_batch` (`2026-11-27-other-cities`).
- Untouched on purpose: `url`, `image_url`, `property_id` (long digit runs are identifiers), prices, areas, coordinates.
- Do not show `url` or `title` publicly (internal lineage only), same rule as the Gujarat drops. The website must never display seller or contact data.

## How to use it
1. **These are ASKING prices and rents, one day's snapshot.** Use them for levels (median asking price per sq ft, rent per sq ft, implied gross yield by city and type), never for a trend and never mixed with the RBI / NHB / BIS indices.
2. `price_inr` is the total price for sale rows and the MONTHLY rent for rent rows (`transaction_type`). `price_per_sqft` is derived (92% filled); `listed_price_per_sqft` is the site's own figure (37%).
3. Filter before averaging: sale price per sq ft between 800 and 100,000 rupees, monthly rent per sq ft between 3 and 500 (89% of rows pass). Use medians and quartiles, not means. Group by `city`, `transaction_type`, `property_type` (Residential / Plot / Commercial); do not mix types.
4. `area_basis` and `area_unit_original` say what the area was; `area_sqft` is already converted. Treat a Plot's price per sq ft separately from built-up property.
5. Medians from this file (residential, asking): Chandigarh sale ₹8,958 per sq ft / rent ₹20; Jaipur ₹6,897 / ₹21; Kanpur ₹6,500 / ₹16; Lucknow ₹7,031 / ₹15; Thiruvananthapuram ₹6,286 / ₹15. Implied gross yields 2.5-3.7%. The aggregated table is also in the reference zip as `city_listings/asking_price_levels_5_cities`.
6. Locality and project fields are as the portals spell them; they are NOT yet resolved against the Atlas place layer (that exists for Gujarat only).
7. Developer-quoted or builder rows (`seller_type = Builder`, 946 rows) are not separated from resale asking prices here: exclude them from resale medians if you need clean resale levels.
