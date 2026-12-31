# Atlas in the JobLens layout (Atlas colours) — plan

Nash 2026-11-26: "follow the CSS for joblens … use graphs and charts we used on joblens". Decision (asked): **JobLens
layout, Atlas colours** — copy structure, type, cards, spacing, light/dark toggle and the ECharts set; keep Atlas's own
data colours (teal buy, coral rent) and no AOH stripe/logo/palette. This supersedes the dark navy reference boards
(web/components/tpl/boards/*) as the page design; their data wiring (lib/boards/*) is reused.

## Global constraints
- Data rules unchanged: own n + date per figure, typical vs observed labelled, limited evidence marked, polygons only from a
  verified, licensed, pinned source (docs/platform/GEO_SOURCES.md; never invented, a district fill is never a city boundary), no acquired_only relabelling, unplaced places counted, every chart has a Table view.
- Charts load after first paint and only near the viewport (JobLens Chart.tsx pattern); CLS 0, first screen above the
  consent bar at 320–390 (tests/e2e/first-screen.spec.ts stays the guard).
- Font: Hanken Grotesk (OFL), self-hosted, same files as JobLens.
- Light default + dark toggle (`[data-theme]`), tokens as CSS variables.

## Map target (Nash 2026-11-26, after this plan's first draft)
JobLens 'Where the jobs are' interaction at every level: clickable polygons with thin boundaries, five labelled numeric
bins of ONE stated metric, Fewer→More legend, neutral no-data fill, tooltip with source/date/count, ranked list + Table
with keyboard links, deep links, mobile fit. Order: India states → /{state}; Gujarat districts/municipal bodies with city
links → /{state}/{city}; city wards/localities → /{state}/{city}/{area}; area: its verified boundary + neighbours.
Each level ships only with a verified source (licence, vintage, coverage, sha256 recorded); until then the level shows
the checked heat dots with "N of M plotted" and the gap disclosed. Boundary work runs in parallel with tasks 1-3.

## Tasks (each ships and deploys on its own)
1. **Tokens + shell**: Atlas tokens in JobLens shape (bg/card/line/fg/muted/tint + Atlas data colours), Hanken font,
   `.card` / `.chip` / section-heading styles, header with theme toggle. Guard: CSS parse test, first-screen e2e.
2. **Chart primitive**: `components/charts/Chart.tsx` + lazy `ChartEngine` (echarts/core: Bar, Line, Pie, Heatmap,
   Treemap; Canvas), `ChartCard` (title, one-line takeaway, Table toggle, "Based on N listings · collected through …").
   Guard: unit test for options builders; e2e: chart mounts near viewport, Table shows the same numbers.
3. **City page** rebuilt as JobLens sections: hero (title, search, price KPI cards), Market pulse KPIs, Prices
   (type × buy/rent ranked bars with ranges), BHK (bar list per type, tabs Flats/Houses), Areas (choropleth map per 'Map target' + top areas ranked list side by side; heat dots only where no
   verified polygon exists, disclosed), Supply (GujRERA units: bar/donut), Trend (line once ≥3 points,
   else snapshot).
4. **Area page**, 5. **State page**, 6. **India/home** in the same section kit.
7. Retire the generated boards (keep files until all four pages are switched; bind.py notes the retirement).

## Review focus
- 320px: KPI cards and ranked bars must not overflow; tables scroll inside their own region.
- Dark mode contrast of teal/coral on card backgrounds (4.5:1 text, 3:1 marks).
- A chart with one data point must render as a figure, not a lonely bar/line.
- No chart may imply a time trend from one collection date.
- Grey/no-range places stay listed in tables and ranked lists.

## India cards (Nash 2026-11-26 list) — status
- DONE (live after 07319eb): 1 fastest/slowest (RBI + NHB, separate lists/dates), 2 momentum sparklines, 3 prices vs
  inflation (MoSPI CPI snapshot lib/data/cpi-all-india-2012.json, 2012 series to Dec 2025), 4 compare two cities,
  5 RBI vs NHB disagreement at the same quarter end. State pages outside Gujarat: SoI outline + GeoNames city dots.
- 10 housing credit: RBI monthly "Sectoral Deployment of Bank Credit" press releases (rbi.org.in reachable from the VPS);
  next: parse the housing (incl. priority-sector housing) outstanding + y-o-y from the release tables into a dated snapshot.
- 6/7 loan rate + EMI: RBI DBIE refuses the VPS (HTTP 418). Policy repo rate history can be rebuilt from MPC press
  releases (dated, sourced); "typical home-loan rate" has no single official series, so card 6 shows the repo rate and
  RBI's published weighted average lending rate on fresh loans if obtainable; card 7 EMI is then labelled illustrative
  (stated rate, ₹50 lakh, 20 years), never presented as a market quote.
- 8 stamp duty: per-state official schedules (36 revenue departments), each row with its own source URL and date; ship
  states as they are verified, unverified states shown as "not yet checked".
- 9 RERA by state: rera.mohua.gov.in does not answer from the VPS; needs a browser-side capture or another official
  mirror before any figure is shown.
