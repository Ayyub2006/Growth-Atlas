# Page template: block inventory and one template for State, City and Area (2026-11-27)

Nash: "look at Home + Ahmedabad + Area, list all the data presentation blocks, combine them, create a page template for State, City and Area."
Method: the four board templates (`web/components/tpl/boards/{Main,State,City,Area}.tsx`), the components they pull in
(`web/components/atlas/*`), the older `BlockCard` grammar, and the live pages.

## 1. Root cause of the inconsistency
Two page systems and several one-offs coexist: (a) the generated **board** templates (Home, State, City/Ahmedabad, Area/Bopal: light board
tokens, `.tpl-*` scoped CSS, price-first), (b) the older **BlockCard** grammar (`BlockCard`, `Kpi`, `Columns`, `Donut`, `BandChart`: global CSS,
"takeaway + visual + table toggle + Based on N"), (c) one-offs: GIFT City page, the generic area page (dark masthead, serif), the district-market
reports. Each page decides its own order, captions and empty states, so a visitor meets a different page at each level. The data is richer than
what any one page shows because each page only knows its own blocks.

## 2. What each page shows today (block inventory)

**Home (`Main`)**: hero (h1, search, 4 KPI tiles, jump nav, map CTA) · India map card (metric switch: RERA projects by state / price-index
coverage; state tile map; tabs; legend) · national indices (RBI index line + table; "how many cities have an index" Venn; "what we hold outside
Gujarat" checklist; India index cards: ranked year-over-year, sparkline per city, compare two cities, RBI vs NHB disagreement) · Gujarat spotlight (KPIs,
area-map entry links, registered projects by district top five) · directory of all 36 states and UTs · "how to read a range" explainer · ad slots ·
national context cards (borrowing costs: repo step line + EMI, housing credit, prices vs inflation, Gujarat buyer-costs checklist).

**State (`State`, Gujarat)**: hero (KPIs: cities, listings, projects, districts, ranges) · map card (city dots / district choropleth, crowded-dot picker) ·
market (what is listed and what it costs: price bands by type, listing mix, use) · supply (GujRERA: projects by district bars, by year, with records) ·
city directory (two lists, GIFT link) · ads.

**City (`City`, Ahmedabad)**: hero (KPIs: usable listings, area ranges, projects, areas; tabs) · map card (area heat dots on ward outlines, selected-area
panel) · prices (price-type tiles flat/house/plot buy+rent, psf, BHK tiles) · trend (RBI index line + coverage: ranged areas, older ranges, linked
projects) · ranked areas (rank rows 1-8, bars) · unit supply, planning notices, GIFT card · ads.

**Area (`Area`, Bopal)**: hero (badge, KPIs) · buy / rent flat cards (+ psf) · Budget Lens (slider, bar, lo/hi, compare) · city index line + supply by
year bars · neighbours compare tray / table · location card (point on ward outlines) · projects table + cards · unit supply · BHK tiles · ads.

**One-offs**: GIFT City (zones, two portal lenses, footprint, timeline, nearby, buyer context) · generic area page (old shell) · district-market
reports (project activity and pipeline, no prices).

## 3. The combined block catalog (30 blocks, one grammar)
Grammar for EVERY block: **title · one-line takeaway · visual · table toggle (the accessible data) · measure-aware basis footer.**
The footer says what is true of THAT measure (`web/lib/report-basis.ts`): project charts `Matched projects: N of district total · measure · date`; asking ranges `Listings n = N · measure · as of date`; RBI/NHB index lines and policy-rate/context charts `source · period · coverage` with NO sample N (an index has no defensible N here).
Public source names appear only in the footer (GujRERA, RBI, NHB RESIDEX, Survey of India); private listing-provider identities never.

