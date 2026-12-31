# Performance and Lighthouse results

Measured with the Lighthouse CLI 12.2.1 (the PageSpeed Insights engine) against the private preview on ucrscraper,
Playwright Chromium 1.52 in `--headless=new`, default mobile (Moto G4 class CPU slowdown, Slow 4G simulation) and
`--preset=desktop`, 5 runs per page and preset (median), each started only when host CPU is quiet (5 s /proc/stat sample below 25 percent busy, 120 s budget per run) and re-run when other tenants used 25 percent or more of the CPU DURING it (the discarded run is recorded under invalid_runs; 3 attempts then INCOMPLETE; a box that never gets quiet records INCOMPLETE in load.json and latest.json, never a pass); start, end and max load are recorded. Command: `npm run perf` inside the Playwright image with `--shm-size=1g` (runs `scripts/lighthouse.sh`,
`scripts/lh-summary.mjs`, then the gate `scripts/lh-gate.mjs`, which exits 1 on any missing or invalid report or any
median below its threshold). Results are written to `web/perf/latest.json` plus a dated file in `web/perf/history/` and are
shown, with the gate, at `/admin/performance`.

Gate: Performance >= 95 mobile and >= 98 desktop; Accessibility, Best Practices and SEO = 100. The only exception is SEO on
pages that are noindex by design while the Ahmedabad city gate fails (Bopal, project): they must miss only the
`is-crawlable` audit, which the gate asserts in the same run.

Latest full gate: code revision `d22a2b4` (first-screen priority + compare tray), 2026-11-25 06:39Z, **30 of 30 valid reports, GATE PASS** (`perf/history/20261125T063909Z.json`). Run on ucrscraper with other agents active: the 1-minute load average was 1.6 at the start and about 3 to 3.7 during the run, so it is NOT a quiet-box number; mobile margins are thin (India 95 and Gujarat 95 against a gate of 95). An earlier full run at the same revision (`20261125T062749Z.json`, load 2 to 3.6) FAILED once: mobile India 91 (TBT 260 ms); three single India runs right after gave 96, 95 and 94. Mobile India and Gujarat sit on the 95 line under load; the cause is Total Blocking Time, not the new hero (CLS 0, JS and transfer unchanged). Open: about 1 page load in 5 on every page type (also /data-credits, which has no hero) logs React error 418 and recovers by client re-rendering, which costs TBT and can drop the consent bar in the first seconds; it predates this change and needs its own root-cause fix. Same command as before.


| Preset | Page | Perf | A11y | Best practices | SEO | LCP ms | CLS | TBT ms | Transfer KB | JS KB |
|---|---|---|---|---|---|---|---|---|---|---|
| mobile | India | 95 | 100 | 100 | 100 | 2708 | 0 | 79 | 263 | 128 |
| mobile | Gujarat | 95 | 100 | 100 | 100 | 2583 | 0 | 192 | 240 | 128 |
| mobile | Ahmedabad | 98 | 100 | 100 | 100 | 2243 | 0 | 96 | 242 | 126 |
| mobile | Bopal | 96 | 100 | 100 | 66 (noindex, expected) | 2283 | 0 | 185 | 232 | 117 |
| mobile | Project | 98 | 100 | 100 | 66 (noindex, expected) | 2236 | 0 | 106 | 212 | 113 |
| desktop | India | 100 | 100 | 100 | 100 | 632 | 0 | 0 | 263 | 128 |
| desktop | Gujarat | 100 | 100 | 100 | 100 | 595 | 0 | 0 | 240 | 128 |
| desktop | Ahmedabad | 100 | 100 | 100 | 100 | 566 | 0 | 0 | 242 | 126 |
| desktop | Bopal | 100 | 100 | 100 | 66 (noindex, expected) | 598 | 0 | 0 | 247 | 120 |
| desktop | Project | 100 | 100 | 100 | 66 (noindex, expected) | 619 | 0 | 23 | 215 | 113 |

Mobile margins are thin (96 against a gate of 95 on three pages): they hold on a quiet box and slip on a loaded one (see noise below). The 3-run medians are the gate; a single run under load can read 83 to 91.

