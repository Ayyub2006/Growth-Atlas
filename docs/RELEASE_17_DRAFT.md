# Atlas release 17 (DRAFT, NOT SCHEDULED): area map links to sibling areas

> **Status:** unscheduled. It comes after r14, r15 and r16 in the chain. Fable review is pending (batch it).

## Contents
- **Neighbour links on the map.** On the Ahmedabad area map, neighbour dots link to verified same-city area pages.
  - The source is that city's own localities list.
  - Links are native SVG `<a>` elements labelled "X: open the page", with non-overlapping tap circles.
  - The current area stays the ringed, labelled point. It is never a link and never a polygon.
  - Other cities and unverified areas are unchanged.
- **"Nearby:" text links** to the 6 closest areas with pages.
- **Complete text index** ("All N other Ahmedabad area pages").
  - Dots outside the ward frame are NOT drawn: a clipped link would be an invisible focus stop. For Paldi that is 6: Adalaj, Bavla, Dholka, Gandhinagar, Kalol and Sanand.
  - The index lists those pages and says how many lie beyond the frame (`data-area-beyond`).
  - Every map link is also a readable link here (32px rows).
  - Dense dots are not claimed as tappable: at 390, Paldi has 41 links and 28 of them have hit areas under 24px.
- **Note when dots crowd.** It reads "Some places are close together on this map. Browse every area below." The exact count is kept only in `data-tight` (28 for Paldi).

## Evidence
- **e2e, no JS, at 390.** RED before the change, GREEN after.
  - Every dot link stays within the same city, and the first 3 return 200.
  - The current area is not a link.
  - Keyboard: focus plus Enter navigates.
  - A real tap on the largest dot (at least 24px) navigates.
  - Every dot href appears in the index, and every index row is at least 24px.
  - The note shows the user wording, and `data-tight` is greater than 0.
  - No linked dot's centre falls outside the viewBox.
  - Drawn links plus pages beyond the frame equal the indexed pages: 35 + 6 = 41 for Paldi.
- **Area, map and drilldown e2e:** 39/39.
- **Third Eye** measured 41 links, 28 of them under 24px. That led to the index and the reworded note.

## Added to the r17 batch (Third Eye, post-r1)
- **2d64bf2: crowded-dot notes speak to visitors.**
  - `/gujarat` reads "Some city dots are close together on this map." Ahmedabad's map reads "Some places are close together on this map." Each keeps its list link.
  - The QA count lives only in `data-tight`, consistent with the r17 area map.
  - e2e on both pages; the dense-tap and table tests pass, 16/16.
- **37196ae + 64a5aca: the buyer cost planner never shows a total while an entered amount is invalid.**
  - Before, a malformed optional "other" (`12,3`) was silently dropped from a total that looked complete.
  - `upfrontTotal` now returns `invalid` (any field with non-amount text) separately from `missing` (required fields left empty).
  - The output names the field: "Check other upfront charges: use digits like 12,300."
  - Unit tests failed before and pass now (8/8). The e2e covers `12,3` (no total) then `12,300` (₹47,67,300). Planner e2e: 6/6 over 2 repeats.
- **Fable review:** still pending. Run one batch review over 3abbd79..64a5aca.
- **ADDED: honest crowded-dot CTA** (Third Eye). The link now reads "Open the complete area list below".
  - With JS, the first tap opens the list (OPEN_TARGET).
  - Without JS, the first tap lands on the list's "All N other Ahmedabad area pages" control, in view. The old wording "Browse every area below" promised one step but needed two.
  - e2e first-tap test, JS and no-JS: area-map tests 4/4.

## Fable REVISE (batch review) and the fixes
1. **Planner: commas while typing.** A valid half-typed amount ("45," → "45,00,0") in the field being edited is now `pending`: shown as "Still typing … not added yet", with no error. The same text after blur is invalid; junk such as "1,,2" or "-5" is invalid even in focus.
   - Unit tests: 10/10.
   - e2e: typing `pressSequentially("45,00,000")` never flashes an error. The `12,3` case shows "still typing" while focused and becomes invalid on blur.
2. **Area index.** It now lists EVERY same-city page, keyed by slug, through `lib/area-siblings.ts` `siblingLinks()`:
   - Same-name pages stay apart and are labelled with their slug.
   - Map dots use unique names only, so an ambiguous name never gets a dot link (Third Eye diff review). Unit test: two "Shilaj" pages give two distinct index links and no dot.
   - Pages with no drawn dot are labelled honestly.
   - Caption: "Linked dots open their area pages."
   - Third Eye at 320 (no JS): "All 78 other Ahmedabad area pages", 78 distinct hrefs, 43 labelled as not drawn.
3. **Accessibility.** A "Skip the map: area list" link is added (a keyboard e2e covers JS and no-JS). The summary now shows a visible ▸ marker that turns when open; the motion respects reduced motion.
4. **e2e: every index href returns 200.** The crowded-dot note is checked on Paldi, Bopal and Ambawadi.
5. **Duplicate names never map to the wrong page.**

**Tests:** all 282 unit tests pass; area, planner and copy e2e 22/22.

## Fable round 2: REVISE with one blocker, fixed
- **Blocker:** the unscoped `details > summary::-webkit-details-marker{display:none}` stripped the native marker from about 8 other disclosures across the site. It is now scoped to `#area-index`, and an e2e checks that plain summaries keep their marker.
- **Non-blocking items, also fixed:**
  - The Paldi crowded-note test now asserts `small > 0`, so it can no longer pass with nothing to check.
  - The "not drawn" copy also covers a name shared with another area.
- **Third Eye follow-ups:**
  - While the first amount is half-typed, the output says "Still typing agreed price; it is not added yet." instead of the generic prompt (e2e at 320).
  - The all-pages test sends HEAD requests in batches of 8 and does a real GET plus H1 render check on 3 representative pages: 1/1 in 12 s.
- **Tests:** area, planner and marker e2e 18/18, plus the all-pages test.