| # | Block | Presentation | Data (existing) | Levels |
|---|---|---|---|---|
| B01 | Identity + scope | h1, eyebrow, breadcrumbs, scope chip ("district market") | area/city/state APIs | S C A |
| B02 | KPI strip (3-5 tiles) | tiles with n/date | stats, summary, locality | S C A |
| B03 | Section nav | jump chips (44px) | static | S C A |
| B04 | Search | input | search API | all |
| B05 | Map | choropleth / dots / point on outline + crowded-dot chooser | geo files, points | S C A |
| B06 | Children directory | linked lists (cities / areas) | cities, localities | S C |
| B07 | Coverage line | "N of M matched / plotted" | gate, coverage | S C A |
| B08 | Project activity | columns by start year | supply_by_start_year | S C A |
| B09 | Completion pipeline | columns by completion year, future highlighted | supply_by_completion_year | S C A |
| B10 | Type mix | bars | types | S C A |
| B11 | Ranking | bars: districts / areas by projects | districts, localities | S C |
| B12 | Units | mix, booking, due year | unit supply | C A |
| B13 | Projects | table + cards, register links | new_projects | C A |
| B14 | Neighbours | linked bars | siblings | A |
| B15 | Price tiles | typical buy/rent per type | market cards | S C A (evidence only) |
| B16 | Range bands | band chart per type | market cards | S C (evidence only) |
| B17 | BHK tiles | per-bedroom bands | bhk API | C A (samples only) |
| B18 | Budget Lens | slider + compare | lens API | A (ranges only) |
| B19 | Price movement | RBI line (city) | rbi series | S C A |
| B20 | NHB line | NHB RESIDEX line (city) | nhb series | S C A |
| B21 | Index agreement | RBI vs NHB same quarter | both | H S |
| B22 | City index cards | ranked YoY, sparklines, compare two | both | H S |
| B23 | Borrowing costs | repo step line + EMI | RBI WSS | H S |
| B24 | Housing credit | dated table | RBI | H |
| B25 | Prices vs inflation | dual line | RBI/CPI | H |
| B26 | Buyer costs | sourced checklist | revenue dept | H S |
| B27 | Planning notices | list | notices | C |
| B28 | Method | "how to read a range" | static | H |
| B29 | Sources | details: sources, scope, coverage, definitions | all | S C A |
| B30 | Sponsor slot | labelled slot | ads | all |

## 4. The page template (State, City, Area share it)
Frame, top to bottom. A block with no data is OMITTED (its absence is said once in B29), never shown empty.
1. **Hero**: B01 + B02 (3-5 tiles) + B03 (chips) + B07 coverage.
2. **Map**: B05 (+ crowded chooser). State: city dots or districts. City: area dots. Area: point on the parent outline.
3. **Supply group** (GujRERA, projects not units): B11 ranking (State: districts; City: areas) · B08 · B09 · B10 · B12 · B13 (Area, City: newest)
   · B14 (Area: neighbours).
4. **Price group** (only where evidence exists): B15 · B16 · B17 · B18. No evidence: the group is absent and B29 says "no asking range yet".
5. **Index group** (city level, series kept apart): B19 + B20; State/Home add B21/B22. Never an area trend.
6. **Context group**: B23-B27 (State, Home).
7. **Children directory**: B06. **Sources**: B29. Sponsor slots (B30) only between groups, never inside a chart.

Per level: **State** = hero, map, ranking (districts), activity+pipeline (state aggregate), prices (cities), index cards, context, city directory.
**City** = hero, map (areas), coverage, ranking (areas), activity, pipeline, type mix, units, prices, index, notices, area directory.
**Area** = hero, map (point), activity, pipeline, types, units, projects, BHK (samples), index (city level), neighbours.

## 5. Consistency rules (enforced by one e2e: module order, caption, coverage line)
- Board tokens only (`--k-*`); no new palette or type. Chart text renders >= 11px at 390px; targets >= 44px; no horizontal scroll.
- Every chart/table has the measure-aware basis footer (never a sample N where none exists); counts are projects, not units/listings/demand/prices.
- District-market scope chip on every district-market page; city index never presented as area evidence.

## 6. Build order
1. **Done in this change**: the kit (`web/components/report/`: `ReportBlock` grammar, `Columns`, `BarsList`, `IndexLine`, `KpiStrip`, `SectionNav`,
   `SourcesDetails`) and the first adopter: the **area report for the district-market cities** (the pages that were off-system).
2. City report for the district-market cities (replaces the price-first board + `tpl-no-prices` hiding).
3. State, then the Home sections, then Ahmedabad City/Area (they keep the Budget Lens and rich price blocks).
4. Retire the one-offs and the old shell as each level lands.

## 7. Insight backlog (data we hold and show too little of)
Unit supply and booking by area; completion pipeline by city/state; planning notices; BHK samples; Jantri rates (MacPc handover, after the
reviewed import); five-city listing snapshots (aggregate medians only, one-day asking levels); matched-project coverage per district; RBI vs NHB
agreement per city. Each becomes a block above once its data is reconciled, not a new bespoke page.
