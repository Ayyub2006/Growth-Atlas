# Realty Atlas: platform design (analytics site + Smart Ads + Ads Manager)

Status: APPROVED by Nash, 2026-11-24 (with the decisions recorded through §16g, §15a and §15b). Nothing is built yet.
Builds on: `2026-11-19-collection-module-design.md` (data collection). Where the two conflict, THIS document wins (see "Superseded rules").

## 1. Intent and the why
Realty Atlas is a free, public property-market analytics site for India. A visitor drills from India to a state, then a city, then a locality. They see how real estate is growing there compared with the level above, and why. It is for people thinking about buying, selling or investing. The goal is that they come back every time they think about property.

The business is advertising. Builders, brokers and property service providers sign up in a self-serve **Ads Manager**, book ad slots on the state, city or locality pages they care about, and receive leads from visitors. Two loops must both work:
- **Visitor loop:** useful, changing insight plus a teaser email bring them back.
- **Advertiser loop:** leads, a small CRM and performance reports keep them renewing.

Proof the model works elsewhere: Zillow keeps market data free and earns most of its revenue from agent advertising and leads. No Indian site offers a neutral India → state → city → locality drill-down. The big portals (99acres, Magicbricks, Square Yards, Housing) treat analytics as a side feature of their listings.

## 2. Goals
- Day-one site that looks relevant and insightful for Gujarat, and gets more accurate as collection grows.
- India landing → Gujarat map → city → locality, each with charts that explain growth and where it is heading.
- At least 5 native ad placements per page, a hover/tap card, inline lead capture, an emailed lead, and an advertiser CRM with stats.
- SEO and AI-answer-engine visibility built in from the first page (JobLens lessons).
- Architecture that adds a state by adding data rows and source adapters, never by rewriting code.

## 3. Non-goals (for now)
- No listings marketplace. We never show individual listings, owners or contacts to the public.
- No price forecasts until a forecast beats a naive baseline in a backtest (kept from the earlier spec).
- No public API, no mobile app.
- No states other than Gujarat with deep data in rollout 1.

## 4. Anti-goals (failure even if it "works")
- **Invented or tilted numbers.** Every number shown comes from real inputs. Where an area has too little data, it shows a label or "coming soon", never a made-up value. Trends are never inflated to please advertisers.
- **Ads that look like data, or block reading.** Every ad is labelled "Sponsored". Ads never cover charts, never auto-play, and never pop up.
- **A page that jumps while loading.** Ad slot sizes are reserved in advance.
- **An advertiser's paid ad influencing the numbers or labels of an area.**

## 5. Decisions made (Nash, 2026-11-24)
1. Name **Realty Atlas**, India-wide. Gujarat (Ahmedabad first, then its top 15 cities) is rollout 1. Then other states one at a time, after the bottlenecks are found and fixed.
2. **Launch path: Gujarat deep first.** The India landing page and other-state pages use national and published data at the state and city level.
3. **No public sources, dates or sample sizes at launch.** The public sees a blended Realty Atlas figure, with no attribution to any source. Provenance is stored internally (admin-only). A short "How we calculate" page explains the method in general terms only. Showing sources and sample sizes can be switched on later, per page, once the data is strong.
4. **Blend all available numbers**, including figures published by 99acres (Rates & Trends), Magicbricks (PropIndex), Square Yards (heatmaps/rates), smaller sites (HexaHome, Houzekart, Propyaar, etc.), our own portal crawls, NHB RESIDEX, RBI HPI and Jantri, into one consensus figure per area. Nash accepts the terms-of-use and copyright risk (flagged 2026-11-24).
5. **Ads:** at least 5 per page across the header and body, in tiles of different grid sizes. Each tile shows a name and a short line. Hover (tap on touch screens) opens a larger card with a Contact button, which reveals an inline form.
6. **Leads:** stored in our database and emailed to the advertiser with the contact details, a timestamp and visit context. Each advertiser has a dashboard (impressions, views, clicks, leads), a small CRM for their leads, and reports.
7. **Advertisers self-serve:** sign up, create an account, choose a page and slot, book dates, pay, and go live.
8. **Visitors:** a free account offering simple email alerts for preferred areas, deliberately limited so they return to the site to see the details.
9. **Admins** can see all collected data, including personal details captured while crawling. The public sees statistics only.
10. **SEO:** as advanced as possible, so search engines and AI answer services send traffic. JobLens is the reference.

## 6. Approaches considered (launch path)
| Approach | Trade-off | Verdict |
|---|---|---|
| A. Gujarat deep first; India and other states from national data | Fastest to something real; tests data and idea together | **Chosen** (Nash) |
| B. India-wide but shallow | Wide coverage, but every page is thin, which search engines downgrade | Rejected |
| C. Site and Ads Manager launched together | Revenue ready on day one, but slowest, and selling slots with no traffic is hard | Rejected; Ads Manager follows once pages have traffic |

