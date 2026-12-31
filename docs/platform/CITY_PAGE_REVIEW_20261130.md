# Ahmedabad city page: block review, duplicates removed, new order (2026-11-30)

Nash: "certain blocks repeat ... check every data block once again, remove repeats, then rethink the order from top to bottom."
Method: full-page browser pass of https://growthatlas.in/gujarat/ahmedabad (17,853 px, 60 blocks), text of every block compared with every other block.

## What repeated (same numbers shown twice)
| Removed (data wall panel) | Kept (owner) |
|---|---|
| d-ladder: flat asking range, 12 most-listed areas | #ranked: areas with most listings, same areas, same ranges, links |
| d-depth: flat listings per area | #ranked (same order, same counts) |
| d-portals: portal medians A / B / D | #portal-compare (same rows plus the record counts) |
| d-bhk and d-rent: buy / rent range by bedrooms | #bhk: both on one tile per bedroom count |
| d-index: RBI and NHB lines | #trend / #p-city-index (same series, plus 1/3/5/10-year changes) |
| d-mix: flat / house / plot split | #p-buy: the same three types with counts and ranges |
| d-status: registration status ring | #project-pipeline (same split and the "completion passed" line) |
| d-start and d-types: starts per year, project types | #si-start and #si-types (same data, with tables) |
| d-units, d-due, d-booked: units by class, due per year, booked share | #units (all three on one block) |
| d-growth: new starts last 3 years by area | #growing (same counts as "n new, m before", ranked as a share) |
| d-projects: registered projects by area | #areas (sortable "Registered projects" column, all 79 areas) |
| d-devs: developers by project count | #developers (full list) |
| two KPI tiles (registered projects, usable listings) | the hero KPIs |

Kept from the wall because nothing else shows them: buy price against rent (d-buyrent), gross yield (d-yield), flats for sale by bedroom count (d-bhkmix), other commercial for sale such as land and warehouse (d-comsale; offices and shops stay in the board commercial block), Jantri by village (d-jantri), projects by declared completion year (d-done), plus the four-tile market strip (median asking, median yield, RBI and NHB change).

## Order, top to bottom
1. Hero, KPIs, section tabs (board)
2. Market strip: median asking, yield, RBI, NHB
3. WHERE: map of flat asking prices, then ranked areas, then all 79 areas compared
4. WHAT HOMES COST: portal compare, prices by type, per sq ft, bedrooms (board), then "what the prices imply" (buy vs rent, yield, bedrooms mix, commercial for sale, Jantri)
5. WHICH WAY: trend (RBI / NHB), why the price cue, 1/3/5/10-year development, signals
6. WHAT IS BEING BUILT (district supply, one group): project pipeline, start years and types, completion years, units (type, due, booked, planning notices), areas growing fastest
7. WHO BUILDS: developers

The board's own sequence (map, portal compare, prices, trend, ranked) is unchanged; the pipeline now sits in the supply group (`pipeline` slot is null on this page; the hero tab "Project pipeline" still anchors to it). Guard: `visitor-matrix.spec.ts` "no block repeats" (unique ids, unique data headings, the 16 removed ids absent, section order).

## New cross-source blocks (same day): what the data says for Ahmedabad
Built from the GujRERA register (4,882 projects, 4,882 with promoter reads after MacPc's batch 10), the unit inventory, listing asking prices and the promoter batches. Each takeaway is computed from the numbers drawn.
| Block | Sources joined | What it shows |
|---|---|---|
| Where new supply is, against what homes cost (d-supplyprice) | asking price per area x projects started in the last 3 years | new supply concentrates in the east and north, mid and low priced areas (Vastral 47, Nikol 41, Naroda 35 new projects) while Bodakdev (5) and Thaltej (3) barely add |
| How big the projects are (d-scale) | unit inventory x projects per area | Shela about 200 declared units per project, Gota 110, Bodakdev about 33 |
| How long developers say they will take (d-buildtime) | register start and completion dates | median declared build time 37 months (2016 starts) to 54 (2023): plans got about 17 months longer |
| How concentrated is building (d-devtail, d-devtype) | promoter batches x projects | 63% of projects come from promoters with a single project, the ten largest hold 3.7%; 76% of promoters are partnership firms |
New endpoint `GET /api/v1/cities/{city}/project-profile` (register only; median build time needs 5+ dated projects; "a plan on the register, not delivery"). `web/data/promoters.json` rebuilt from the 10 Ahmedabad batches (named 4,704, withheld 176, not read 2).

Looked at and NOT built, with the reason: developer-declared unit prices against asking prices (declared minimum and maximum are far below listing asking everywhere, so they are not the same thing; no honest comparison); booked share by area (only 1,076 of 4,882 projects report bookings, so area shares reflect reporting, not demand); listing age and price history (only two capture days so far); Jantri against asking per sq ft (needs per-area price per sq ft on one area basis, and the Jantri class is not stated to be carpet or built-up); carpet-to-super-built-up loading by area (per-area per-sq-ft cards are not in the area payload yet); ward view of prices (wards are context outlines, areas are not mapped to wards).
