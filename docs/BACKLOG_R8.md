# Atlas release-8 backlog (not in the frozen releases 1 to 7)

1. **Housing-activity map placement (routine and reversible; no Nash lock on section order found).** On a 390px phone the first state map (y≈1,088) colours by price-index coverage. The RERA "projects registered by state" map sits far lower (y≈10,090).
   - **PRIORITY 1 after launch** (Third Eye 2026-11-26, from 390px home screenshot `/tmp/atlas-india-map-card-r13-390.png`). The first home map metric, "Published price-index markets" (21/36), measures source coverage, not the housing market.
   - **Build:** a clearly labelled metric switch (or a near-top view) on the India map with two views:
     - **"RERA projects registered by state · 17 Mar 2025"**
     - **"Price-index market coverage"**
   - **Constraints:**
     - Each view keeps its own legend and date.
     - Add a plain note that registrations do not equal listings or demand.
     - No comparable price number is invented.
   - **Accessibility:**
     - The switch is a radio group that works from the keyboard.
     - Without JS, both views are reachable through links or sections.
   - **Tests:** both views render with their own legend and date at 320 and 390, with and without JS.
   - Options: move the RERA map up, or add a metric switch near the first map. The switch would name the metric and date: "Price-index coverage" or "RERA projects registered, 17 Mar 2025".
   - Never imply that RERA projects equal listings or demand.
   - Check first screen, CLS and SEO.
2. **Generic copy in a shared component (Fable, r7).** `HeatDotMap` hard-codes "Beyond the 2016 ward outlines". Gate the nav on `backdrop?.fit === "outline"` or take the wording from the backdrop label.
3. **NaN coordinates (Fable, r7).** A NaN coordinate makes the bbox NaN, so every point of a city would fall into the outer-areas nav. Filter out non-finite points first.
4. **Home map frame padding (Impeccable).** The Load row under the India and RERA maps triggers "cramped-padding" warnings.
5. **Live-suite brittleness (Fable, r7).** The Ahmedabad outer-areas e2e hard-codes six names. If one loses its checked position, the live gate fails with exit 4. Derive the expected names from the data instead.

## Release-9 follow-ups (Fable, r8 sign-off)
6. The `.map-jump` link has a 32px min-height; the Load row is 48px. Raise the link to 44px for parity on 390px phones.
7. The map card title (`PolygonChoropleth`) is a `div.b-h`, not a heading, so screen readers reach the jump link before any card name. Make it a heading (h3) with the same styling.
8. If `extentOf()` ever returns a non-finite extent, fall back to the points' bounding box so dots are not all listed as "outer". De-duplicate `placeable()`'s unplaced names.

## Release-10 follow-ups (Fable, r9 sign-off)
9. The h2/h3 map-card titles pick up `.tpl-board :is(h1,h2,h3,h4){line-height:normal}`, so they sit a few px tighter than the old divs (which used 1.55). Add `lineHeight: 1.55` to the title styles if the r8 pixels matter.
10. (Optional) Add a heading-outline test for a city-only page. An independent 390 no-JS check on 6da17b3 found `/gujarat/surat` already correct: H1 Surat, then H2 "Where Surat sits among Gujarat cities", then the other H2s. Add the test only if the City template changes.

## Release-11 (Third Eye, 2026-11-26)
11. **Map point tooltips.** `MapView` registers only `click` on the `pts` layer, so dots carry no hover label and crowded maps (Ahmedabad, Gujarat) are clicked blind. Add a light hover tooltip from `tip` (name plus metric), set the pointer cursor only when `href` exists, and clear the tooltip on leave. One-tap navigation must keep working. Keep the table and link fallbacks for touch and keyboard. Test at 390px with JS on.

