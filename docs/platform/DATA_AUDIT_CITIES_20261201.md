# Data audit: city-level cities (Delhi, Kolkata, Hyderabad, Ghaziabad, Jaipur, Lucknow, Kanpur, Chandigarh, Thiruvananthapuram) - 2026-12-01

Finding (Nash was right): we published only the portal SUMMARY (city x type x bedrooms: p10 / median / p90 / n). The listing-level data MacPc delivered is mostly unused.

## A. Delivered, on this box, unused (batch2: 256,598 rows, Delhi + Ghaziabad + Hyderabad + Kolkata; file /root/atlas-data/drops-20261130/batch2-v2/*.zip)
Share of rows carrying each field (Delhi Portal A / Portal B):
- locality 100% / 100% (Portal B: 658 Delhi localities; Portal A: 2,146 with dirty values such as "New", "Delhi")
- area_sqft 91% / 100%, price per sqft 88% / 96%
- latitude, longitude: Portal B only, 36% (Delhi) to 57% (Kolkata)
- possession status 77% / 100%, furnishing 66% / 73%, floor 74% / 64%, facing 44% / 55%, bathrooms 69% / 86%, parking 16% / 62%
- seller type (owner or broker) 100%, resale or new 47% / 100%, project name 83% / 2%
- RERA id ~0%.
The other five cities came in the 11-27 batch (same shape). Nothing below the summary level reaches the site.

## B. On Drive, never imported
- 21 per-city files dated 2026-12-01 (newer than the 11-28 capture we use): Delhi, Kolkata, Hyderabad, Ghaziabad, Jaipur, Lucknow, Kanpur, Chandigarh, Thiruvananthapuram AND 11 cities we have no page for: Bengaluru, Chennai, Mumbai, Navi Mumbai, Noida, Greater Noida, Gurugram, Patna, Bhubaneswar, Kochi, Howrah. Sizes 29 KB to 193 MB (Delhi 181 MB). All 11 new cities already have RBI HPI series in our DB (Bengaluru, Chennai, Mumbai, Navi Mumbai, Noida, Greater Noida, Gurugram, Patna, Bhubaneswar, Kochi, Howrah).
- These files are too large to pull through the Drive connector; they need a download onto this box.

## C. Government data
- RBI house price index: loaded (18 cities, 20 quarters), used. NHB RESIDEX: loaded (50 cities, 5 dates to Mar 2025), used on pages that have it.
- SIBCS (RBI bank credit by sector, Mar 2026): NOT loaded. National only (housing loans Rs 33.6 lakh crore, +11.5% y/y; commercial real estate +19.9%; HFCs +15.5%): a "national context" block, not city data.
- ESTATES (RBI state finances, budget heads by state and year): NOT loaded; state level; whether stamp-duty lines are in it is unchecked.
- Census, MoSPI and municipal data: nothing delivered.

## D. What the unused fields enable (Template 2 blocks, aggregates only, no single listing shown)
1. Price per sq ft by size and type (the metric buyers use) 2. Top localities by listings and by median Rs/sqft (ranked, 10+ listings) 3. Locality map from lat/long (Portal B subset) 4. Owner vs broker share 5. Resale vs new 6. Ready to move vs under construction 7. Furnishing premium on rent 8. Typical home size (sq ft) by type 9. Project-level counts where a name exists 10. Floor mix. City pages for the 11 new cities.
