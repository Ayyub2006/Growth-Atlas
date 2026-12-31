# Realty Atlas brand and design system

Single source of truth for `web/` and the admin templates in `platform/src/atlas_platform/admin/templates/`.
The tokens live in `web/app/globals.css` (`:root`, dark overrides); the admin `base.html` repeats the same values.
Direction: a calm research instrument. Cool paper, ink text, one teal accent. Nothing glows, nothing is gradient.

## Identity
- **Name:** Realty Atlas. Always two words, capital R and A, never "RealtyAtlas".
- **Logomark** (`public/brand/logomark.svg`, `app/icon.svg`): a rounded square holding a roofline peak whose crossbar is a map contour line, with a location point at the apex. Original; built from two strokes and a circle so it stays legible at 16 px.
- **Wordmark** (`public/brand/wordmark.svg`, `components/Logo.tsx`): mark + "Realty Atlas" in Source Serif 4 600; "Atlas" in the accent colour. Minimum height 24 px; clear space equal to the mark's corner radius ×2 on every side; never on a photo, never recoloured outside the tokens.

## Colour tokens
| Token | Light | Dark | Use |
|---|---|---|---|
| `--bg` | #f2f5f4 | #0e1514 | page |
| `--surface` | #ffffff | #162120 | cards |
| `--surface2` | #e7ecea | #1d2c2a | wells, table heads, house slots |
| `--ink` | #16201e | #e7eeec | text (contrast >= 12:1) |
| `--ink2` | #46524f | #a9b8b4 | secondary text (>= 7:1) |
| `--line` / `--line2` | #cfd6d3 / #dfe5e2 | #2c3b39 / #233130 | borders |
| `--accent` | #0d5c57 | #5cc1b4 | links, primary action, series 1 |
| `--accent-soft` | #dcebe8 | #1d3a37 | selected, current page |
| `--s1`..`--s5` | #e2eeeb #b4d5ce #6ab0a5 #2c7f78 #0e4a46 | reversed lightness | one-hue sequential magnitude ramp |
| `--amber` / `--amber-bg` | #8a4b00 / #fdf0d4 | #f2c36b / #3a2d0f | weak evidence and provisional ONLY |
| `--neg` | #8a3b2f | #f0a090 | negative change, errors |
| `--focus` | #0b4fbf | #8bb8ff | focus ring (3 px) |
Rules: amber means "weak or provisional" and nothing else. No purple, no gradients, no glow, no colour-only meaning.

## Type (two families, Google Fonts via `next/font`)
- **Source Serif 4** 500/600: wordmark, h1-h3, big numbers. **IBM Plex Sans** 400/500/600: everything else. Tabular numerals on.
- Scale (rem): 0.75 caption, 0.875 small and tables, 1 body (16 px minimum), 1.05 h3, 1.3 h2, 1.875 h1 (2.5 from 768 px, serif 600), 1.1875 headline (1.3125 from 768 px, sans 500, `--ink2`) as the supporting statement, 1.625 ribbon values, chart text 13.5 in viewBox units.
- Sentence case everywhere. No uppercase tracked labels. Line length <= 66ch for prose.

## Space, radius, elevation
- Spacing (4 px base): `--sp-1` 4, `--sp-2` 8, `--sp-3` 12, `--sp-4` 16, `--sp-6` 24, `--sp-8` 32. Page gutter 16 px. Card padding 16.
- Radius: `--r-sm` 4 (tags), `--r-md` 8 (inputs, buttons, tables), `--r-lg` 12 (cards, maps). The logomark uses 7/32.
- Elevation: flat by default (1 px borders). `--shadow` only for floating layers (ad card, toast, tray).
- Touch targets >= 44 px. Motion: 150 ms colour changes only; `prefers-reduced-motion` removes all.

## Icons
One set: **lucide-react**, 20 px, stroke 1.75, `currentColor`, always with a text label or `aria-label`. No emoji, no mixed sets.

