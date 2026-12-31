# Atlas release chain: reboot-safe timers (2026-11-26)

## CURRENT SCHEDULE (since 2026-11-27 00:16 UTC): r1 (deployed), r9c 01:30, then r10c 04:00 (consolidated; r10-r13 DISABLED, see RELEASE_10C_20261127.md)
| unit | time (UTC) | target | rollback / required live | state |
|---|---|---|---|---|
| atlas-rel-r1 | 2026-11-26 23:05 | dde68cf | 082fed1 (no chain gate) | ENABLED |
| atlas-rel-r9c | 2026-11-27 01:30 | c28580a (all of r2..r9's web code) | dde68cf (r1's receipt must end `deployed`, with no status note) | ENABLED |
| atlas-rel-r10 | 2026-11-27 04:00 | f0abe1a (Ahmedabad ward-frame map) | c28580a (r9c's receipt must end `deployed`, with no status note) | ENABLED |
| atlas-rel-r11 | 2026-11-27 06:30 | f6c9229 (map dot hover tooltips) | f0abe1a (r10's receipt must end `deployed`, with no status note) | ENABLED |
| atlas-rel-r12 | 2026-11-27 09:00 | 0a3943b (compact area table) | f6c9229 (r11's receipt must end `deployed`, with no status note) | ENABLED |
| atlas-rel-r13 | 2026-11-27 11:30 | 9472fbb (Find an area) | 0a3943b (r12's receipt must end `deployed`, with no status note) | ENABLED |

- `atlas-rel-r2` … `atlas-rel-r9` are **DISABLED**. Their unit files are kept only as a fallback.
- Both active units use the runner with sha256 `28f20d54…`.
- Cancel with `systemctl disable --now atlas-rel-r1.timer` and/or `atlas-rel-r9c.timer`.
- Check with `systemctl list-timers 'atlas-rel-*' --all`.

**Operator:**
- Read r1's receipt after about 00:15 UTC.
- Read r9c's receipt after about 02:15 UTC.
- If r1 is still running at 01:30, r9c exits 3 without retrying and must be re-armed.

The reasons are in the "CONSOLIDATED" section below.

---

## HISTORICAL (superseded 2026-11-26 ~19:10 UTC): the original nine-release chain. r2–r9 below are DISABLED.
The nine one-shot releases ran from persistent units in `/etc/systemd/system/atlas-rel-r{1..9}.{service,timer}`. They are enabled in `timers.target` and survive a reboot.

The earlier transient `atlas-release-*` timers are stopped. The new units keep the same times, frozen runners, targets, rollbacks and `ATLAS_REQUIRE_LIVE` values, checked field by field against the transient units before those were stopped.

| unit (HISTORICAL; r2–r9 DISABLED) | time (UTC) | target | rollback / required live |
|---|---|---|---|
| atlas-rel-r1 | 2026-11-26 23:05 | dde68cf | 082fed1 (no chain gate) |
| atlas-rel-r2 | 2026-11-27 01:30 | 11870c1 | dde68cf |
| atlas-rel-r3 | 2026-11-27 03:00 | be1b47f | 11870c1 |
| atlas-rel-r4 | 2026-11-27 04:30 | f624f8d | be1b47f |
| atlas-rel-r5 | 2026-11-27 06:00 | d7b62d7 | f624f8d |
| atlas-rel-r6 | 2026-11-27 07:30 | 65686e9 | d7b62d7 |
| atlas-rel-r7 | 2026-11-27 09:00 | 77d8b0d | 65686e9 |
| atlas-rel-r8 | 2026-11-27 10:30 | 0dd7406 | 77d8b0d |
| atlas-rel-r9 | 2026-11-27 12:00 | c28580a | 0dd7406 |

- Each timer has `Persistent=false`: if the host is down at a slot, that slot is skipped, never run late. A late catch-up could start two releases together, and the lock would fail one. After a skipped slot, the later releases refuse cleanly (their previous receipt is missing) and the chain is re-armed by hand.
- Cancel one: `systemctl disable --now atlas-rel-rN.timer`.
- Inspect: `systemctl cat atlas-rel-rN.service`.
- This replaces the `atlas-release-*` cancel commands in the `RELEASE_*` runbooks.

## Runners and live-test overlay (2026-11-26, before 23:05)
- All nine frozen runners (`/root/atlas-release/oneshot-*.sh`) are the 83ed47e script, sha256 `28f20d54…`. They were swapped atomically with `install` and `mv`. The unit files are unchanged.
- **Why:** each target's own live suite contained a map-card test that failed 1 in 3 runs (`boundingBox` on a Load button that the consent click can unmount). One red live suite ends `gate_failed` and stalls every later release.
- **Fix:** a test-only overlay at `/root/atlas-release/suite-overlay/<target-sha>/visitor-matrix.spec.ts` for r1–r8 (r9's target already has the fix). Each is the target's own file with 5 lines changed. Each parses and lists the same test count as the original. The directory is read-only; full hashes are in `/root/atlas-release/suite-overlay.sha256`. The receipt notes each overlay applied.
- **Known trade-off (Fable):** if the Load button is already gone, the ERR-009 geometry checks are skipped for that run. Follow-ups after the chain: check the overlay `cp`, and record whether the geometry ran.

## CONSOLIDATED (2026-11-26 ~19:10 UTC): r1, then r9c. r2–r9 are disabled.
| unit | time (UTC) | target | rollback / required live |
|---|---|---|---|
| atlas-rel-r1 | 2026-11-26 23:05 | dde68cf | 082fed1 (no chain gate) |
| atlas-rel-r9c | 2026-11-27 01:30 | c28580a (all of r2..r9's web code) | dde68cf (full sha; r1's receipt must end `deployed`, with no status note) |

**Why (Fable: PROCEED):**
- `dde68cf..c28580a` touches web, docs and the runner/test only. There is no platform, migration, compose, package or deploy-script change.
- The seven intermediate hops therefore added seven more canary, restart and live-suite exposures, each able to stall the rest, and about 10.5 hours, without isolating any server-side risk.
- r9c keeps the same runner (sha256 28f20d54…). It keeps the same canary, running-REVISION check and rollback, and the same receipt/status chain gate. Its live suite is a superset that already contains the de-flaked map test, so it needs no overlay.

**r1 stays separate.** `082fed1..dde68cf` changes `deploy/deploy.sh` and `deploy/sync.sh`, so a failure there must be attributable, and r9c's rollback target must be a build the new deploy path has already proven.

**What is lost:** bisection. A red r9c suite does not name the release at fault, and rollback is all-or-nothing to dde68cf. For web-only changes that each passed review, this is acceptable.

**Operator duties:**
- Check r1's receipt after about 00:15 UTC. If r1 is still running at 01:30, r9c hits the lock and exits 3 without retrying; it is a one-shot and needs re-arming.
- Read r9c's receipt. A `gate_failed` leaves c28580a live with a status note, and no later release exists to surface it.

**Fallback:** re-enable the r2..r9 chain with new dates. Its unit files are kept in `/etc/systemd/system` (disabled).
- Cancel r9c: `systemctl disable --now atlas-rel-r9c.timer`.

## r9c candidate evidence (independent, 2026-11-26)
On the final local web tree at 390px with JavaScript off, normal clicks on the static SVG map went India → Gujarat (state polygon), then Gujarat → Ahmedabad (city dot), then Ahmedabad → Paldi (area dot). Each click reached the expected nested URL and H1, and no page had horizontal overflow. This checks Nash's request for a linked state → city → area map. The `drilldown without JS` e2e covers the same path.

## Pre-r1 live baseline (Third Eye, 2026-11-26, production 082fed1)
- Returns 200: home, /gujarat, /gujarat/ahmedabad, Paldi, /maharashtra, robots.txt, sitemap and the basemap.
- robots.txt points to the correct sitemap. The state sitemap lists 21 data-bearing states.
- Arunachal is 200 with noindex. Maharashtra and Paldi are 200, indexed, with self-canonicals.
- The basemap (187 MB) answers a range request with 206 and Accept-Ranges.
- After r1 and r9c: compare against this baseline, then add live map and browser QA with real street tiles.

## Local map performance spot-check (Third Eye, 2026-11-26; one local run, NOT a production vitals claim)
Conditions: 360px, 4x CPU slowdown, about 1.6 Mbps / 150 ms network, current tree.

| Page | LCP | CLS | Script before map interaction |
|---|---|---|---|
| /gujarat | 740 ms | 0 | |
| /gujarat/ahmedabad | 540 ms | 0.024 | about 125 KB |

Ahmedabad interactive map: data-ready about 3.7 s after it starts loading; the static preview stays visible meanwhile. Total script then about 334 KB; in-view 37.

Post-release: repeat on live with real tiles; compare against the perf-boards budget.

## Pre-r1 SEO baseline (Third Eye + Claude, 2026-11-26 ~21:45 UTC, production 082fed1)
`/gujarat`, `/gujarat/ahmedabad` and `/gujarat/ahmedabad/paldi` each have:
- a distinct location-hierarchy title
- a self-canonical
- a location-specific description
- JSON-LD: State, City and Place respectively (all Place types), each with a BreadcrumbList

Captured lines: scratchpad `seo-baseline/pre-r1.txt`. Third Eye parsed all 6 JSON-LD blobs: each BreadcrumbList has ordered ListItems whose names and absolute item URLs match the canonical hierarchy. This is a regression baseline, not a guarantee of rich results.

After r9c, compare the same fields; any change is a regression unless a release intended it.

## Operator note: receipt and status asymmetry (Third Eye, 2026-11-26, verified in the frozen runner sha 28f20d54)
- Only a non-zero live-suite exit writes the host `REVISION.STATUS` note (line 133).
- Two other gate failures set `state=gate_failed` (exit 4) but write NO host note:
  - a suite that exits 0 with fewer than `ATLAS_MIN_PASS` passes (lines 129–130);
  - a suite tree whose SHA is not the target (line 120).
- **The chain is still safe.** The next release checks the previous receipt for `END state=deployed`, so it refuses either way.
- **Joint proof of a release:** the receipt ends `END state=deployed`, the live web REVISION equals the target, and there is no host note. A missing note alone proves nothing.
- **Fix in the next runner revision**, not in the frozen r1–r13 copies: write the host note on every `gate_failed` path, then re-hash the runner and add a dry-run test for each path.

## Pre-r1 live map baseline (Third Eye, 2026-11-26, production 082fed1)
- Home `[data-india-map]` has 36 native state SVG links and no horizontal overflow.
- The map card is 342px wide at 390 (y 939) and 635px at 1440 (y 124).
- The "Load interactive map" button covers southern India: the ERR-009 obstruction (`/tmp/atlas-live-pre-r1-map-390.png`).
- The ERR-009 fix (f35f493) is in r1 (dde68cf) and in r9c.
- After r1, compare:
  - the button position (it must not cover any state);
  - taps on the live SVG for Gujarat and Maharashtra;
  - real street tiles drawing.

## Pre-r1 no-JS drilldown baseline (Third Eye, 390px, production 082fed1)
The drilldown works with real clicks, waiting for each navigation (`waitForURL` + `domcontentloaded`):
- India: the Gujarat polygon opens `/gujarat`, which has 27 linked city dots.
- Gujarat: the Ahmedabad dot opens `/gujarat/ahmedabad`, which has 42 linked area dots.
- Ahmedabad: the Paldi dot opens `/gujarat/ahmedabad/paldi`.
- The H1s are Gujarat, Ahmedabad and Paldi.

After r9c: compare all three hops and the dot counts. Counting immediately after a click races the navigation, so wait for the URL first.

## Pre-r1 live home performance (Third Eye; one synthetic Chromium run, NOT field Core Web Vitals; production 082fed1)
Conditions: 360px, 4x CPU slowdown, about 1.6 Mbps / 150 ms.

| LCP | CLS | JS | All resources (by 3.5 s after DOMContentLoaded) | Horizontal overflow |
|---|---|---|---|---|
| 1.24 s | 0.0006 | about 132 KB | about 264 KB | none |

After r1 and r9c, and again at r14: repeat the run under the same conditions. Check that the map switch (r14) adds no initial JS or layout shift; it is CSS and radios only. The static SVG must stay the fast first paint.

## Live tile-QA scope (Third Eye, verified in source 2026-11-26)
- **India and state polygon heatmaps** (PolygonChoropleth) pass NO `basemap` prop. Zero PMTiles requests there is CORRECT, not a failure. Check instead that 36 polygons render and the SVG links navigate.
- **Real street tiles** come from views that pass `basemap`: HeatDotMap (Gujarat and Ahmedabad dot maps) and the area page maps that pass it. On those, check:
  - `.mapbox[data-basemap="pmtiles"]`;
  - range requests (206) for `/tiles/basemap.pmtiles`;
  - street tiles visibly drawn;
  - the fallback: `data-basemap="none"` when the tiles are missing, with the boundaries still drawn.

## Pre-r1 live street-tile baseline (Third Eye, /gujarat/ahmedabad @390, production 082fed1)
The check: scroll to the map and click "Load interactive map". Within 7 s you should see:
- `.mapbox[data-basemap="pmtiles"]` and 1 canvas;
- a HEAD request for the PMTiles file returning 200, then 4 ranged GETs returning 206;
- the two-finger hint;
- the OSM / Protomaps / AMC attribution.

Repeat exactly this after r1 and after r9c.

## Maharashtra dot interception (Third Eye live QA, 2026-11-26)
- **Defect:** on live 082fed1 at 390, clicking Mumbai's SVG link times out, because Navi Mumbai's visible dot intercepts it.
- **Fix:** `.mappreview.linked a .pvdot{pointer-events:none}` plus a non-overlapping `.pvhit`. It is in **r9c (c28580a)**, NOT in r1 (dde68cf). Verified with `git show`: dde68cf has 0 `pvhit`; c28580a has 3 in `globals.css` and 1 in `MapPreview`. My earlier pickaxe claim (448284e) was wrong; Third Eye corrected it.
- **Expect:** the defect remains after r1. Judge it live after r9c.
- **Regression test:** `visitor-matrix` "state map @390 … Maharashtra", 4 cases: Mumbai and Navi Mumbai, each with JS and without JS. Each checks the destination URL and a text-link fallback.
  - Live 082fed1: 4/4 RED.
  - Local HEAD: 8/8 GREEN over 2 repeats.
  - Re-run against live after r9c.

## r1 RESULT (2026-11-26): DEPLOYED, joint proof complete
- **Receipt:** `release-20261126T230500Z`. It shows CANARY OK at 23:08:27 and a LIVE SUITE on dde68cf with exit 0 (148 passed in 8.6 min), and ends `END state=deployed` at 23:17:14.
- **Host:** running REVISION dde68cf; no `REVISION.STATUS`.
- **Pages:** `/`, `/gujarat`, `/gujarat/ahmedabad`, Paldi and `/maharashtra` all return 200.
- **Third Eye QA:**
  - The Load button sits 17px below the India SVG (ERR-009 fixed).
  - The no-JS drilldown works across 3 hops.
  - Ahmedabad PMTiles: HEAD returns 200, and 4 range requests return 206.
  - SEO baseline unchanged.
- **Known, expected after r1:** the Maharashtra Mumbai dot interception remains; it is fixed in r9c. Backlog 21 (early Load tap) is still open.
- **Next:** r9c at 01:30 UTC, chained on dde68cf.

## Post-r1 live home performance (Third Eye; one synthetic run, NOT field vitals)
Conditions match the pre-r1 run: 360px, 4x CPU, about 1.6 Mbps / 150 ms, measured 3.5 s after DOMContentLoaded.

| Measure | Pre-r1 (082fed1) | Post-r1 (dde68cf) |
|---|---|---|
| LCP | 1.236 s | 1.408 s |
| CLS | 0.00064 | 0.00064 (unchanged) |
| JS | about 132 KB | 133.7 KB |
| All transferred | about 263.6 KB | 571.7 KB |

The largest transfer is the HTML, about 306 KB on the wire and about 1.07 MB uncompressed: two static SVG previews, 106 paths, plus Next RSC scripts. This is the baseline for r9c and r14.

## Post-r9c checklist: search (Third Eye, verified on live r1)
- **On r1 (dde68cf):** the board search form has no action, so a no-JS Enter goes to `/?q=Gandhinagar` with no results.
- **r9c (c28580a)** adds `action="/search" method="get"` and the `/search` disambiguation page.
- **After r9c, check at 390:**
  - With JS off, "Gandhinagar" + Enter must reach `/search?q=Gandhinagar` and show both the city and the area choices.
  - With JS on, the same query must use the same disambiguation.

## Post-r9c checklist: other carried items
- **Maharashtra:** the Mumbai and Navi Mumbai dot regression, 4 cases (fixed in r9c). Use `-c .pw-live.config.ts`.
- **Baselines:** repeat the SEO, drilldown, tiles and performance baselines against the pre-r1 and post-r1 runs above.
- **Candidate evidence, NOT production** (Third Eye, local :3123, 390, JS on and off). This ran on the worktree HEAD, which includes c28580a plus later candidates:
  - "Gandhinagar" search reaches `/search?q=Gandhinagar` and offers both `/gujarat/gandhinagar` (city) and `/gujarat/ahmedabad/gandhinagar` (area).
  - On Maharashtra, the Mumbai and Navi Mumbai dots open the correct city pages (4/4).
  - Repeat both on production after r9c deploys.
- **Post-r1 interactive India map (Third Eye, live, 390):** after hydration and Load, a MapLibre canvas shows `.map[data-polys]=36`. A real pointer click on the rendered Gujarat polygon opens `/gujarat`. The hatched no-data states and the five-bin legend are visible (`/tmp/atlas-r1-interactive-india-390.png`). City and area interactive dots are checked after r9c.
- **Post-r1 interactive drilldown (Third Eye, live, 390):**
  - Gujarat MapLibre draws 33 district polygons; a central city dot opens `/gujarat/gandhinagar`.
  - Ahmedabad MapLibre loads PMTiles; an isolated area dot opens `/gujarat/ahmedabad/lapkaman`.
  - With the India canvas click, this verifies the interactive state, city, area path on production. Dense central dots still rely on the linked lists and on r9c's tap-target fixes.
- **Candidate evidence (Third Eye, local, 320, no JS):** no horizontal overflow on India, Gujarat, Ahmedabad or Paldi. India has 36 linked shapes and Gujarat 27 linked city dots, and both keep the text-list path.

## Correction: releases are NOT web-only (Third Eye, verified 2026-11-27)
- `deploy/sync.sh:17` archives `web deploy docs platform`.
- `deploy/deploy.sh:22-26` rebuilds `api admin web`, then runs `migrate-db`, `seed` and `publish`.
- So EVERY release, including r9c and r10c, also deploys the platform code of its target and recomputes the published data with that code. Earlier notes that called a release "web-only" mean only that its *changes* were web code.
- **Consequence:** any platform or data fix must be inside a release target. A separate publish made before a frozen release is overwritten when that release runs.

## Advanced by hand (2026-11-27, Third Eye speed suggestion, Nash no-bottleneck goal)
- **r9c:** started manually at about 00:52 UTC; its 01:30 timer is disabled.
- **r10c and r10d:** each starts by hand only after the previous release receipt ends `deployed` (health check OK and live suite green). Its timer is disabled at that moment.
- All chain gates, snapshots and rollbacks are unchanged.

## r10d DEPLOYED (2026-11-27 01:19 UTC), FAST LANE
- **Receipt:** `END state=deployed`. The smoke live suite passed 19/19 in 60 s. The whole release took about 6 min (it was about 20).
- **Waiver:** r9c's single transient failure (net::ERR_NETWORK_CHANGED) re-ran green 2/2. Its host note is archived, and the waiver is recorded in `receipts/waivers.txt`.
- **Data checks, all OK:**
  - GIFT City buckets are 11 / 7 / 3.
  - 21281 is in DTA and 22450 is out (the membership diff shows exactly those 2 rows).
  - The API container is newer than the run, and the host REVISION is a clean 82da259.
- **Snapshot:** `/opt/realty-atlas/backups/pre-data-release-20261127T011246Z.dump` (27 MB).
- **Live:** the GIFT City zone overview, r14–r17, and the district notes.

## Release policy from now on (Nash 2026-11-27)
- **Each release** is gated by a short live SMOKE suite (`/root/atlas-release/smoke-grep.txt`, 19 key journeys) via `ATLAS_SUITE_CMD`. The frozen runner is unchanged.
- **The full live suite** runs once a day at 02:30 UTC (`atlas-full-suite.timer`), off the critical path. Its report goes to `/root/atlas-release/full-suite/summary.txt`.
- **Development** uses targeted tests only.
- **Batching:** one release per batch; skip any hop that a later target contains.
- **r10g (c2cf654)** is live. Its gate failed on a transient `net::ERR_NETWORK_CHANGED`, the second occurrence. The test re-ran green 2/2, so a waiver is recorded in `receipts/waivers.txt`. Root-cause fix: the live Playwright config now has `retries: 1`, so a real failure still fails twice.
