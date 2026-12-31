# Atlas release 14 (DRAFT, NOT SCHEDULED): home map metric switch

> **Status: unscheduled.** Arm only after r13's production gate is verified live: running web 9472fbb, r13 receipt ends `deployed`, no host `REVISION.STATUS`. The 14:00–23:00 UTC guard also applies, so the earliest slot is 2026-11-27 23:05 UTC. Chain it on r13 (`ATLAS_REQUIRE_LIVE=9472fbb…`, rollback 9472fbb), using the same frozen runner (sha256 `28f20d54…`). The release must pass Fable round 2 before arming.

## Contents (9472fbb..afca910, backlog item 1, Third Eye critique 2026-11-26)

### Metric switch
- A switch near the top of the home page chooses the map: **"RERA projects registered by state · 17 Mar 2025"** (default) or **"Price-index market coverage"**.
- Each view keeps its own legend and date.
- The switch uses native radios and CSS `:has()`, so it works without JS and from the keyboard (arrow keys). Browsers without `:has()` show both maps stacked.

### RERA view
- The top-12 ranking moved into the RERA panel. It sits beside the map or straight after it, 20px apart; before, the two were 5.5k–9k px apart.
- The card states: "Registrations do not equal listings or demand."
- It also carries the cue: "Select a state on the map to open its Growth Atlas page; the table below offers the same links."
- The RERA snapshot stays explicitly dated. The source check found no comparable later all-state table, and no 2026 count is inferred.

### Links into the hidden view
- **With JS:** a link into the hidden view ticks that view's radio (OPEN_TARGET).
- **Without JS:** CSS `:target` reveals the hidden view. A stale hash can only leave both views visible.
- The old up and down jump links are removed.

### Map loading fix
- MapView never creates a 0px map. A tap on the coverage radio woke the hidden RERA map, which lost its fit.
- The map now re-arms its observer and loads fitted when it is shown.

## Evidence
- **Fable:**
  - Round 1: REVISE. It found the real 0px bug, 3 stray tracked files, a wrong specificity comment, and dead code. All are fixed in 38a8bf4 and afca910.
  - Round 2 on afca910: **PROCEED**, all five items confirmed.
    - The guard re-arms with no loop.
    - The regression test is a real guard.
- **Positive controls:**
  - With the 0px guard removed, the regression test fails ("1 ready" hidden map). With the guard, it passes 3/3. The test holds IntersectionObserver and does no scroll before the radio tap.
  - The switch tests were RED on the old build.
- **Suites:**
  - afca910, affected suites (visitor-matrix, layer-keyboard, map-layers, first-screen): 212 passed, 6 skipped. The only failure is the local-only public-API 403 (no `/api/v1` edge proxy locally). Third Eye confirmed 219/219 completed.
  - a26e302, broad suite: 233 passed. Its 5 failures are known local-environment ones: 3 Budget Lens, CSP, and the API 403. They are NOT verified yet: verify all five on live after r14 releases.
- **Third Eye QA:**
  - At 390 and 1440, with and without JS: RERA is the default view, and choosing coverage switches to it.
  - Map and ranking are 20px apart, with no sideways scroll.
  - Tapping Gujarat on the SVG reaches /gujarat.
  - The cue is visible.
- **Post-release (required):**
  - Production browser QA with real street tiles.
  - Live recheck of the 5 environment-scoped tests.
  - Release-chain receipts.

## Touch fallback for small state shapes (Third Eye, live, 390, no JS)
All 36 India state shapes are links, but 11 are under 24px (smallest: Chandigarh 4.6px, Delhi 8.3px). Every state also has a text link in the map's "Table: all 36". That is an acceptable fallback.

r14 keeps a full 36-row table in BOTH switch views:
- RERA: `#rera-map-table`, asserted by "RERA state map … 36 linked rows" (JS and no-JS).
- Coverage: `#india-map-table`, asserted by the India-map test (`tbody tr` = 36, after selecting coverage).
- **WCAG 2.2 SC 2.5.8 basis.** The "equivalent" exception allows an undersized target when another control on the same page does the same thing at 24×24 CSS px or more (https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum). Third Eye measured all 36 live state text links at 390 (73 non-SVG link instances checked): none is under 24px in either dimension. Keep both tables in r14.
- **Third Eye at 320 (local, JS on and off):** RERA is the default, with 36 linked shapes and coverage hidden. Choosing coverage swaps the views. ArrowUp returns to RERA. Width stays 320.