## Charts (dataviz rules)
- Form follows the job: index over time = line; counts by year = bars; magnitude on a map = one-hue ramp `--s1..--s5`; never dual axis; never rainbow.
- Lines 2.2 px, series 1 `--accent` solid, series 2 `--ink2` dashed (identity never colour alone). Provisional point: hollow circle, dashed segment, short tick `Q1 ’27*` and a caption.
- Bars: one hue, 3 px gap, baseline-anchored. Grid 1 px `--line2`. Text 11 px `--ink2`; text never takes the series colour.
- Every chart has a legend (>=2 series), a `<title>`, and a "View as table" alternative.
- Missing is hatched (`--hatch` on `--nomap`) and says "no records in this export (coverage unknown)", never a zero.

## Maps
Self-hosted, same origin, no keys, no third-party service (spec 11c).
- **Basemap (optional):** MapLibre GL + the `pmtiles` protocol read `/tiles/basemap.pmtiles` from our own origin (Caddy serves it from the `tiles` volume with range requests). The Protomaps style (`@protomaps/basemaps`) is restyled to our tokens in `lib/basemap.ts`: cool paper land, teal-grey water, white roads, ink labels; dark mode uses the dark tokens. Glyphs and sprites live under `/map-assets/` (fonts: Noto Sans, SIL OFL; sprites: MIT tangrams/icons). The CSP stays `'self'` for `img-src` and `connect-src`; there is no tile origin, key or template setting.
- **Own layers on top:** state and district boundary GeoJSON, then points or numbered pins. Boundaries are 0.6 px `--ink2` lines (1.1 px for a city outline); magnitude uses the one-hue `--s1..--s5` ramp; missing is hatched (`--hatch` on `--nomap`).
- **Boundary-only fallback (permanent, designed):** when `/tiles/basemap.pmtiles` is missing the map is not blank. A one-line note sits ABOVE the map on `--surface2` with a hairline border and an info icon: "Street map unavailable: showing locality points and boundaries". The background is `--surface2`, the city outline fills `--surface` (the highlighted district `--accent-soft`) with a `--ink2` line. Pins carry the locality name as a label from zoom 11.3 and for the hovered or focused pin; the list and the map are synced (hovering or focusing a list row highlights its pin with the focus ring and shows its label, and the reverse). The list stays prominent beside or below the map.
- **Credit:** "© OpenStreetMap contributors · Protomaps" is shown ONLY once the basemap source has loaded; without it no OSM credit appears. The boundary credit follows `docs/platform/GEO_SOURCES.md`: until the source is verified it reads "Boundary source being verified", and no licence is claimed. The Data credits page lists every layer.
- **Loading (performance budget):** maps add no load burden. Until the map container is within about 200 px of the viewport (IntersectionObserver), or the visitor taps "Map" on a phone, the area shows a fixed-size static SVG boundary preview (server-built from the same GeoJSON, `--surface` land on `--surface2`, outline `--ink2`, highlighted area `--accent-soft`, dots on the one-hue ramp), so layout shift is 0 and the list renders first. MapLibre, `pmtiles` and the map CSS are dynamic imports, never in the initial bundle. Phones open on the list.
- **Failure:** if WebGL is unavailable the map area says "Map unavailable" and the list carries the same data.

## Performance budgets
Mobile (Moto G4 class CPU, Slow 4G): LCP under 2.0 s, CLS under 0.05, INP under 200 ms, initial JS at most 120 KB, total initial transfer at most 400 KB before any map interaction. Fonts are self-hosted subsets (IBM Plex Sans 400 and 600, Source Serif 4 600; two files preloaded). Lighthouse gate: performance 95 mobile and 98 desktop; accessibility, best practices and SEO 100 (SEO on noindex-by-design pages is the one listed exception). Tap targets are 48 px. Results: `web/PERF.md`, `/admin/performance`.

