# GrowthAtlas page audit, 2026-12-01 (design rules + JS performance)

Method: 17 live templates scanned with `impeccable detect` (desktop 1440 and mobile 390, headless Chromium, via CDP), 9 with Lighthouse 12.8 mobile, HTML payloads measured with curl. Evidence type: **lab** only, on a loaded client box (load average 7-9): treat timings as relative, re-measure on a quiet box before claiming a gain. No field (CrUX/RUM) data exists. Nash's approved board tokens win over detector defaults; items marked (tokens) need his call, not a fix.

## Scores (Lighthouse mobile, lab)
| Page | Perf | A11y | LCP | TBT | TTFB | Wire |
|---|---|---|---|---|---|---|
| / | **53** | 100 | 3.8 s | **1445 ms** | 662 ms | 335 KB gz (1.2 MB raw, 286 RSC chunks) |
| /gujarat/ahmedabad | 73 | **95** | 2.8 s | 598 ms | **1810 ms** | 298 KB gz (1.4 MB raw) |
| /delhi/delhi | 82 | 100 | 2.1 s | 548 ms | 966 ms | 150 KB gz (671 KB raw) |
| /gujarat/ahmedabad/bopal | 83 | 100 | 3.3 s | 250 ms | 494 ms | 186 KB gz |
| /gujarat | 84 | **95** | 2.4 s | 422 ms | 368 ms | |
| /maharashtra, /delhi, /how-we-calculate, /maharashtra/pune | 92-96 | 100 | 1.7-2.0 s | 200-270 ms | 250-350 ms | pune 78 KB gz |
Best-practices and SEO: 100 everywhere sampled. CLS ~0 everywhere.

## Performance gaps, ranked by measured cost
1. **Home page main-thread cost.** Document task 4.0 s, TBT 1.45 s, LCP 3.8 s. The HTML carries 1.2 MB of inline RSC payload (286 `__next_f.push` chunks). Fix lever: send less data in the first document (defer below-fold board data, stream it, or fetch on visibility); then re-measure. Same pattern on Ahmedabad (1.4 MB, 292 chunks) and Delhi (671 KB).
2. **Every page is dynamic and `no-store`.** `app/layout.tsx:71 export const dynamic = "force-dynamic"` makes all pages render per request (`Cache-Control: private, no-cache, no-store`). Effects: TTFB 0.25-1.8 s, no CDN/edge caching, **back/forward cache blocked on every page** (Lighthouse `bf-cache`: MainResourceHasCacheControlNoStore plus a no-store JS request). Lever: per-route ISR (`revalidate` 300-3600 s) for public read-only pages, keeping force-dynamic only where a request cookie is read. Needs care: the Account link and consent state must not be cached per user.
3. **Ahmedabad TTFB 1.8 s** (lab, one run): slowest server render; profile the API calls it fans out to.
4. Forced synchronous reflow in first-party inline script at `/` (44 ms): batch reads before writes.
5. Shared chunk `1255-*.js` costs 240-590 ms scripting on every page: inspect what it carries (map library or charts?) and load it on visibility where the page is not map-first.

## Accessibility gaps
- `aria-required-children` on `/gujarat` and `/gujarat/ahmedabad`: a `role=tablist` div whose children are not `role=tab` (a11y 95). Fix the tab markup.
- Tiny body text, 11px, on `/delhi/delhi`, `/gujarat/ahmedabad`, `/maharashtra/mumbai`.

## Design-rule findings (impeccable detect)
| Rule | Hits | Where | Note |
|---|---|---|---|
| line-length >80ch (~106) | 16 | home, state, city, area, datasets, data-credits | add `max-width:65-75ch` to prose containers |
| tiny-text 11px | 6 | city T2, Ahmedabad, Mumbai | raise to 12-13px where it is body copy, not a chart label |
| nested-cards | 4 | Ahmedabad, Bopal | card inside card; flatten one level |
| ai-color-palette (cyan gradient) | 4 | Delhi, Mumbai | (tokens) Nash's board palette; confirm before changing |
| cramped-padding 3.9px | 4 | home, /gujarat | one-pixel bump |
| repeating-stripes (advisory) | 4 | home, /gujarat | (tokens) |
| border-accent-on-rounded | 2 | Bopal | 6px top border on 18px radius |
| heading-rhythm | 1 | /datasets/city-listings | h2 "Fields" 8px above vs 16px below |
Clean (0 findings): /india, /maharashtra (1), /delhi (1), login, register, privacy, search, how-we-calculate (5 line-length only).

## Coverage gaps (data, same rule for every place)
- Only 20 of 75 sitemap city pages render the Template 2 context blocks (`city-context`); the rest show no government/market context. Gujarat cities, Pune, Nagpur, Nashik, Thane, Faridabad, Coimbatore, Indore, Bhopal and others lack it. Cause is data (no detail/context facts matched), not code; the audit/heal layer will list the exact missing datasets per place.
- Noida and Greater Noida show no programmes panel (no metro/smart-city/PMAY match): check aliases (Gautam Buddha Nagar).
- Howrah shows context without Template 2 blocks (`city-psf` absent): check why.
- Knight Frank panel appears for 11 cities only (the report's coverage), by design.

## Next (needs Nash's go-ahead where marked)
1. Cut first-document payload on home/Ahmedabad (largest, measured). 2. Make public pages cacheable (ISR) to unblock bfcache and cut TTFB (go-ahead: changes serving behaviour). 3. Fix tablist ARIA + line-length + tiny text (safe, small). 4. Re-measure on a quiet box and add thresholds to `perf-boards.spec.ts`.
