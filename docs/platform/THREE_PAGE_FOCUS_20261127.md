# Three-page focus: Gujarat (State), Ahmedabad (City), Bopal (Area) — Nash 2026-11-27

Nash: "stop working on all cities at once; focus on one State page (Gujarat), one City page (Ahmedabad), one Area page (Bopal); work on them in depth, create the template, then replicate the same data sets to all cities and areas."
This supersedes the district-market-first order in `PAGE_TEMPLATE_BLOCKS_20261127.md` section 6. District-market work is PARKED (committed, not released): `DistrictAreaReport`, `DistrictCityReport` become re-bases of the finished template.

## Method
1. **Inventory per page**: every field the API and DB hold for that level vs what the page shows (the "we hold more than we display" gap).
2. **Fill the gaps in the existing board** (Nash-approved look, the `tpl-*` boards): add missing blocks in the B-catalog grammar (title, takeaway, visual, table, measure-aware footer); keep what works.
3. **Template = the three pages' final block list**, written to `PAGE_TEMPLATE_BLOCKS` as the contract. Replication = a data-driven loop over cities/areas with an evidence gate (a block with no data is omitted; absence said once in Sources).
4. Release per page, in the 23:00 UTC window, fast lane, with a floor-matched e2e.

## Bopal (Area) — data held (API 2026-11-27) vs plan
Held: price card (12 fields), price_by_type (3), types (3), supply_by_start_year (11), supply_by_completion_year (13), 39-point index series, new_projects (20), unit supply (mix 4, due 13, booking 7, coverage), city market cards (14), city_gate, neighbours, location point.
To verify on the live page and add if missing: project type mix (B10), completion pipeline with future-year highlight (B09), activity by start year (B08), unit booking share, matched-projects-of-district coverage line, takeaway sentence + table toggle + measure-aware footer on every chart, source/as-of per block.

## Ahmedabad (City) — plan
Held: market (21 cards, 56 areas, 2 area ranges), area tiles, ranked areas, RBI series, unit supply (district), planning notices, GIFT card, BHK.
Gap to close: city-level project activity / completion pipeline / type mix (needs a DISTRICT-level register aggregate: **backend next step** `GET /districts/<name>/supply-by-year` + types, or label sums of matched areas as partial with matched/total), coverage line, NHB line next to RBI, takeaways + footers.

## Gujarat (State) — plan
Held: districts (projects, future completions), stats (type_mix 156, bhk_mix 90, completion_years 19, jantri 4), city totals (27), city indices, unit supply (Ahmedabad only).
Gap to close: state-level completion pipeline (stats.completion_years is held, check it is shown), type and BHK mix charts, city ranking by listings/projects, RBI vs NHB agreement, Jantri table, coverage line, takeaways + footers.

## Order
Bopal first (smallest, the template's leaf), then Ahmedabad, then Gujarat; the template is frozen after Gujarat, then replicated.
