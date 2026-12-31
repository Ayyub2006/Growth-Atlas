# City page: data available and blocks to add (2026-11-29)

Nash: "analyze the database or what other data is available and what other blocks can be added to the city page".
Method: read the API routes, migrations 0041 to 0058, the intake contracts and the published datasets. Status below is what the Ahmedabad page can draw today.

## On the page now (city data wall, `CityDashboard.tsx`)
| Panel | Source (API) | Chart |
|---|---|---|
| Headline strip (median flat asking, median gross yield, RBI and NHB yearly change, registered projects, usable listings) | `cities/{c}/market`, `india/series`, `districts/{d}/supply` | KPI tiles + sparklines |
| Flat asking range by area | `cities/{c}/market` (typical band, 10+ listings) | range bars |
| Buy price against rent | same | scatter with 3 / 5 / 7 % yield rays |
| Gross asking yield, top and bottom areas | same | bars |
| RBI HPI and NHB RESIDEX | `india/series` | lines |
| Projects by declared start year, completion year | `districts/{d}/supply` | columns |
| Registration status | dataset `gujrera_pipeline_summary` | ring |
| Project types, declared units, units due by year | `districts/{d}/supply`, `supply/units/district/{d}` | bars, ring, columns |
| New starts by area (3 years) | `cities/{c}/area-growth` | bars |
| Developers | `data/promoters.json` (GujRERA public pages) | bars |
| Flat asking by bedrooms; flats for sale by bedrooms; listing type mix | `bhk/city/...`, `states/{s}/stats` | range bars, columns, ring |

## Data that exists but is not on the city page yet
| Data | Where | Needed to show it | Candidate block |
|---|---|---|---|
| Price history per area (asking bands by capture date) | table `market_card_history`, view `published.market_trend` | an API route; only 3 capture days so far (25 to 27 Nov), so a trend is premature | "Asking price over time" once 4+ captures exist; show capture count honestly |
| Government land rates (jantri), 1,822 survey rows, 4 districts | **built 2026-11-29**: migration 0059, `merge_jantri.py`, dataset `jantri_village_rate` (village x land type, min / median / max of column j1) | post-deploy: `relabel --only jantri_rates_gujarat` then `merge --dataset jantri` | "Statutory rate by village" panel (renders only once published). Unit and meaning of j1 / j2 are not stated by the export: shown as source columns, context only |
| Per-source asking medians and P10/P90 by bedrooms | datasets `gujarat_listing_summary`, `city_listing_summary` | already served; compare block exists | small multiples: one range bar per portal per bedroom |
| GujRERA v6 enrichment: land area, PIN code, 178 project costs, 54 areas, 2 changed dates | intake drop `v6_full_20261127` | publish a contract view (migration + merge) | "Project size" histogram (land area), cost per project distribution, PIN heat |
| Listing age and freshness (`first_seen`, `last_seen`, `n_sightings`) | `fact.listing` | aggregate view + route | "How long listings stay up" histogram; stale-share |
| Carpet / built-up area and implied price per sq ft | `fact.listing.area_card_sqft`, `area_basis` | aggregate view + route | per-sq-ft distribution and area ladder (the live page shows ranges per sq ft only in a table) |
| Commercial buy / rent by area | `market_card_calc` (segment commercial) | already in the market API per city; area level not charted | office / shop rent per month by area |
| 75 family-routed v6 tables (reference, context, places) | intake staging | contract per table (see `NEXT_DATA_PUBLICATION_PLAN_20261128.md`) | amenities / transit context near areas, only after review |
| Planning notices (AUDA) | `context/planning-notices` | exists | timeline of notices by scheme |
| Visitor demand (searches, page views by area) | `analytics.rollup_*` | privacy review first; aggregates only | "Most viewed areas" (only if published as masked aggregates) |

## Order proposed
1. Jantri by village (small, official, new): route + ranked bars.
2. Listing age and price per sq ft (the data is already in `fact.listing`): one aggregate view, two panels.
3. v6 GujRERA enrichment (land area, costs): contract, merge, then project-size panels.
4. Price history once four or more capture days exist.
Every new panel keeps the rule used on the wall: the takeaway sentence is computed from the drawn numbers, each panel names source and date, and approximate figures are labelled as asking or declared, never as sale or delivery.