## Release-13 (Third Eye + Fable, 2026-11-26)
12. **Area-name finder.** The r12 compact table is closed by default. In Chromium, `window.find('Jivraj Park')` returns true, but the `<details>` stays closed and no selection becomes visible, and Firefox and Safari do not auto-expand it at all.
    - After hydration, add an explicit "Find an area" input that opens the table and filters its 79 rows.
    - Without JS, keep the native summary and all server-rendered rows.
    - Also add a JS-only repeat-click test: close the summary, click the caption again, and expect the table open.

## Release 14 (Fable, release 13 review, 2026-11-26)
13. **AreaFinder live count:** compute the count in `useLayoutEffect`, or derive it in render, so the live region never briefly shows the previous count.
14. **Re-apply `det.open` and the count if the rows or the `<details>` are re-created** (the hydration node re-creation seen in release 13). Match names with diacritics as well: strip accents with NFD on both sides.

## Release 15 (Fable, release 14 round 2, non-blocking)
15. **`home-layout.css:51`:** delete the orphan comment about jumping between the two state maps. Its rule was removed in release 14.
16. **`MapView.tsx:146`:** the fallback for browsers without IntersectionObserver sets `near` unconditionally. With the 0px guard, a hidden map there would alternate `near` true/false, with a HEAD request on each pass.
    - Gate the fallback on `clientWidth`, or re-check it on resize.
    - This only affects browsers without IntersectionObserver.
17. **Missing test:** a map hidden after it was created and then resized.

## Release 16 candidates (parked until r15 and the frozen launch work are done)
18. **Keyboard skip link past the map's state links (Third Eye 2026-11-26).** The default RERA static SVG exposes all 36 state polygons as native links, which means 36 Tab stops before the Load button, the full table and the top-12 ranking. The page has only the global "Skip to content" link.
    - **Change:** add a "Skip map links to ranking" anchor immediately before the SVG. It is visible on focus and targets a stable id on `[data-rera-top]`.
    - **Keep** all 36 polygon links, for accessibility.
    - **Apply** the same pattern to the coverage map, whose target is its table.
    - **Tests:** with and without JS, the first Tab from the switch reaches the skip link; Enter moves focus to the ranking.
19. **Full-width home map module, JobLens-style (Third Eye 2026-11-26, after launch).**
    - **Reference:** JobLens "Where the jobs are" at 1440px uses a full-width module of about 1280px: map on the left (about 750px), ranking on the right (about 450px), one row, then a single legend and source footer.
    - **Atlas r14 at 1440px:** the RERA map and top-12 list are stacked inside a right column of about 635px.
    - **Change:** a dedicated full-width home map section: map and list side by side on desktop, stacked on phones.
    - **Keep:** the radio switch, dated legends, source notes and native links.
    - **Screenshots:** `/tmp/joblens-states.png` and `/tmp/atlas-r14-pair-1440.png`.

## Release 16 notes (Fable, accepted)
- **Layout shift on focus:** the skip pill joins the layout when focused, which pushes the map down about 58px until blur. It only happens on keyboard focus, so it is exempt from CLS. For zero shift, position it absolutely inside the frame.
- **No-JS fallback:** after using the skip link, `#rera-top` stays the `:target`. Switching to coverage then shows both maps. This is the documented fail-open: nothing is hidden.
   - **Copy hierarchy, part of item 19 (Third Eye):** JobLens puts a compact lead above its map ("California leads … Click a state …") and the methodology below it. The Atlas RERA card puts a long caveat and source paragraph before the map.
     - Add a short lead above the map, derived from the data: the top state, its dated count, and "Select a state to open its page".
     - Move the caveats into a clear caption below the map: registrations ≠ listings or demand, the old snapshot, and the source details.
     - Every caveat and exact date stays visible. This changes the hierarchy only; no uncertainty is removed.

## Post-release SEO/AIO plan (Third Eye, 2026-11-26, from Google Search Central guidance; not a launch gate)
Sources: https://developers.google.com/search/docs/appearance/ai-features and https://developers.google.com/search/docs/fundamentals/ai-optimization-guide

