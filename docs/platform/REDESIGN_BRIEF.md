# Growth Atlas redesign brief (release 3), started 2026-11-26

Owner: QA worker session under the coordinator. Branch `platform/redesign` (from `platform/release` 3a51f1d). Ships continuously (see Status below).

## Status 2026-11-26 (supersedes the gate language that follows)
- Release 1 deployed 2026-11-25 and is historical: nothing waits for it or for a coordinator release.
- growthatlas.in is live and data-public since 08:34 UTC (measured pages indexable, commercial surfaces off).
- Feature work and desktop/mobile browser QA run in parallel and ship as they pass.
- The only gate is at each deploy, on the same SHA: backup before migrations, `deploy.sh` (migrate, seed, publish),
  canary, focused browser suites (visitor matrix with crawl, first screen, privacy, Budget Lens, board vitals), rollback
  ready (previous SHA + DB dump in `/opt/realty-atlas/quarantine`).

## Direction (Nash, 2026-11-26)
Today's site reads dull: no colour, no brand, no data richness. Wanted: a data-rich, colourful, branded analytics site in the spirit of JobLens, with charts, maps, heatmaps and many derived blocks for every city and area: property types, commercial vs residential, buy / sell / rent, growth trend, government focus on areas and cities, building counts, and more, plus the agreed ad slots inside the design. Order of work: (1) import all Mac-collected data, (2) one consolidated Fable review of every column to find what can be shown, (3) advanced redesign with ui-ux-pro-max, unslop and Impeccable, (4) full SEO and AIO, (5) performance, (6) full browser QA, (7) server and delivery tuning.

## Locked constraints (coordinator, 2026-11-26)
- Keep `/state/city/area` URLs, canonicals and the consent bar geometry (first-screen slack at 320/360/375 must stay >= 0).
- Keep the 5+ ad slots rule; paid creatives keep their reserved boxes; no layout shift (CLS < 0.01 on lens and slots).
- Source and date next to every figure; ranges, never a single invented price; "unknown" only when there is no price; rent never blends with asking; commercial separate from residential; Jantri is context only; PII vault rules for any contact field.
- SSR semantic text stays for SEO/AIO; heavy map and chart code lazy-loads (LCP < 2.0 s, INP real interactions < 200 ms, JS budget unchanged).

## Visual critique to fix first (from real 1440 and 360 screenshots, relayed by Codex)
- Desktop first viewport: mostly pale grey, a headline, prose and two plain KPI boxes; the map and the ranking start low on the page.
- Mobile first viewport: search, title, explanatory text and two text boxes; the map and chart are below the fold and under the consent bar.
- Redesign the FIRST SCREEN around one real visual insight: a branded India/Gujarat map or trend, compact ranked movers, and 2-3 sourced KPIs visible immediately, on mobile too.
- Then progressively deeper chart / map / table views for India -> state -> city -> area (Our World in Data's chart-map-table pattern with a prominent source line is a reference, not a design to copy).
- Colour carries meaning (rising, falling, coverage), never false precision; useful fallbacks when data is sparse; long methodology moves into accessible expandable detail.

## Gate list for release 3 (RETIRED 2026-11-26: these are QA tracks that run continuously, not a release-wide gate)
Design review (ui-ux-pro-max direction, unslop fix pass in polish mode where a brand is approved, Impeccable critique and audit), first-viewport QA at 320/360/375/768/1440, full browser suite, 50-audit Lighthouse on the deployed SHA, analytics and cross-browser e2e, SEO and AIO checks, then `launch_check.sh`.

## Open data-model question (found 2026-11-26)
The platform has no rent concept (no `price_role`, no rent measure type), and price cards are split by property type (flat, house, plot) and area basis only. Showing buy / sell / rent / commercial views honestly needs new measure types and a card dimension. To be designed with the Fable review once the Mac inventory is in.

## Added finding: ads must not lead (from Bopal 1440 and 360 screenshots in web/qa-shots, relayed 2026-11-26)
- At 1440 the Bopal first screen puts a full-width "Advertise here" house slot directly under the H1, before the price range and the chart; the product reads as ad-first. At 360 the slot hides or reorders, but the chart still starts below the consent-covered first viewport.
- Rule for release 3: the local price range and ONE honest visual (city trend, range band, or a compact comparison) are the first primary content. Sponsorship comes after the first useful insight, or sits in a clearly secondary side position.
- Keep the ad rules: 5+ slots overall, reserved boxes, paid creatives never compacted, CLS < 0.01. Order and placement change, reserve rules do not. Re-run `house-slots-compact`, `ad-render` and `lens-geometry` specs after any reorder.

## Module inventory from data ALREADY on Atlas (relayed 2026-11-26): the redesign can ship richness without new data
Each module carries source, date and definition; cross-source comparisons are labelled as different measures; no city-level price precision is invented; no state is filled with empty charts.
- India: RBI registered-transaction index, 18 cities, YoY ranked bars and a city map; NHB lender-valuation index, 50 cities (a different measure, labelled); time-series lines.
- Gujarat: GujRERA project geography (projects by district, coverage), the Ahmedabad index series, state coverage block.
- Ahmedabad: locality price-range map and ranked list, coverage (79 localities, 63 with a range), supply (projects, future completions) and completion-year distribution.
- Locality (Bopal): indicative asking band 2,200 to 14,200 Rs/sqft, 79 matched projects, 31 with a future completion date, supply by start and completion year, Budget lens.
- GIFT City: project-zone composition (DTA, SEZ-IFSC, zone not stated; 21 projects) and zero price-range coverage stated plainly ("no range yet"), no filler charts.
New data from the Mac (after the 0043 migration and guarded imports) adds sale and rent ranges by type and basis, commercial buckets, listing counts and supply, project pipeline with lat/long, and Jantri as labelled reference.