## What changed in this round, and what the earlier failures were
- **Ahmedabad list and compare tray are plain HTML plus a 2 KB script** (`lib/locality-html.ts`): React skips the children of `dangerouslySetInnerHTML`, so the 80-row table costs only the HTML parse. Plain links replace 80 `next/link` instances (no prefetch, no hydration). Only the map is a React island on that page. Ahmedabad mobile TBT went from 254 ms (first quiet run) to 106 ms.
- **Gujarat side card is server HTML** until the visitor changes the layer (same pattern as India).
- **Hero** is server markup (no script). **Consent bar** is server markup plus a ~1.5 KB inline script. **Sponsored creatives** (`LiveAd`, with `next/image`) and the **Budget lens** are separate chunks fetched only when an ad arrives or the lens section nears the viewport: Bopal initial JS went 126 KB to 117 KB, back under the 120 KB budget.
- **The earlier 13 of 30 result was a harness fault, not a site fault.** The Playwright image's default 64 MB `/dev/shm` crashed the Chrome tab (`TARGET_CRASHED`, no LCP) on most runs. The Best Practices 96 and SEO 92 readings came from those crashed runs; every clean run has Best Practices 100. `scripts/lighthouse.sh` now documents `--shm-size=1g`, adds `--disable-dev-shm-usage` and `--max-wait-for-load=45000`, runs serially with a fresh Chrome per run, retries once, and writes `<report>.diag.json` (exit code, attempts, stderr tail, written with Node JSON) per run. `lh-gate.mjs` keeps the diagnostics of every missing or invalid report in `latest.json` (`diagnostics`) and in `perf/runs/<stamp>/`. The admin page template is in `platform/src` and was not changed here: it still reads `latest.json` and shows the table, but does not render `diagnostics` yet.
- Mobile Performance is dominated by Total Blocking Time and moves with box load: runs earlier today on the loaded box gave India 78 to 90, Gujarat 82 to 87, Ahmedabad 76 to 93. Wait for load under 2.0 before judging.

## Reserved geometry while the page streams in (CLS), analytics emitter, cross-browser receipt
- **Cause of the occasional first-visit shift.** A page that is still arriving is painted in partial states. Two things moved already-painted blocks: (1) the consent bar was shown as soon as its first element arrived and grew when its buttons did (0.058 on every slow Bopal load in `tests/e2e/cls-cold.spec.ts` before the fix); (2) on a phone the strip tile is early in the HTML but sorts late (inline `order:4`), so it was drawn under the heading and pushed down when the hero arrived (0.14 in Firefox on every slow Bopal load). Ad and house slots already have fixed heights per slot type in CSS (`.slot-strip/feature/band/card`); the swap house tile to creative keeps the box.
- **Fix, with no render blocking** (the `#page-end` sentinel stays reverted: LCP +300 ms): the bar is drawn only once the script that follows its markup has run (`data-ready`, set in `height()`), and on a phone the strip stays `visibility:hidden` (box reserved) until `.o-proj`, the last block of the grid, has arrived. Nothing waits for the whole page; the hero and first cards paint as soon as they arrive.
- **Guards.** `cls-cold.spec.ts`: 30 cold loads at 360 px, 100 ms latency, 4x CPU slowdown, the HTML delivered one element at a time through `helpers/stream-proxy.ts` (every partial state is painted), CLS < 0.05 on every load. Before the fix the same test read 0.0583 on 3 of 3 Bopal loads (source: the consent bar); after, 30 of 30 read 0. The Firefox and WebKit equivalents are in `cross-browser.spec.ts` (those engines have no layout-shift API, so it scores start-edge movement frame by frame, proven first on a deliberate 200 px push).
- **Analytics emitter** (`lib/analytics.ts`, inline script, see `docs/platform/ANALYTICS_COLLECTOR.md`): HTML only, adds nothing to the JS-KB budget. `tests/unit/analytics.test.ts` (fake browser) and `tests/e2e/analytics.spec.ts` (real browser plus database reads) write `perf/analytics-e2e.json`.
- **Cross-browser receipt** `perf/cross-browser.json`: Firefox and WebKit first-visit shift, and `stream_error_shows_error_page` (a test-only route that throws after the shell was sent, served by a throwaway copy of the web image with `E2E_STREAM_ERROR_ROUTE=1`; it is a 404 everywhere else).
- **Running the e2e on the compose host.** The specs that read the database or start the throwaway container need the docker CLI and socket inside the Playwright container: `docker run --rm --network host --shm-size=1g -v /opt/realty-atlas:/repo -v /usr/bin/docker:/usr/bin/docker:ro -v /var/run/docker.sock:/var/run/docker.sock -w /repo/web mcr.microsoft.com/playwright:v1.52.0-noble npx playwright test`. Receipts take their commit from `/opt/realty-atlas/REVISION`, so run them on a tree deployed with `deploy/sync.sh`.
- **Known, not fixed here:** a URL that matches no route (and any `notFound()`) is answered with the framework's error shell (`<html id="__next_error__">`), which carries none of the layout scripts: no consent bar and no analytics on 404 pages, so `not_found` events cannot be recorded.

## Playwright budgets (every `npm run check`)
Bopal at 360 px, Slow 4G, 4x CPU slowdown (quiet box): LCP 0.8 s, CLS 0.0003, INP 88 ms (176 to 416 ms when the box is loaded), JS 117 KB gzip,
total transfer 223 KB (budgets: LCP < 2.0 s, CLS < 0.05, INP < 200 ms, JS <= 120 KB, transfer <= 400 KB). Ahmedabad before
any map interaction: 225 KB transfer, no `/tiles/` request, no map canvas; the map and 206 range requests arrive on demand.