## Advertising slots
Two surfaces, never confused.
- **House slots** (no paid ad booked): five reserved slots read **Advertise here** with "Reserved space. Not a paid placement." Dashed border on `--surface2`, an outline megaphone icon, no brand colour, no thumbnails.
- **Sponsored placements** (`SponsoredAd`, fixed boxes strip, feature, band, card1, card2): neutral `--surface2`, 1 px `--line` hairline and a 3 px `--ink2` bar at the left edge (never the teal accent, so an ad is never mistaken for data). Always shows a **Sponsored** tag, the advertiser name, a serif headline (line-clamped), body, the RERA number for project ads and one CTA (`rel="sponsored nofollow noopener"`).
- **Two creative formats, same box.** The API's `creative_format` is `text` or `image_text`. `text` is a designed, type-led layout (larger headline, no empty image frame): strip is one row (label, headline, CTA); feature is a tall column with a 1.5 rem headline; band is a wide row; cards are compact stacks. `image_text` adds ONE fixed-aspect image (`/ad-assets/<sha256>.webp`, same origin, explicit width and height, lazy). Because the slot box has a fixed size in both formats, switching format shifts nothing; overflowing text is clamped, never reflowed.
- Specimens of every slot in both formats live at `/design/ads` (noindex); `tests/e2e/ad-slots.spec.ts` checks fixed size, visible fields and CLS at 360 and 1440 px.

## First screen (hero) and consent
- **Hero** (`components/Hero.tsx`, claims in `lib/hero.ts`): order is the h1, ONE claim of at most 70 characters that never restates chip 1, the price/status row ("Tracking this area" and the Why this status? disclosure; an unmeasured price is never implied), the page actions and jump links (`actions` slot; on phones both the row and the links sit inside the first 360x800 and 375x812 screen, enforced by `tests/e2e/first-screen.spec.ts`), TWO compact data chips (value, label and ONE short source/date line each), one "Source detail for both figures" `<details>` with the full source text, then the caveat. Server markup only, no script. Phones: header not sticky, one-line preview band.
- **Consent bar** (`components/ConsentBar.tsx`, `lib/consent.ts`): one fixed bottom bar on the first visit with Accept, Reject and Manage as the same `btn ghost` (equal weight, no modal, CLS 0). Manage opens the purposes, unticked. Stored in localStorage for 12 months and asked again when `NOTICE_VERSION` changes; the footer "Privacy choices" reopens it. No cookie before or after the choice; each choice fires `window` event `atlas:consent` (integration point for the analytics backend).
- **Sponsored rendering** (`components/AdSlot.tsx`, `lib/adfeed.ts`, `lib/ads.ts`): the five boxes are house tiles in the server HTML; after load one `GET /api/v1/pages/{path}/ads` (keyed by route, aborted on navigation) swaps creatives into the same fixed boxes. Save-Data selects text. A hold renewal runs when a slot nears the viewport (300 px); the view beacon (50% for 1 s, fresh second after a tab returns) is sent once with the renewed token; `killed` swaps back to the house tile, `unavailable` keeps the creative and never beacons. The RERA number is always shown; the QR is drawn in the feature slot and is a link in the others.

## Voice and tone
Plain, specific, dated. Every number names its field and its as-of date. Say "list a future declared completion date", never "under construction". Counts are projects, not units. Say "Tracking this area" when there is no price. No hype words, no exclamation marks, no "AI". Indian digit grouping, IST dates, US spelling on US-facing pages only (this site uses Indian English).

## Critique log
2026-11-25 impeccable detect on components and app: 0 P0/P1; two side-tab warnings: the sponsored 3 px `--ink2` bar (mandated above so an ad is never mistaken for data) and none left in the hero after the chip accent bar was removed.
2026-11-25 impeccable critique (33/40): top issues were two competing titles (h1 and headline) and a flat ribbon. Fixes: one title (h1) and one supporting headline with clear size steps (the first attempt, demoting the h1, was flagged flat-type-hierarchy by the detector and reversed), ribbon values enlarged and the first metric marked with a 3 px accent bar, hatch legend swatch as an SVG pattern (no repeating-gradient), chart text 13.5. Detector re-scan after these fixes: see the final report.

## Compare tray (Ahmedabad locality list)
State lives in the URL: `?compare=bopal,shela,south-bopal` (known slugs only, repeats and unknown ones dropped before the cap of 3, other query parameters kept). Selections restore on reload, "Copy comparison link" uses the Clipboard API with a textarea fallback, and each row shows the price ("Tracking this area" when there is none), the project count labelled "projects, not units" with "GujRERA, as of <date>" beside it. The page script boots again if a hydration recovery re-creates the explorer DOM.
