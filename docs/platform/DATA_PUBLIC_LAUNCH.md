# Data-public launch (proposal, 2026-11-26) — growthatlas.in

**Scope:** let search engines index the measured data pages (India, measured states, evidenced cities, ranged areas) while
everything commercial stays off. Commercial launch (ads, leads, signup) keeps its own gate: `deploy/launch_check.sh` as it is.

## What is public, what stays off

| Surface | Data-public launch | Commercial launch (later) |
|---|---|---|
| Board pages, sitemaps, unit/price modules, Budget Lens | indexed (`index, follow`, sitemaps listed in robots.txt) | unchanged |
| Sponsor boxes | honest static placeholders, not clickable (e2e asserts) | live AdSlot in the board boxes; Nash's ">= 5 native ads per page" is a COMMERCIAL requirement, not met today |
| Lead forms / OTP | not rendered | needs SMS provider with DLT (blocked) |
| Visitor signup / alerts (`/account/*`) | not linked, `noindex`, API refuses | needs email + SMS OTP (launch_check 6) |
| Admin | 403 at edge (as today) | unchanged |

## Work before the flip (all reversible, preview first)

1. Split the switch: `PUBLIC_LAUNCH` (today: noindex + preview tag) into `DATA_PUBLIC=true` (indexing) and
   `COMMERCIAL_LIVE=false` (ads/leads/signup). Today no separate switch exists: account routes, lead forms and ad serving
   would go live with the single flag. Each surface must read `COMMERCIAL_LIVE` server-side (render + API refuse), with a
   test proving it is off.
2. Edge: drop `X-Robots-Tag: noindex` from `/opt/growthatlas-edge/Caddyfile` only for the data paths; keep it on `/account`.
3. `deploy/launch_check.sh --scope data` runs only checks 4 (provenance), 5 (performance), 7 (analytics/consent), 8
   (cross-browser) on the deployed SHA; checks 1-3 and 6 stay for `--scope commercial`.

## Release criteria (same deployed SHA, verified, reported)

Must hold before noindex is removed:
- **Commercial surfaces provably off:** with `COMMERCIAL_LIVE=false`, the lead, signup/OTP, alert and ad-event write APIs refuse
  (4xx) and a test proves it; no page links to `/account/*` or renders a lead form (crawl of the sitemap URLs asserts it).
- **Canary:** `deploy/canary.sh` CANARY OK.
- **Visitor journeys:** `visitor-matrix.spec.ts`, `first-screen.spec.ts` and `budget-lens-board.spec.ts` green against the live host.
- **Crawlability:** robots.txt lists the sitemaps; every sitemap URL returns 200 with `index`, a self canonical and one h1;
  city entries carry no lastmod; locality lastmod = page change date.
- **Privacy (browser side):** `tests/e2e/privacy-browser.spec.ts` green on the live SHA: no cookie or id before a choice,
  request shape per consent state, Reject persistence, a visible Privacy choices control on board pages, DNT/GPC, copy
  matching the wire. It does NOT verify what the collector stores or deletes: DB persistence stays UNVERIFIED for this launch
  unless `analytics.spec.ts` runs in the local stack; its receipt (launch_check 7) remains the full/commercial gate and is not
  claimed. `/account` and `/admin` stay noindex / 403.
- **Boundary geometry:** none shipped (withheld, `web/lib/geo-shipped.ts`); launch_check 4 checks geometry actually shipped.
- **Data provenance:** every published figure carries its source and date (launch_check 4).
- **Measured performance:** field-like Core Web Vitals on the key pages within budget (LCP < 2.5 s, CLS < 0.1, INP < 200 ms,
  measured, not assumed).

Improvement targets, tracked and reported but not blockers: Lighthouse perf 95 mobile / 98 desktop, a11y / best-practices /
SEO 100; cross-browser first-visit layout (launch_check 8).

## Rollback

1. Set `DATA_PUBLIC=false` and redeploy: pages send `noindex` again.
2. Restore `X-Robots-Tag: noindex` on every path in `/opt/growthatlas-edge/Caddyfile` (keep a copy of the pre-flip file) and
   reload the edge container.
3. Remove the sitemap lines from robots.txt (they are generated from the same flag).
Re-applying noindex does NOT remove pages already indexed at once: they drop out as engines recrawl (days to weeks); use the
Search Console removal tool for anything urgent. No data or schema change is involved.

## Authority

Per Codex (2026-11-26) Nash authorized getting growthatlas.in live and SEO-ready without waiting; the flip proceeds once the
criteria above are verified, and what is live is reported. Recorded earlier (memory, 2026-11-26 00:40 UTC): "noindex until
release 2 + launch_check READY". The newer instruction is taken to supersede it; Nash can override.
