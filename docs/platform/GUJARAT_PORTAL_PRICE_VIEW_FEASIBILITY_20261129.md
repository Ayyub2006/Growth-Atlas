# "Portal flat asking prices by city" view on the Gujarat page: feasibility (2026-11-29 IST, read-only)

**Verdict: feasible, small, low-risk. No new data, no new API, no new bottleneck.**

## The slice (verified live against `/api/v1/datasets/gujarat_listing_summary`)
MagicBricks, residential, flat, Sale, capture 26 Nov 2026: **12,714 usable records in 19 cities** (Ahmedabad 7,427; Gandhinagar 1,893; Vadodara 1,234; Surat 1,166). The 25 Nov slice is separate (11 cities, 2,606 records) and is NOT mixed in. One source, one transaction, one type, one date: comparable by construction.
- All 19 cities already have a map point in `lib/coords-osm.ts`; the Gujarat page already builds a city heat map from `lib/boards/heat-data.ts` (`heatUniverse`), so colour scale, points, tooltip and click-through to `/gujarat/{city}` exist.
- Thin cities: 7 of 19 have fewer than 30 records (Godhra 6, Gandhidham 11, Morbi 11, Kalol 20, Mehsana 26, Nadiad 27, Junagadh 28). Show them, with a visible "few listings" cue; keep n in every row.

## Build (about one focused change)
1. Data: reuse `getGujaratDataset()` + `cityLines(rows, "MagicBricks", "Sale")` (already unit-tested; picks the newest single date for one source). Raise its limit from 12 to all.
2. Map: a second `heatUniverse` instance (metric = median asking price) next to the GujRERA project map, as a labelled tab or card: "Portal flat asking prices by city". Points only; no district polygons painted as price boundaries.
3. List: a ranked table beside it (city, n, 10th / median / 90th), keyboard-accessible, each row and point linking to the existing city page.
4. Labels on the view: "MagicBricks flats for sale, captured 26 Nov 2026, asking prices, not sale prices; separate from locality ranges and registered-project counts."
5. Tests: unit (slice selection excludes 25 Nov, thin-city flag), e2e at 390 (points + list + links resolve), no overflow.

## Risks and guards
- Colour = median only invites over-reading thin cities: encode n as point size and grey out n < 30.
- Never blend with the locality ranges or GujRERA counts; the tab has its own legend and date.
- If the capture date moves, the label follows `cityLines().asOf` (never hard-coded).
- Not a bottleneck: reads the already published dataset; if the API is empty the tab is simply absent.