**What Google's guidance says:**
- AI Overviews and AI Mode need no special `llms.txt`, AI-specific schema, or separate optimisation.
- Pages must be indexable and eligible for snippets.
- They need crawlable text, internal links, a good user experience, and structured data that matches the visible content.

**Priorities for Atlas:**
1. Genuinely useful interpretation for each city and area.
2. Dated sources and provenance on every figure.
3. Real map and browser performance (live vitals with real tiles).

**Avoid:** tags added only for AI search, and mass thin pages.

**Keep:**
- noindex on empty state pages (directionally sound).
- Explicitly dated numbers.
- Structured data that matches the page: State, City and Place, each with a BreadcrumbList. The regression baseline is in `RELEASE_CHAIN.md`.

**After r9c:** re-run the SEO baseline comparison, then audit indexability and snippet eligibility with `claude-seo:seo-geo` / `seo-technical`.
20. **Geo and SEO hierarchy audit: research first, after r1–r13 (Third Eye 2026-11-26).**
    - **The conflict:** `/gujarat/ahmedabad/gandhinagar` returns 200, titled "Gandhinagar, Ahmedabad, Gujarat". `/gujarat/gandhinagar` is a separate 200 city page, titled "Gandhinagar, Gujarat". The area map also treats Gandhinagar, Sanand, Kalol and others as Ahmedabad siblings, though they lie outside the AMC ward frame.
    - **First step:** inspect the source semantics. Did the listings scrape or the locality model place them under Ahmedabad as market coverage (the greater-Ahmedabad listing region), or are they misclassified?
    - **If they are market coverage:** say so in the title, breadcrumb and copy (for example "Gandhinagar (listed in Ahmedabad market)"), and distinguish them from the administrative city.
    - **If they are misclassified:** fix the taxonomy, canonicals and internal links, and redirect the duplicate URL.
    - **Either way:** no silent duplicate or conflicting place hierarchy. r17 already keeps out-of-frame areas off the map and lists them in the index.
    - **Refinement (Third Eye, live sitemaps):** the sitemap index holds state, city and locality maps with 21, 75 and 63 URLs, and no duplicate locations.
      - `/gujarat/ahmedabad/gandhinagar` returns 200 but is `noindex, follow` and is not in the locality sitemap. `/gujarat/gandhinagar` is indexed and is in the city sitemap.
      - So for Gandhinagar this is mainly a **visitor-facing taxonomy and wording** issue. It is not an indexed duplicate today.
      - `/gujarat/ahmedabad/sanand` IS indexed as an Ahmedabad locality, so the wider-market framing (Sanand, Kalol, Bavla, Dholka, Adalaj) still needs the research step.
21. **An early tap on "Load interactive map" is silently lost before hydration (Third Eye, live r1, 390px).**
    - **Seen:** tapping right after DOMContentLoaded gave no canvas, no `states.json` request and `data-basemap=pending` after 6.5 s. After a 1.8 s wait the same tap works.
    - **Fix candidates for a later candidate:**
      - (a) Server-render the button disabled with "Map loading…", and enable it on mount.
      - (b) Better, because it honours the first tap: a tiny head-script listener records clicks on `.loadmap` before hydration (`window.__mapTaps`), and MapView treats a recorded tap as `go` on mount.
    - **Test:** a throttled-phone case (4× CPU, slow network). Tap the button as soon as it is visible, then expect the map to become ready, or the button to read clearly unavailable until it works.
    - The static SVG state links are unaffected.
22. **Home HTML weight (Third Eye, post-r1).** The HTML is about 306 KB on the wire and about 1.07 MB uncompressed. LCP rose from 1.24 s to 1.41 s in one synthetic run.
    - **VERIFIED (Third Eye, live, read-only):**
      - The HTML holds about 198 KB of `<path d>` data in 106 SVG paths outside the scripts.
      - 100 of those 106 path strings appear again in the inline `self.__next_f.push` scripts.
      - A sampled India state path (2,481 characters) appears twice inside the script payload.
      - The RSC stream carries both the SVG preview tree (`previewNode` crosses the client boundary into `MapView`) and the MapView props.
      - Geometry is therefore shipped about 2–3 times.
    - **Measure:** count path data in the `self.__next_f` scripts compared with the DOM.
    - **Options:**
      - render the preview as a server sibling outside the client boundary, with MapView toggling it via CSS or a slot;
      - simplify the preview geometry, for example rounding coordinates.
    - **Keep:** the crawlable SVG links and the fast static first paint.
    - **Compare:** re-run the same synthetic run at r9c and at r14.