## 7. The blend: how a number is made
For each area (state / city / locality), metric (asking ₹/sqft, by property type) and period (month):
1. **Inputs:** every observation is stored with its source, scrape time, raw value, unit, property type and area mapping (`metric_input` table, admin-only).
2. **Normalise:** convert to ₹/sqft on one area basis (carpet vs built-up vs super built-up are converted with documented factors, or kept separate). Map each source's locality names to our locality IDs.
3. **Clean:** drop outliers per area (median ± k·MAD), duplicate listings (one Square Yards listing appears about 115 times in the sample), auctions (146 rows), and fixed-guess fields (the sample's "rental yield" is a constant per type, so it is not data).
4. **Combine:** a robust weighted mean across origin families (see §16f, which replaces the original "weighted median").
   - **Guard 1:** at least 2 independent inputs, or the area shows a label or range instead of a figure.
   - **Guard 2:** no single source may exceed about 40% of the weight, so our figure is never one portal's number with a new label.
   - Weights favour fresher inputs and larger samples.
5. **Confidence (internal):** each blended figure gets a confidence score from input count, source agreement and freshness. It drives what the page shows:
   - high: exact figure;
   - medium: a range (for example ₹5,400–6,200/sqft);
   - low: a label only (Hot / Rising / Steady / Cooling);
   - none: "coming soon".
6. **Trend:** the direction comes from real period-over-period change in the blended series. Rollout-1 portal figures that already carry history (for example a published YoY change) seed the trend until our own crawls have months of history.
7. **Separate measures stay separate in storage.** Asking price, Jantri (statutory rate) and the NHB index are stored apart. The public blend uses market-price inputs. Jantri and the NHB index appear as their own charts, without source names (for example "statutory rate", "city price index").

## 8. Data sources (rollout 1)
| Source | Kind | Status |
|---|---|---|
| Square Yards, Magicbricks listings | Our own crawl (asking prices, supply, type mix, possession) | Reachable from ucrscraper; sample of 2,167 rows in Nash's Drive |
| 99acres Rates & Trends, Magicbricks PropIndex, Square Yards rates, HexaHome, Houzekart, Propyaar, etc. | Published locality rates and trends | 99acres returned 403 from servers; others to be probed |
| GujRERA | New project supply, pipeline, completion status, developer track record | Blocked from servers; needs an India exit (existing open item) |
| Jantri (Gujarat Revenue) | Statutory land rates | Blocked from servers; same India-exit item |
| NHB RESIDEX, RBI HPI (2022-23 base, 18 cities, all-India = aggregate of those cities) | City-level price indices | NHB 403 (Cloudflare); RBI to be probed |
| OSM + public infrastructure news | Metro lines, bullet train, GIFT City, TP schemes, schools, hospitals | Public |
| Census and other government statistics | Population, urbanisation, for state and India pages | Public |

The collection-module spec still governs crawl mechanics, isolation on ucrscraper, raw snapshots and capacity caps.

## 9. The visitor experience
**Page levels and URLs.** Every level is a real, server-rendered page:
- `/` India
- `/gujarat`
- `/gujarat/ahmedabad`
- `/gujarat/ahmedabad/bopal`
- Property-type views as sub-pages where data allows, for example `/gujarat/ahmedabad/bopal/flats`.

**India (landing):** a map of India coloured by growth, using state and city indices. Gujarat is fully clickable; other states show their national-level figures and "deep data coming". Below the map: the national trend, a state comparison and "fastest-rising cities".

**State (Gujarat):** a map of Gujarat with a heatmap of cities by growth label (Booming / Growing / Steady / Cooling), plus a city ranking and new-project pipeline.

**City:** a map of localities as a heatmap, a city-versus-state trend, where growth is heading (corridors where new supply and asking prices are rising), and infrastructure overlays.

**Locality:** the deepest page.
- Price level (figure, range or label) and trend versus the city and state.
- Supply mix: flats, villas, plots and offices; ready-to-move versus under construction.
- New projects.
- Demand signals: change in listing activity and in our own page traffic and alert sign-ups, which become a "Realty Atlas interest" index over time.
- Nearby infrastructure.
- "Why consider this area" and "Watch-outs", generated from the data.
- Comparisons with similar localities.

**Freshness without dates:** pages show "Updated this week" and a "What changed" strip (3–5 bullets). This is the hook the alert emails point to.

**Map stack (builder's default):** MapLibre GL with open vector tiles (no per-view Google Maps cost). Boundaries come from public state and district shapes. Localities are drawn as points or approximate polygons, built from the listing coordinates (56% of sample rows have lat/long).

### 9a. Budget lens (Codex proposal 2026-11-24, APPROVED by Nash 2026-11-24; revives the Night Atlas mockup's scenario calculator)
**How it works:** the visitor enters a budget (₹) and a property type, picks 2–3 localities or projects (from the compare tray), and sees the **approximate size range that budget buys** in each.

**Example:** "₹75 L buys about 1,150–1,350 sqft in Bopal vs 900–1,050 sqft in Satellite."

**Rules:**
- Uses only confidence-qualified asking-price **ranges** (§16f). No figure-level precision is implied.
- A locality below range confidence shows "Tracking this area".
- The assumptions are shown on screen:
  - asking prices, not sale prices;
  - the area basis (carpet / built-up);
  - the date of the data.
- **Excluded until verified state rules exist:** stamp duty, registration, GST and loans or EMI. There is no loan advice and no forecast.

**Why:** it gives visitors a concrete reason to explore and to save areas to their shortlist.

**Gate:** tested in the 360px India → Bopal prototype before it is added to Phase 2.

## 10. Visitor accounts and alerts
- **Free account:** email plus password, or an email magic link.
- **Up to 3 saved areas.**
- **One weekly email per area:** headlines only, no numbers, each linking to the page. Example: "Bopal: asking prices moved, 2 new projects, demand up."
- **One instant email** only for a big move (a label change, or a large new project).
- **No other options at launch,** to keep visitors curious and returning to the site (Nash's choice).
- **Consent and compliance:** double opt-in, one-click unsubscribe, and handling under the DPDP Act 2023.

## 11. Smart Ads on the page
**Grid:** a 12-column layout. Slot types, all with fixed reserved sizes:

| Slot | Size (columns × rows) | Where |
|---|---|---|
| Header strip | 12×1 | Below the page title |
| Feature tile | 4×4 | Beside the main chart |
| Band | 6×2 | Between chart sections |
| Card ×2 | 3×2 | In the comparison / "nearby" grid |

That is five or more slots per page. Phones collapse to one column, with ad cards placed between sections at fixed points.

**Behaviour:**
- **Tile:** shows the advertiser name, a one-line message, and a small logo or image.
- **Larger card:** opens on hover on desktop (after a short delay) or on tap on touch screens. It shows a fuller message, an image, the RERA number and QR for project ads, and a **Contact** button. The card overlays the page without moving the layout, and closes on mouse-out or Esc.
- **Contact:** reveals an inline form (name, phone, email, optional message), a consent tick naming the advertiser, and phone OTP verification. On submit the card shows a thank-you.
- **Labelling and links:** every slot is labelled "Sponsored", and all outbound ad links use `rel="sponsored"`.

**Relevance:** an ad booked on a page appears in the slot types it booked. Where a page has several advertisers for one slot, they rotate by the share of time sold. Slots placed beside a property-type chart can be booked for that property type (for example villa ads beside the villa chart).

**Performance budget:** ads are served in the same server render (no third-party ad scripts). Images are lazy-loaded with fixed dimensions. Impressions are counted only when 50% of the tile is visible for at least 1 second.

### 11a. Codex UX review 2026-11-24: adopted (overrides §9 and §11 where they differ)
**Navigation**
- The map is a discovery tool, not the only route. Beside it (below it on phones) sit:
  - a **persistent area search**;
  - a **sortable locality list** (price range, trend, supply, new projects).
- A **compare tray** holds 2–3 areas or projects side by side: price range, trend confidence, supply, approvals (RERA), and the last meaningful change.

**Page layout**
- Visual order: one clear market headline and its main chart come first.
- The 5+ Sponsored tiles are spread across the full page.
- No ad ever covers a map or chart.

**Ad card behaviour**
- On phones, tapping an ad opens a **persistent card** with a close button, instead of imitating hover.
- On desktop, the hover card is dismissible (Esc), can itself be hovered without closing, and stays open until dismissed or the pointer leaves (WCAG 2.2, 1.4.13).

**Acceptance criteria**
- Every ad tile, card and map area is reachable by keyboard focus; Enter opens and Esc closes.
- Heatmap meaning never relies on colour alone: each area also carries a text label or pattern, and the sortable list is the text alternative (WCAG 2.2, 1.4.1).

### 11c. Maps are self-hosted, with no keys and no paid service (Nash, 2026-11-25, final)
Nash has no map keys and will get none.
- **Basemap:** an OpenStreetMap-derived vector **PMTiles** extract (Protomaps basemap build, ODbL), for India or at least Gujarat. It is served by our own Caddy from ucrscraper as a static file with HTTP range requests.
- **Assets:** MapLibre GL with the `pmtiles` protocol; fonts (glyphs) and sprites are self-hosted from the same origin.
- **CSP:** `img-src`/`connect-src 'self'`. No third-party tile host, no API key.
- **Attribution:** "© OpenStreetMap contributors" plus the Protomaps credit, always visible.
- **Updates:** the extract is refreshed at most monthly by a script; the disk cost is recorded.
- **Boundaries and markers:** our own GeoJSON (state and district boundaries from a pinned, documented source, with the licence recorded per dataset in `docs/platform/GEO_SOURCES.md`; DataMeet Districts is CC BY 2.5 India, not CC BY 4.0, per Codex 2026-11-25) drawn over the basemap.
- **Fallback:** if the basemap fails, the boundary-only GeoJSON map plus the sortable list still work.

### 11b. Visual direction (Codex proposal 2026-11-24, PENDING NASH REVIEW: not an approved decision)
**Character:** a calm research instrument, not a listings portal.

**Every level (India / state / city / locality), top to bottom:**
1. One large, plain-language headline saying what changed.
2. A compact 3-metric ribbon: price level, direction, supply.
3. Map and sortable ranking as **equal views**.

**Map:**
- One sequential colour scale with an always-visible legend.
- **Amber is reserved for weak evidence** and used for nothing else.
- Areas with too little data show a **"Tracking this area"** empty state, never a blank or a fake value.

**Project page:**
- A dated milestone timeline.
- A **"Since your last visit"** diff, for signed-in visitors with the project on their shortlist, which is what makes the shortlist worth returning to.

**Ads:**
- The five Sponsored tiles use one consistent card style, visually separate from data cards.
- On mobile, the first tile comes after the first useful insight, never above it.

**Map correctness guard (Codex, 2026-11-24; replaces "colour India's states by growth" in §9):**
- **A city index is not a state growth rate, and a missing state is not "steady".**
- At launch, the India map **does not colour states**. Unmeasured states are grey and hatched, with an explicit coverage legend ("Measured / Not yet measured").
- Growth is shown as **observed city points** (cities with an index or blended data) plus a city ranking.
- A state is coloured only when a published state-level metric exists, or a documented, representative aggregation passes a coverage test (for example, its measured cities make up a stated share of the state's urban population).
- The same rule applies to cities on a state map, and to localities on a city map.
- **Separate layers with their own units:**
  - asking-price level (₹/sqft);
  - index growth (% change);
  - supply (projects or units).

  These are never mixed into one colour scale. The visitor switches between layers, and the legend always names the active layer and its unit.

**Prototype first:** India → Gujarat → Ahmedabad → Bopal, at 360px and at desktop width, BEFORE the tile dimensions in §11 are fixed. The §11 slot sizes are provisional until that prototype is reviewed.

**Relation to the earlier "Night Atlas" mockup** (artifact Q8HwHJYf2fUzRFwt2HGKua): keep it as the palette reference only, under this calmer layout. Nash to confirm.

## 12. Ads Manager (advertiser portal)
- **Sign-up:** email, phone OTP, business name, type (builder / broker / service provider) and GST number. Builders add their RERA promoter registration.
- **Verification:** admin approval before the first ad goes live. Project ads must carry the project's RERA number and QR code (Gujarat requires the QR on all promotional material, including digital ads). The system checks the RERA number against the GujRERA register once access exists.
- **Booking:**
  - Pick a state, city or locality page (or a bundle such as "all of Bopal's pages"), the slot type and the date range.
  - See availability, the price, and a traffic estimate for that page.
  - Pay through Razorpay in INR and receive a GST invoice.
  - Sold-out slots offer a waitlist.
- **Creative:** a builder form for the tile and card (name, one line, a longer text, an image, a link), with live previews at all sizes and moderation before going live.
- **Pricing (proposal):** a price per slot per week, tiered by page traffic. Launch at low introductory prices, or free for the first advertisers, to seed the marketplace. Pay-per-lead is added later once lead volume is known.
- **Dashboard:** impressions, viewable impressions, hover-opens, clicks, leads, click-through rate, cost per lead, by booking and by day; CSV export.
- **Lead CRM:** list, statuses (new / contacted / site visit / won / lost), notes, follow-up date and CSV export.
- **Lead email:** sent instantly with the contact details, the time (IST), the page and area, device type, city-level location and any form message.
  - The raw device fingerprint stays internal, for fraud and duplicate checks; it is not shared with the advertiser (DPDP risk, little value to them).
  - **This is a proposal that differs from Nash's message**, which asked for fingerprint data in the email. Nash to confirm.
- **Retention:** weekly performance email, renewal reminders, "traffic on your area rose X%" notices, and waitlist alerts.

### 12a. Advertiser-loop refinement (Codex proposal 2026-11-24, PENDING NASH REVIEW; consistent with Fable's pilot in §16b.5)
- **No invented traffic estimates.**
  - A page shows "New page: estimate unavailable" until it has at least 4 weeks of measured viewable impressions.
  - After that, the estimate is the observed weekly range, never a projection.
- **Funnel tracked per placement (page × slot × advertiser):**
  1. viewable impressions;
  2. card opens;
  3. form starts;
  4. OTP-verified leads;
  5. advertiser-reported outcome (contacted / site visit / won, from the CRM);
  6. renewal.
- **What a slot sells on:** observed audience and lead quality (verified leads and advertiser-reported outcomes), not raw clicks.
- **The Phase-2 pilot comes before prices.** 5–10 hand-onboarded free advertisers show which area and project pages produce qualified leads. Slot prices and self-serve sales open only after that evidence, which replaces the pricing proposal in §12.

## 13. Admin
- All collected data, including personal details captured while crawling (Nash's decision 9).
- Source and provenance browser, blend inputs per area, and confidence scores.
- Advertiser approval, ad moderation, refunds, invoices and fraud flags.
- Lead audit log, and site and SEO health (index coverage, Core Web Vitals).
- Admin access uses separate login with 2FA, and every view of personal data is logged.

## 14. SEO and AI-answer visibility (JobLens lessons applied)
- **Every page is full server-rendered HTML with real numbers,** not an empty JS shell (JobLens's main fix).
- **Static generation:** pages are regenerated when their data changes (incremental static regeneration). Pages for thin areas are `noindex,follow` until they pass an eligibility gate, so search engines never see thin pages.
- **Unique, data-driven text per page:** H1, a summary paragraph, "What changed", an FAQ ("Is Bopal a good investment?" answered from the data), breadcrumbs and internal links to the parent, children and similar areas.
- **Structured data (JSON-LD):** `Place` / `City` / `AdministrativeArea`, `BreadcrumbList`, `Dataset` for area metrics, and `Organization` with `WebSite` (with search).
- **Sitemaps:** split by level, ordered by evidence and traffic, never alphabetically. `lastmod` reflects real data changes. IndexNow pings Bing and Yandex on each change. Google reads the sitemap through Search Console (see 14a).
- **AI answer engines:** AI crawlers allowed in `robots.txt`, and short citable passages at the top of each page.
- **Speed:** Core Web Vitals targets of LCP under 2.5 s, CLS under 0.1 and INP under 200 ms, measured with ads present.
- **Languages:** English at launch. The URL scheme leaves room for `/gu/` (Gujarati) and `/hi/` (Hindi) with hreflang later.
- **Content engine (later):** monthly auto-generated "Ahmedabad market report" pages and shareable charts (each with an OG image) for social media and WhatsApp.

### 14a. Codex review 2026-11-24: adopted
Three items are dropped from the launch gates because they bring no Google benefit:
- **FAQPage markup.** Google stopped showing FAQ rich results in May 2026 and removed the documentation in June 2026 (verified on developers.google.com). On-page FAQs stay for readers only.
- **`llms.txt`.** Google says it does not use it. It is optional and never a gate.
- **Google sitemap ping.** The endpoint was deprecated in 2023. Submit through Search Console and the sitemap's `lastmod`.

That effort goes instead to:
- Crawlable, original **project and locality comparison** pages, for example "Bopal vs Shela" and "projects in Bopal compared".
- A **truthful `lastmod`**, which changes only when the published blend for that page changes.

IndexNow stays (it is used by Bing and Yandex).

## 15. Architecture (builder's default, stated as Claude's call)
- **Web:** Next.js (App Router) with server rendering and ISR; Tailwind; MapLibre; a charts library.
- **Data:** PostgreSQL with PostGIS. Raw snapshots and blend inputs are private. A separate read-only `published` schema feeds the site, so public pages can never read raw personal data.
- **Jobs:** the collection workers from the collection spec, plus a nightly blend → publish → page regeneration step, with a "quality gate blocks publish" rule (from JobLens DATA_GROWTH).
- **Ads and leads:** inside the same app, with a separate `ads` schema, Razorpay webhooks and transactional email (provider to pick: SES or Resend). Lead email and CRM records are written in one transaction, and a failed email is retried with a backoff.
- **Hosting:** collection stays isolated on ucrscraper (collection spec). Where the public web app runs is open (see section 17).

### 15a. The existing collection engine (found 2026-11-24): build on it, don't duplicate it
Nash's Mac session already built **atlas-engine**:
- `~/gujarat-realty/engine`, private repo `automationsbyelite/PropertyAtlas`, last commit d476ae9 (2026-11-20), 730 tests.
- Python (uv), Postgres 16, migrations 0001–0011, sources as `config/sources/*.yaml`, an Ahmedabad gazetteer.

**What it already does:**
- polite, consent-gated collection on an Indian connection: allow-list → consent/decision file → robots.txt → circuit breaker → rate limiter;
- hashed raw snapshots and typed projection (price, area, BHK, date, locality) with confidence, quarantine and drift detection;
- verified **export bundles for the VPS**.

**Division of work:**
- **Mac atlas-engine** = the collector of record for anything that needs an Indian connection (GujRERA, Jantri, NHB, data.gov.in, RBI DBIE).
- **Server** = the admin import (§16e), which takes **engine bundles** as a first-class input type alongside manual files, plus the blend, the site, Ads Manager and admin. One import path; the dedupe guard and ledger apply to both.

**RESOLVED (Nash, 2026-11-24): keep contacts in a locked, admin-only store.** The engine gains a contact vault, encrypted at rest, admin-only with 2FA and every read logged, per §16c.2. Snapshots, logs and exports stay redacted as they are now. Original conflict, kept for the record: the engine redacts ALL contacts before anything touches disk ("contact vault out of scope"). Nash's decision 9 and §16c.2 want an admin-only `pii` store. The engine's own DECISIONS.md also says "backend holds everything, including personal data". Either the engine gains the admin-only contact vault, or crawled contacts are simply never kept. Nash to choose.

### 15b. Hosting (Nash, 2026-11-24, final)
The platform (public site, admin, Ads Manager, import, blend, Postgres) is **built and hosted on the Lead Engine VPS, `ucrscraper`** (vmi3710203, Contabo Seattle).

**Why:** the Hostinger VPS has no storage headroom.

**Resources measured 2026-11-24:** 4 vCPU, 7 GB RAM (about 5 GB available), 96 GB disk (82 GB free), 5 containers already running.

**Constraints:**
- Fully isolated from the UCR Lead Engine (own directory `/opt/realty-atlas`, own Compose project `realty-atlas`, own Postgres, own network; no Lead Engine files or credentials touched).
- **RAM is the tight resource.** The budget is a sum: Postgres 1 GB, Next.js 0.75 GB, import/blend jobs 0.75 GB; total at most 2.5 GB, with memory limits in Compose.
- No deploys or restarts during Lead Engine agent hours, 14:00–23:00 UTC (existing rule).
- The server's US location means India-only sources are still collected by the Mac atlas-engine (§15a) and arrive as bundles.
- Indian visitors are served through Cloudflare's CDN in front of the server, to cut latency.

## 16. Phases
| Phase | Deliverable |
|---|---|
| 0 | India-exit probe (existing); probe the published-rate sites; Nash's Drive sample loaded as the first input |
| 1 | Collection for Ahmedabad plus published-rate collectors; blend engine with confidence; admin data browser |
| 2 | Public site for India landing, Gujarat, Ahmedabad and its localities (SEO complete); alerts |
| 3 | Ads on the page (house ads first, to test layout and speed); Ads Manager, payments, leads, CRM and reports |
| 4 | Gujarat's other top cities |
| 5 | Next state, by repeating the pattern |

Ads Manager selling opens when Gujarat pages show real traffic. The trigger is a monthly visitor number Nash sets.

## 16a. Calls made after the builder check (Claude's calls, Nash may override)
- **Phase 2 is NOT gated on the India exit.** Launch inputs are our Square Yards and Magicbricks crawls plus the reachable published-rate sites. Areas with fewer than 2 inputs show a label or "coming soon". GujRERA and Jantri join when the exit exists.
- **Locality master list:** our own `locality` table, seeded from OpenStreetMap suburb and neighbourhood places in Gujarat cities, with an alias table filled from each source's locality names. Unmatched names go to an admin review queue and are never silently dropped. Boundaries are approximate Voronoi cells around the OSM points, clipped to the city boundary, and refined later.
- **Indexing gate:** a page is indexable when its headline metric's confidence is medium or above, and it shows at least 3 data sections. Otherwise `noindex,follow`. Nightly counts and reasons go to an SEO report, as in JobLens.
- **India and other-state pages** use the RBI house price index (base 2022-23, 18 cities, quarterly; its all-India figure is RBI's aggregate of those 18 cities, NOT state coverage; verified on rbi.org.in 2026-11-24), NHB RESIDEX when reachable, published portal city rates, and census and urbanisation figures. A state with no figures shows its map, context and "coming soon", and stays noindex.
- **"Why consider" / "Watch-outs" / "growth heading"** text comes from templated rules over the data (for example "new supply up and prices rising" → "growth heading here"). No LLM free text at launch, so no statement exceeds the data.
- **Phase 3 house ads** are free placeholders promoting alerts and the Ads Manager, used to test layout and speed. Paid booking has a floor price per slot.
- **Per-source switch:** every source can be removed from the blend with one config flag, and the next publish recomputes without it (needed in case of a takedown request).
- **GSTIN:** format and checksum checked automatically; an admin verifies before the first ad goes live.

## 16b. Fable plan-gate review 2026-11-24: REVISE, changes adopted
1. **A personal reason to return.** Locality averages change too slowly for weekly visits. Add **project pages** (one per RERA-registered project) and a **"My shortlist"** (watch up to 3 areas and/or projects, inside the same free account and the same teaser email). Project pages are the most useful thing for buyers and the richest SEO surface.
2. **GujRERA becomes the backbone; the India exit is the Phase 0 critical path.** Quarterly progress per project gives real absorption (units booked versus unsold), months of inventory, and a **builder delivery scorecard** (on-time versus delayed), which no builder-paid portal publishes neutrally. First confirm that the project JSON actually carries booked and unsold counts. Anti-goal 4 is extended: ad spend can never affect a scorecard or rating.
3. **Blend guards fixed (replaces §7.4 guards):**
   - Reduce each source to ONE figure per area first, then combine across families with the estimator in §16f (NOT a median).
   - Count independence by **origin family**: Square Yards listings and Square Yards published rates are one family, and a small site that republishes portal data counts as the portal.
   - A **figure** needs at least 3 families with no family above 40%.
   - A **range** needs 2 families.
   - With 1 family, show "coming soon" (not a figure).
4. **Display ladder fixed (replaces §7.5–7.6):**
   - High confidence: figure plus trend.
   - Medium: a range, with a trend only if its own trend confidence is medium or above.
   - Low: a level range only, **no direction label**.
   - None: "coming soon".
   Trend = change within each source, then combined, so a source joining or leaving never moves the series. Portal-published YoY figures are stored as a separate seed series, never spliced into ours. "Updated this week" appears only when the blend actually changed.
5. **Phase order revised (replaces §16):**
   - **Phase 0 (now):**
     - India-exit probe and GujRERA field check.
     - Start daily crawl snapshots immediately (trend needs months).
     - Probe the published-rate sites and record their origin families.
     - Business setup: Indian entity, GST, Razorpay KYC, DLT registration for SMS OTP.
   - **Phase 1:** collection and blend; **go/no-go gate:** at least 40% of Ahmedabad's indexed localities reach a range or better (2+ families). If not, re-plan sources before building the site.
   - **Phase 2:** public site (India, Gujarat, Ahmedabad, localities, projects), and lead capture with 5–10 hand-onboarded free advertisers, to measure lead rates.
   - **Phase 3:** self-serve Ads Manager, payments, CRM and reports; alerts and shortlist.
   - **Phase 4:** property-type sub-pages and Gujarat's other cities.
   - **Phase 5:** the next state.
6. **Compliance added:**
   - Brokers advertising must give their RERA agent registration number (builders give the project number and QR).
   - Leads get a privacy notice, consent withdrawal, erasure, a retention period, and a record of which advertiser received them.
   - Crawled personal data gets a stated purpose and retention period.
   - Data text never says "good investment" (it shows facts and "watch-outs"), and FAQ answers are factual.
   - Counsel opinion before any pay-per-lead pricing, because a portal earning per lead may itself need RERA agent registration (MahaRERA precedent, to verify).
   - Lead fingerprint stays internal.

## 16c. Codex data review 2026-11-24: adopted
**1. GujRERA metrics are a hypothesis, not a launch feature.**
The collection spec captured endpoint NAMES only, not response fields. So absorption (booked versus unsold), months of inventory and the builder delivery scorecard are gated. Before any page shows them, a few real quarterly records must be checked to show:
- booked and unsold unit counts;
- stable project IDs;
- promised and actual completion dates.

Until then, project pages show only fields actually observed (registration, promoter, location, declared units, declared completion date).

**2. Crawled personal data: one explicit rule (supersedes collection spec lines 21, 60 and 78–79 where they conflict).**
- **Raw snapshots stay redacted, as the collection spec says.** URLs are redacted, and contact fields are stripped from response bodies before the compressed body is written, so snapshots, logs and errors never hold personal data.
- **Contact fields are written ONLY to a separate `pii` schema at parse time:**
  - Fields: contact name, phone, email, seller type (owner / broker / builder), and the GujRERA promoter contact as published.
  - Each record is linked to its listing or project by ID, with source and first/last-seen dates.
  - No other personal fields are kept.
- **Purpose (admin only):** de-duplicating listings and identifying the same seller across sources, data-quality checks, and, only if Nash approves (open question 3), inviting brokers and builders to advertise, subject to India's commercial-communication (DND) rules.
- **Access:** an admin role with 2FA only. The `published` schema and the public site can never read `pii`, which is enforced by database grants and tested. Every read is logged with who, when and why.
- **Retention:** records are purged automatically 180 days after the listing or project was last seen.
- **Deletion:** on request, erasure from `pii` within 30 days. Deletion is logged without keeping the deleted data.
- **Lead data** (visitor-submitted contacts) is a separate store under §12 and §16b.6, with its own consent, retention and erasure.

### 16d. Licence-required attribution (Codex note 2026-11-24, adopted as a constraint)
Any dataset taken from data.gov.in under the Government Open Data License (GODL) must carry the provider, source and licence attribution that the licence requires. Such datasets either:
- appear on a compact public **"Data credits"** page (open-licence datasets only; commercial blend inputs stay unnamed, per decision 3); or
- are excluded until Nash decides.

Default: the Data credits page, because it is a licence condition, not a disclosure of the blend. Every source's registry entry records its licence and whether attribution is required.

### 16e. Square Yards and Magicbricks via admin import, not crawling (Nash, 2026-11-24)
**Nash's decision:** we do NOT crawl Square Yards or Magicbricks. Nash arranges their data, and the backend admin gets an **import** for it. This resolves the earlier licence-gate question for these two sources.

**Admin import (spec):**
- Upload CSV, JSON or XLSX files.
- Choose the source family (Square Yards / Magicbricks / builder site / other) and the measure type.
- Each upload declares the "as of" date (or carries a date column); rows without a date can seed levels but never trends.
- Mapping screen: map file columns to our fields. Saved mappings per source are reused. The 2,167-row Drive file is the first test fixture.
- Validation before commit: unit conversion (sq.yd / sq.m / acre → sqft), dedupe (repeated listings), auction and outlier flags, locality matching to the master list (unmatched → review queue).
- Contact fields go to the `pii` schema only (§16c.2).
- Every import is a batch with its uploader, file hash, row counts and a one-click **rollback**.
- The per-source switch (§16a) applies to every source family.

**Duplicate guard: runs BEFORE anything is committed (Nash, 2026-11-24)**

Every import goes through a staging table. Nothing reaches the live tables until the guard has run and an admin has seen the report and pressed Commit.

1. **Same file again:** the SHA-256 of the file matches an earlier batch → the import is blocked, showing the date and batch of the earlier upload.
   - No rows are inserted, BUT if the re-export declares a later as-of date, it is recorded as a **re-observation**: `last_seen` and `as_of` are updated on every entity in that batch (Codex 2026-11-24), so repeat snapshots still count as "still listed on date X". A missing listing stays UNKNOWN; an unchanged re-export is evidence that it is still there.
2. **Exact duplicate rows inside the file:** identical after normalising (trimmed text, units converted to sqft, price in ₹) → collapsed to one row.
3. **Already in the database** (Codex correction 2026-11-24: the source listing ID identifies the ENTITY, not the observation):
   - **Same entity, unchanged observation** (same price, area, status and as-of date) → idempotent skip.
   - **Same entity, changed fields** (price, area, status) or a later as-of date → a **new dated version** linked to the same entity. History is kept, and the entity is still counted once for supply.
   - **Held for review only when contradictory:** for example, the same as-of date with a different price, or the type changing from flat to plot.
   - **An entity missing from a later import** is UNKNOWN, never "sold" or "removed".
   - Without a source listing ID, the entity key falls back to source, title, price, area and coordinates.
   - **Fixture:** listing X at ₹80 L on date 1 and at ₹75 L on date 2. Both versions survive, the price-change history shows −6.25%, and supply counts X once.
   - For series data, the same source, metric, area and period (for example NHB / Ahmedabad / Mar-2025) → skipped if the value is equal. If the value differs, the row is **held for review**, because it is a revision and never a silent overwrite.
4. **Near-duplicates and parse artefacts:** the same source, title, price and coordinates repeated with only one field varying → the whole cluster is quarantined as a suspected scraping artefact.
   - Real fixture from Nash's Drive sample: "5 BHK Villa for Sale in Jahangirpura" appears 111 times, all at ₹1.21 Cr with the same coordinates, but with 111 different areas and only 9 distinct URLs. Those are not 111 villas.
   - Separately, 22 rows share source, price, area and coordinates.
5. **The same property on different sources** (a matching type, BHK, area within 3%, price within 3%, locality or 100 m) → **linked, not deleted**.
   - The property counts **once** for supply and listing counts.
   - Each source family keeps its own price observation for the blend (§16f).
6. **Re-import of a corrected file:** the old batch is rolled back first (one click), then the new one is imported. Batches never stack.

**Pre-commit report:** rows in; exact duplicates collapsed; already present; revisions held; clusters quarantined; cross-source links; rows to insert. The admin can download each group as CSV.

**Tests:** one per rule, plus the Drive sample as a golden fixture with pinned expected counts. The 111-row villa cluster must be quarantined, and importing the same file twice must be blocked.

**Correction to §7.3:** that cluster was earlier described as "one listing ~115 times". Checked 2026-11-24, it is 111 rows sharing price and coordinates but with different areas: a likely parse artefact, handled by rule 4.

**Measures stay in separate layers** (Codex 2026-11-24; consistent with §7.7, now explicit). Only like-for-like **asking-price** inputs blend into one price figure. These stay as their own layers and charts, each with its own unit, and are never merged:
- asking ₹/sqft;
- registered-transaction index (RBI HPI);
- lender-valuation index (NHB RESIDEX);
- Jantri statutory rate;
- RERA supply.

**Imports and freshness** (Codex, adopted): a one-time historical import can seed levels and history when it carries dates. It can never support a "changed this week" or "growth this week" claim; that needs repeated dated inputs.

**OSM attribution** (licence condition, adopted): every map shows "© OpenStreetMap contributors" visibly, with a link to the ODbL. It is also listed on the Data credits page (§16d).

**RESOLVED by Nash, 2026-11-24 (re-affirmed decision 4, final):** collect from every available source (government, private, third-party, builder sites; Square Yards and Magicbricks via admin import). Use all of it internally, blended so that no published figure reflects any single source. The mechanism is §16f (a robust weighted mean across at least 3 origin families). Codex showed on 2026-11-24 that the 40% cap alone guarantees nothing: a median of 4,000 / 5,000 / 7,000 is exactly 5,000, which is one source's figure. The Codex proposal below is **declined** and is not a launch gate.

~~Codex proposal (declined):~~ keep imported Square Yards, Magicbricks and builder-site data tagged and UNPUBLISHED until its licence or use basis is reviewed. The design currently follows Nash's decision 4 (blend, risk accepted). The source tag and the per-source switch make either choice a one-flag change.

### 16f. Blend estimator (replaces "weighted median"; Codex maths correction 2026-11-24, adopted)
**Estimator:** a robust weighted mean across origin families, computed after each family is reduced to one figure per area.
- **Down-weighting:** Huber-style. A family far from the others (more than 2 × the robust spread) is down-weighted rather than allowed to set the result.
- **Weights:** freshness and sample size, capped at 40% per family.
- **Display:** the published figure is rounded to the display precision (₹/sqft to the nearest ₹50 for figures; ranges to the nearest ₹100). Rounding is presentation, not concealment. No random noise is ever added.

**Value clamp and disagreement gate** (Codex edge case 2026-11-24, adopted). The 40% weight cap alone fails: with weights 40/40/20, the values ₹4,000 / ₹4,200 / ₹30,000 give ₹9,280.

1. **Robust centre and scale:**
   - m = the median of the family values.
   - s = 1.4826 × MAD, floored at 1.4826 × 5% × m, so near-identical inputs never give a zero scale.
2. **Clamp (Huber) before weighting:** each family value is clipped to m ± 3s. Only then is the weighted mean taken.
3. **Disagreement gate, applied after the clamp:**
   - A family whose RAW value is more than 3s from m is an **outlier**.
   - Outliers are removed from the count of agreeing families. The display tier is chosen from the agreeing families only (3 or more → figure; 2 → range; 1 → "coming soon").
   - If the agreeing families still spread more than 25% (max/min > 1.25), the figure is downgraded to a range.
   - An area with any outlier carries an internal "insufficient consensus" flag, and the admin reviews that source.
4. **Required fixture test** (4,000 / 4,200 / 30,000 at 40/40/20):
   - m = 4,200; MAD = 200, so the floor applies and s ≈ 311; clamp bound ≈ 5,134.
   - The clamped mean (≈ 4,307) is computed and logged.
   - 30,000 is flagged as an outlier, leaving 2 agreeing families. The page shows the **range ₹4,000–4,200**, NOT a figure, and NEVER ₹9,280.
   - The test also asserts the flag is raised.

**What it actually guarantees** (and the "How we calculate" claims may say only this):
- Every published figure combines at least 3 origin families.
- No single family carries more than 40% of the weight.
- One outlying family cannot move the figure by more than its capped, down-weighted share.

**What it does NOT guarantee:** the figure can coincide with an input value. With differing inputs a weighted mean rarely equals any one of them, but that is not promised.

**Tests (required before Phase 2):**
1. A source joining or leaving moves the figure by no more than its weight share. Trend is computed within each source first (§16b.4).
2. One extreme outlier family is down-weighted.
3. Correlated families (one republishing another) are merged into one family by the origin-family table.
4. Rounding is deterministic.
5. A property test across random inputs records how often the output equals an input, reported only, not asserted.

### 16g. Source registry and import ledger (Nash, 2026-11-24)
The system keeps a permanent record of which sources delivered data and how, so each expansion to a new city or state knows whom to approach.

- **`source_registry`:** one row per source. It holds:
  - origin family and measure type;
  - the geographies it covers (states and cities, with tested / untested flags);
  - access route(s), with the last success and last failure (for example "Indian browser connection: works; VPS: 403");
  - licence and attribution notes, and the contact or owner for a data request;
  - the on/off switch (§16a).
- **`import_ledger`:** one row per import attempt. It holds:
  - batch ID, source, route, file hash, as-of period and geography delivered;
  - rows in / inserted / versioned / quarantined (from the §16e guard);
  - outcome (success / partial / failed + reason), operator and timestamp.
  Failed attempts are kept, so a dead route is not retried blindly.
- **Admin "Expansion view":** pick a state or city to see every source that covers it, its status, the last successful route, and the gaps against the checklist (NHB, RBI, state RERA, statutory rate, IGR, portals, reports).
- **Until the app exists**, `docs/sources/SOURCE_LEDGER.md` is the ledger and is updated in the same session as every import. It is migrated into these tables at Phase 1.

## 17. Left to the builder
Chart library, email provider, the exact outlier constant, slot pixel sizes within the grid, ISR timings, and the confidence score formula (must be documented and tested).

## 18. Open for Nash
1. **Fingerprint in the lead email:** keep it internal (proposed), or send it to the advertiser?
2. **Where the public site is hosted:** ucrscraper (shared with the UCR Lead Engine, US), an India VPS (lower latency for Indian visitors), or Cloudflare.
3. **Domain name** for Realty Atlas.
4. **Traffic threshold** that opens Ads Manager selling, and introductory pricing.
5. **Brand:** standalone, or linked to another of Nash's brands.

## 19. Superseded rules (from the 2026-11-19 spec and PROJECT_PLAN_v2)
- "Every published number shows source, date, sample size and coverage" → replaced by decision 3 (provenance internal; the public sees confidence-driven display).
- "Never blend asking / Jantri / NHB / RERA into one number" → softened: market-price inputs are blended; Jantri, the NHB index and RERA supply stay as separate measures.
- "No listing, owner or contact detail is ever stored" → replaced by decision 9: stored, admin-only, never public. Lead contact data is stored by design.
- Unchanged: no forecast without a backtest, no invented numbers, a missing listing is UNKNOWN (not "sold"), and isolation from the UCR Lead Engine.
