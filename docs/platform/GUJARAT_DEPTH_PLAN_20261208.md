# Gujarat-first depth plan: gaps and the MacPc collection request (Nash 2026-12-08)

Goal (Nash): Atlas is Gujarat-first, with every city and every area covered in depth. MacPc owns all collection; Atlas builds, imports and publishes. Source names stay anonymous (Source A/B/C).

## 1. Gaps found (live data, 2026-12-08)
| # | Gap | Evidence | Fix |
|---|---|---|---|
| 1 | Nine districts have no listings (corrected 2026-12-08: first draft compared district names to city names, so Banaskantha, Kutch, Kheda, Panchmahal and Dahod looked empty but are covered via Palanpur, Bhuj/Gandhidham, Nadiad, Godhra, Dahod) | zero seeds: Gir Somnath, Aravalli, Sabarkantha, Tapi, Chhota Udepur, Mahisagar, Narmada, Botad, Devbhumi Dwarka | MacPc added their HQ towns; extend to the next towns per district once data flows |
| 2 | Long tail of thin areas | 2,164 sale localities, only 228 have 30+ listings, 1,607 have under 10 | monitor depth per area; raise crawl depth for areas under 30; merge sub-spellings via the name-key twin |
| 3 | Ahmedabad dominates | 39,869 of 70,010 sale listings (57%); Surat 7,101, Vadodara 8,216, Rajkot 1,989 | cap Ahmedabad re-crawl at what is needed; shift budget to Surat, Rajkot, Bhavnagar, Jamnagar |
| 4 | Area missing on listings | Ahmedabad 11,930 of 39,869 and Gandhinagar 2,952 of 7,781 have no area, so no Rs/sq ft | collect carpet, built-up and super built-up where shown; keep area basis |
| 5 | One-shot snapshot, no history | observations span 5 days (29 Nov-3 Dec) | repeat twice a month, same keys, so Atlas can compute locality price drift and days on market |
| 6 | Source concentration | Source A 215k rows, Source B 11k, Source C (IndiaProperty-type) 255 | add or deepen a second and third source per city; use as cross-check |
| 7 | Rent depth | 15 cities have rent; Ahmedabad 32.6k, Vadodara 4.6k, Surat 3.6k, Rajkot 0.7k | extend rent to every city that has sale listings; needed for yield |
| 8 | Booking data stops at 4 areas of the map | unit_booking only Ahmedabad, Gandhinagar, Vadodara (+GIFT) | MacPc to deliver RERA unit-level booking for Surat, Rajkot, Bhavnagar, Jamnagar, Kutch, others |
| 9 | Plots and land | 5,143 plot listings in one source, nothing published | publish a plot and land block (price per sq yd) with Jantri gap |
| 10 | Commercial and rent-out use | 13k commercial listings staged (office 9,056; shop 2,647) | publish a commercial block (rent per sq ft, yield) |
| 11 | Locality tables not published for Gujarat | `city_locality_summary` has no Gujarat rows; `locality_card` only 9 cities | publish locality summaries for every Gujarat city, not just 9 |
| 12 | Price history | none besides RBI HPI and NHB Residex at city level | build a Gujarat monthly price series from the twice-monthly deliveries |
| 13 | Unresolved places | 115 listing places unresolved; 1,602 places in the registry | reconcile into the registry; review queue stays manual for ambiguous spellings |
| 14 | Infrastructure layer | metro and planning only for Ahmedabad context | add GIFT City, Dholera, Surat metro, Vadodara, expressway and SIR corridors as context facts |
| 15 | District codes inconsistent | Sabarkantha vs Sabar_Kantha, Chhota Udepur vs Udaipur, Panchmahal(s) | normalise through the name-key twin before merge |

## 2. Request to MacPc (collection, not Atlas)
Cadence: twice a month (the 1st and 16th, 02:00 IST), full Gujarat run, sale and rent, residential, plots and commercial, all sources, same keys each run so observations accumulate.

Scope per run:
- All 33 districts: city plus every area and village the sources list, not only the top cities.
- Priority adds: nine zero-seed districts (HQ towns done by MacPc 2026-12-08), then second towns in covered districts (Deesa, Dhanera, Anjar, Mandvi, Kapadvanj, Halol).
- Deeper crawl of any area below 30 listings in the previous run.
- Fields: price, area with basis (carpet, built-up, super built-up), BHK, floor, age, furnishing, listed date, project name, locality as shown, URL, observation time.
- Rent for every city that has sale; commercial and plots at the same cadence.
- RERA unit-level booking for every district, quarterly: BLOCKED until Nash approves a unit-level GujRERA endpoint (current approval covers project-level only and expires 2026-12-10).
- Deliver in the existing intake format (`intake_gujarat_delta_YYYYMMDD`), with the same record ids so the observation tables accumulate.

Atlas side (this repo, after each delivery): merge, publish locality tables for all Gujarat cities, drift and days-on-market series, thin-area report, Surat/Rajkot/Bhavnagar/Jamnagar locality pages, plots and commercial blocks.

## 3. Open decisions for Nash
1. Confirm cadence (1st and 16th) and the 02:00 IST slot.
2. Confirm MacPc may add sources beyond the current three (compliance remains MacPc's).