23. **Locality lookups are not qualified by state (Third Eye 2026-11-26, verified in source; future, no live collision).**
    - `getCityLocalities(city)` calls `/api/v1/cities/{city}/localities` without a state. Three callers then build `/{state}/{city}/…` from it:
      - `web/lib/site.ts:49,66` (city pages and locality siblings);
      - `web/lib/sitemaps.ts:45,53` (sitemap `entriesFor`);
      - `web/lib/boards/state.ts:24`.
    - **Today:** the live city sitemap has 75 unique city slugs, so nothing collides.
    - **The risk as coverage grows:** two states that share a city slug would borrow one area list. That gives wrong links and wrong indexability, or a 404 after `loadLocality`'s state check.
    - **Fix (cross-stack, needs an API release, and every release rebuilds api/admin/web and runs migrate/seed/publish, so it must be part of a release target):**
      - Qualify the API with the state: `/states/{state}/cities/{city}/localities`, or `?state=`. Alternatively enforce a unique `(state, city)` identity end to end.
      - The web passes the state everywhere.
    - **Tests:** two synthetic states with the same city slug and different areas. Pages, sitemap, canonical and sibling links must stay separate, in both the platform tests and the web tests.
    - **Companion: area-bearing cities are hard-coded in the sitemap (Third Eye).** `web/lib/sitemaps.ts` defines `AREA_CITIES` as Gujarat/Ahmedabad plus GIFT City, and the locality sitemap iterates that constant instead of a data-driven list.
      - **Today it is consistent:** Ahmedabad has 79 localities and GIFT City 3. The locality endpoints for Surat, Vadodara, Rajkot and Gandhinagar return 404, which matches the 63 indexable locality sitemap entries.
      - **The risk:** a new city with area data would get pages and links but never enter the sitemap.
      - **Fix:** discover area-bearing cities from the data, from the same state-qualified API.
      - **Test:** a synthetic new city with an indexable locality must appear in the locality sitemap automatically, with no code edit.
