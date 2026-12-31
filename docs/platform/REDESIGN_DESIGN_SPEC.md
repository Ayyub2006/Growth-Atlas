# Growth Atlas design spec for release 3 (ui-ux-pro-max pass, 2026-11-26)

Method: ran the ui-ux-pro-max design-system and chart searches. The generic recommender returned a monitoring-dashboard style, a blue/amber palette and Fira type; those are NOT adopted wholesale. Constraints win: the approved teal brand (#0d5c57, the A-mark), self-hosted fonts only (no third-party CSS or fonts), SSR text, no heavy chart library. What IS adopted from the skill: data-type to chart mapping, colour-blind rules, table alternatives, contrast and touch rules, reduced-motion, skeletons for reserved space.

## 1. Look and feel
- Brand: deep teal #0d5c57 as the anchor, warm paper background (light) and ink-navy (dark); one accent amber #c77a0a (focus, highlights, "indicative" cues). Keep the existing serif for headings and the sans for UI; scale up headline weight and number size so figures read as the hero.
- Surfaces: layered cards with a 1px line and soft shadow, 12px radius; a faint teal tint band behind the hero; no purple gradients, glows or emoji icons; SVG icons from one set (24px grid).
- Numbers: tabular figures, Indian grouping (lakh/crore where natural), unit always adjacent (Rs/sqft, % YoY), source and date on a small line directly under each figure.

## 2. Colour with meaning (all pairs pass 4.5:1 text, 3:1 graphics; never colour alone: add arrows, labels, patterns)
- Change (YoY): rising teal, falling coral #c2410c, neutral slate at 0. Colour-blind safe because the two differ in lightness and every value carries an arrow glyph and a signed label. Provisional values use hollow marks and dashed segments.
- Coverage: sequential teal ramp in 5 steps (none, sparse, partial, good, full); "none" is hatched grey, not white, so absence is visible.
- Price band: a horizontal range bar (low to high) in teal 60 percent with an "indicative" outline when wide spread; never a single dot.
- Measures differ by hue family: RBI registered transactions teal, NHB lender valuation indigo #4338ca, asking listings amber-brown, GujRERA supply slate-blue. A legend chip names each measure; cross-measure charts say "different measures" in the subtitle.
- Dark mode: same hues lifted 10 to 15 percent lightness, surfaces #0f1a19 / #16221f, borders 12 percent white; tested separately.

## 3. First screen per level (360, 375, 768, 1440). Data leads; sponsorship is never first.
- India: row 1 headline claim plus 3 sourced KPIs (cities rising, median YoY, latest period); row 2 a branded India tile-map (SVG, SSR) coloured by YoY with the 18 RBI cities as dots, beside a compact ranked movers list (top 5 rising, top 5 falling, source/date line). Mobile: KPIs in a horizontal snap row, map then movers stacked, map lazy-upgrades to MapLibre on interaction.
- State (Gujarat): KPI row (cities with index, districts with projects, coverage share), a district choropleth by project counts (static SVG) with ranking bars, Ahmedabad index sparkline.
- City (Ahmedabad): KPI row (localities tracked, with a range, projects, future completions), locality range map or a ranked range-band list (low-high bars), coverage donut replaced by a segmented bar, completion-year columns. GIFT City: zone composition bars (DTA, SEZ-IFSC, zone not stated) and a plain "no price range yet" status block.
- Locality (Bopal): first content = price range band plus one visual (city index trend with the locality band annotated, or a compact comparison to 3 neighbours), then supply, then Budget lens; the full-width "Advertise here" slot moves below the first insight or to a secondary side column on desktop.
- All first screens must keep: consent-bar slack >= 0 at 320/360/375, CLS < 0.01, LCP < 2.0 s on slow 4G / 4x CPU, JS budget as now.

## 4. Charts and maps (SSR first, progressive enhancement)
- SVG charts rendered on the server: line (index series, provisional dashed), ranked horizontal bars with value labels, range-band bars, column distributions (start and completion year), segmented coverage bar, small multiples for 3-6 cities. Each has a visible table alternative (details element) and an aria-label summary.
- Maps: static SVG preview server-side (already `boundaryPreview`); MapLibre loads only on interaction (existing lazy path). Choropleth legends numeric, text labels on regions, never colour-only.
- Interaction: tap, not hover, for primary actions; 44px targets; focus rings; reduced-motion honoured; 150-250ms transitions on opacity/transform only.
- No chart library added; extend `LineChart`, `BarChart`, `MapPreview`.

## 5. Ads inside the design (rules unchanged)
- 5+ slots stay; reserved boxes, paid creatives never compacted, labelled "Sponsored", CLS < 0.01. Placement: after the first insight (mobile) and a secondary right rail or between sections (desktop); a house slot never sits between H1 and the price range. Re-run `ad-render`, `house-slots-compact`, `lens-geometry` after any reorder.

## 6. Build order (release 3)
1. Tokens and primitives: colour/typography/spacing tokens, KPI tile, source line, range-band bar, legend chip, table-alternative wrapper.
2. Locality first screen (Bopal) then City, State, India.
3. New data modules after the 0043 migration and imports (sale/rent ranges, commercial, supply, pipeline, Jantri reference).
4. Review with unslop (polish mode, brand is approved) and Impeccable critique plus audit; fix P0/P1; then first-viewport QA at 320/360/375/768/1440.

## 7. Inspiration read from JobLens (joblens.aionhunt.com, screenshots 1440 and 390, 2026-11-26): patterns to adapt, not copy
- **Hero**: one big plain-language headline that states the product ("The US job market, read skill by skill") with a live count, a search box, "Popular:" chips, and ONE dark hero chart card beside it (a mirrored bar comparison in saturated blue vs pink) so the page looks like analytics from the first pixel. A thin multicolour rail runs along the very top edge. Mobile keeps the same order: headline, search, chips, then the dark chart card.
- **Global filter bar** under the hero (state, date, work mode, type, industry) with section tabs (Pulse, Skills, Locations, Roles, Industries, Pay, Experience). Everything on the page reacts to it.
- **Sections with a story heading and a one-line takeaway** ("Where the work is, and how it is set up"; "What it takes to get hired"), each a grid of white rounded cards: KPI strip (big number, delta pill, small caption), cloud or ranked bars, a map beside a ranked list, stacked bars, histograms, a range-band for pay with median marker, a ladder chart, small donut gauges.
- **Every block carries**: a small "Table" toggle (the accessible data alternative), a "Based on N <records>" footer, and a quiet call to action. Privacy note in the footer ("groups under 10 are hidden") is a trust signal.
- **Colour**: white cards on a pale blue-grey page, a few strong accents (blue, pink, green, amber, indigo) used consistently per measure; dark card for the hero visual; dark mode toggle in the header.

### Growth Atlas adaptation
- Hero: "Read the Indian housing market, city by city" with a live count of listings and areas, a search box (area, city), popular chips (Ahmedabad, Surat, Vadodara, Gandhinagar, GIFT City), and a dark hero card: mirrored bars "Sale vs rent price band by city" (ranges as bands, never single bars) or "Fastest rising cities (RBI index, YoY)".
- Filter bar (server-side via URL params, no client JS needed): State, City, Listing (Sale or Rent), Segment (Residential or Commercial), Type (Flat, House, Plot, Office, Shop), Area basis (Carpet, Super built-up). Tabs: Pulse, Prices, Rent, Commercial, Supply and pipeline, Index trend, Map, Method.
- Blocks per city and area: KPI strip (listings, areas covered, sale range, rent range), range-band rows per type, sale beside rent bands, price per sqft bands per basis, listing-count density heatmap (Ahmedabad), supply by start and completion year (GujRERA), RBI and NHB index lines (different measures labelled), coverage segmented bar, GIFT City zone composition, Budget lens, ad slots after the first insight.
- Every block: Table toggle, "Based on N listings, observed <date>, indicative or corroborated" footer, no source names (Nash), method link.