24. **Map source to evaluate: newer AMC ward outlines (Third Eye 2026-11-26; evaluation only, not a release gate).**
    - **Context:** Survey of India's official catalogue offers state, district, sub-district and village boundaries. It has no nationwide urban neighbourhood layer (https://onlinemaps.surveyofindia.gov.in/FAQs.aspx). That supports today's approach: an area point plus the dated 2016 AMC ward outlines as context.
    - **Candidate:** "Amdavad Municipal Corporation Wards Map 2024" on OpenCity (https://data.opencity.in/dataset/amdavad-municipal-corporation-wards-map-2024). Its page and API returned 403 from our server, so its geometry, licence and coverage are UNVERIFIED.
    - **Before using it:**
      1. Obtain the file through an allowed route.
      2. Verify the licence, permission and provenance (who published it, and when).
      3. Compare its extent with the current 2016 frame and with the areas added in 2020. Check whether Paldi's 6 out-of-frame neighbours fall inside it.
      4. Validate the geometry.
    - **If it is valid:** replace the 2016 outlines as dated CONTEXT only, with credit. Keep the area point labels.
    - **Never** relabel wards as real-estate area boundaries.
25. **Index each locality on its own evidence, not the citywide 40% gate (Third Eye recommendation; evaluated 2026-11-26).**
    - **Current policy:**
      - `web/lib/seo.ts:14` `localityRobots()` gives NOINDEX whenever `city_gate.gate_passed` is false, even if the page has its own `range` or `figure`.
      - `sitemaps.ts` `localityEntries()` applies the same gate.
      - `platform/report.py` passes the gate only when at least 40% of all the city's localities have ranges.
    - **Affected today: NONE.** Checked on the live API:
      - Ahmedabad passes the gate: 59 of 79 localities have a range.
      - GIFT City fails it, but 0 of its 3 localities have a range, so nothing with evidence is hidden.
    - **Policy:** not found as a Nash-locked decision. Nash has already removed one similar bottleneck ("no 2/3-family bottleneck", `test_report.py:69`), and this change fits that flexibility goal.
    - **Proposal:** a locality with its own attributable `range`/`figure`, a working self-canonical and unique content is INDEX and in the sitemap, whatever the city share.
    - **Keep:** NOINDEX for `updating`, `coming_soon`, missing evidence and tracking-only pages; the uncertainty, source and date display; and the underlying publication and trust checks.
    - **Tests:**
      - unit: gate=false with a page-level range gives INDEX; gate=false with tracking only gives NOINDEX; `updating` gives NOINDEX;
      - sitemap parity: every INDEX locality is in the sitemap, and nothing else is;
      - browser metadata on an affected page (a synthetic fixture, since no live page is affected).
    - **Priority:** it unblocks the first city that crosses from "some" areas with evidence to "many". Schedule it before area data expands beyond Ahmedabad.
26. **Duplicate brand in the search page title (Third Eye):** it renders "Search · Growth Atlas | Growth Atlas". `web/app/search/page.tsx` sets a title that already includes the brand, and the layout template appends "| Growth Atlas" again. Use `title: "Search"` or an absolute title. A later web release is fine.
27. **Progressive boundary coverage for the state → city → area map system (Third Eye, 2026-11-27).**
    - **Now:** India has 36 linked state/UT polygons (Survey of India via NWDP). Gujarat has 33 district polygons, coloured by GujRERA projects but NOT linked (districts have no pages; SoI 2025, same NWDP pipeline; see `web/public/geo/PROVENANCE.json` and `docs/platform/GEO_SOURCES.md`) plus city points. Other states have a state outline plus city points. City pages have linked area points. Ahmedabad has 2016 AMC wards as context.
    - **Step 1, district polygons for priority states:** use the NWDP "District Boundary" dataset (733 districts, updated 5 May 2025; https://nwdp.nwic.gov.in/dataset/district-boundary).
      - Reuse the Gujarat pipeline: download, sha256, subset per state, canonical names and LGD codes, and a provenance entry.
      - First validate the licence and usage terms on the dataset record, and district renames or splits (as with Vav-Tharad).
      - Never promise city or area polygons from this layer.
    - **Priority, by data strength and traffic:**
      1. Maharashtra (RERA leader, 49,061 projects; Mumbai and Pune index cities)
      2. Karnataka
      3. Tamil Nadu
      4. Telangana
      5. Uttar Pradesh
      6. then the rest of the 21 data-bearing states.
    - **Step 2, verified municipal ward or locality boundaries per city,** only where an openly licensed source exists (for example AMC 2024 wards, backlog 24).
    - **Throughout:**
      - Label the geometry level plainly (state, district, ward or point).
      - Keep city and area point links plus full text lists as the fallback.
      - Never fabricate polygons.
    - **Done when:** each new layer has a provenance entry, a name-reconciliation test, linked shapes or text lists in no-JS e2e, and the geometry-level caption.
    - **Done 2026-11-27: Maharashtra.** The page shows 36 SoI district outlines as orientation only: neutral, unlinked, and no metric is implied. City dots link. Crowded dots get a "pick a city from the list" link to `#cities`. The three renamed districts carry current names. The source subset is byte-identical to the national file, and check 4 passes.
    - **Next (Third Eye):** colour the city dots by one dated city-level index measure already in Atlas, with a legend and a neutral colour for missing values. Fill district polygons only when defensible district-level data exists.
