# Gujarat Realty Atlas: decisions log

Source of truth for decisions made by Nash. Newest last. Plan: PROJECT_PLAN.md (not yet on this Mac).

## 2026-11-19: build location
Build the full project locally on this Mac (Indian residential connection, GujRERA reachable from here).

## 2026-11-19: developer names (plan decision 5)
Developer names MAY be shown publicly, to start with.

## 2026-11-19: collect everything, control from backend
- Collector stores the FULL raw record for every project.
- A backend config page controls which fields the public side shows.
- Changing visibility never requires a re-scrape.

## 2026-11-19: personal data is admin-only (HARD RULE)
- Backend holds everything, including personal data.
- Only an authenticated admin can see it.
- NO public visibility of personal data, ever. This is not a toggle:
  the public API must have no code path that can return a personal-data field,
  whatever the config says.
- Developer names stay governed by the toggle above (public allowed, can be hidden).

## Implementation consequences
- Field registry tags each field: `public_allowed` (toggleable) or `admin_only` (locked).
- Public API reads from a separate allow-listed view, not from the raw table.
- Tests first: a failing test proves an `admin_only` field can never reach the public API.
- Admin UI binds to localhost and requires login.
- Raw personal data at rest: encrypted disk or DB-level encryption; no personal data in logs.

## Open
- Which fields count as "personal" (names of individuals, phone, email, address of individuals, PAN/Aadhaar-like IDs): confirm against the plan's candidate data points.
- Developer/promoter name where the promoter is an individual (not a company): treat as personal, admin-only by default.

## 2026-11-20: Redlib mirror access extended to Gujarat Realty Atlas (Nash)
- Nash approved using public Redlib-style Reddit mirrors for this project too (same call as dubai-distress-tracker, 2026-08-21).
- Scope: Reddit public posts/comments as a DEMAND signal only (Gujarat city/area discussion). Aggregates only on the public side, no usernames stored.
- Reddit's own robots.txt disallows all crawlers; this is a deliberate informed override by Nash. Official Reddit Data API stays the preferred path when credentials exist; mirror is fallback.
- Mirror instances rotate and die: keep an ordered list in config, low volume, delay between requests.
- Does NOT extend to any other source or to bot-protected portals.

## 2026-11-20: tool selection first, build later
- No engine code until the data-collection tool is chosen. Research output goes to docs/tools/.
- Scope of evaluation: crawling frameworks, extraction tools and lightweight browsers, benchmarked on Tier A sources (SOURCE_LIST.md) and a local test server.
- Anti-bot "bypass" repos are researched and security-vetted (licence, maintainers, closed binaries, telemetry) only. Claude does not test or configure anything to defeat bot protection or captchas on sites that block automation.

## 2026-11-26: robots.txt policy (owner decision, Nash)
- Nash directed that robots.txt no longer blocks collection: the data is in-house, shown only in the private admin panel, used as anonymous numbers to blend with our own data, never shared or named.
- Implemented as a per-source `ignore_robots: true`, which requires that source's decision file (so each use is still recorded). The default stays "obey robots.txt".
- Unchanged by this policy: no captcha or bot-protection bypass (a block page stops the source and is reported), per-host rate limits, personal data never stored or exposed, and sources whose terms forbid storing data need written consent.
- Housing.com: its servers return a "Security Alert" block (HTTP 406) to our client for every URL including robots.txt. That is bot protection, not robots.txt, so Housing.com stays uncollected unless it is reachable normally or by a lawful data feed or licence.

## 2026-11-26: network routing (owner decision, Nash)
- Every non-government Indian source (`network: vpn` in its source config) is fetched only through the US-exit VPN proxy (gluetun, Privado, OpenVPN, SERVER_COUNTRIES=USA, HTTP proxy on 127.0.0.1:8888). Government sources (GujRERA, Jantri, AUDA) stay on the Mac's Indian connection.
- Fail closed: a vpn source with no proxy configured, a dead proxy or a non-US exit is never fetched directly; the run stops with `vpn_down` / `vpn_unavailable`.
- Credentials (OPENVPN_USER, OPENVPN_PASSWORD) live only in engine/.env (not committed); start with `make vpn-up`. The VPN does not change the rule against bypassing bot protection.

## 2026-11-26: exception for geo-blocked sites, browser rendering (owner decision, Nash)
- Step 2 of Nash's plan: where the US VPN exit is blocked (HTTP 403) but the site serves normally from India, a source may use `network: direct` (the Mac's Indian IP). Only IndiaProperty uses this; CommonFloor is skipped (about 5 listings). All other non-government sources stay on the VPN.
- JavaScript-only sites are rendered in headless Chromium (`render: browser`, Playwright) with the engine's honest user agent: no stealth, no fingerprint spoofing, no challenge solving. A block or challenge page stops the source.
- Evaluated and dropped: 1acre (map app, seller phone model, no list pages), NoBroker (no Gujarat listings), Quikr/PropertyWala (no prices on pages).

## 2026-11-26: browser rendering threat model (residual risk)
- Enforced in the browser gate: source-host allow-list for the main page and every redirect hop (redirects are handed to the fetcher), non-global/internal addresses blocked for subresources (fail closed, legacy IPv4 forms, NAT64/6to4 unwrapped), DNS resolution checked before each new host with a 30 s verdict window, WebSockets and service workers off, images/media/fonts never loaded.
- Residual risk: a DNS rebind inside the 30 s window (Chromium resolves the name itself). Only IndiaProperty uses a direct (non-VPN) browser; VPN sources cannot reach local networks through the tunnel. Full pinning would need an egress proxy that connects to the checked IP.

## 2026-11-26: reference-data track (owner instruction: cover the audited source list one by one)
- Original files (PDF, HTML, ZIP, shapefile parts) are downloaded one at a time with `fetch-doc`: government hosts direct from the Indian IP, everything else through the US VPN, honest user agent, 5 s pacing. Files are stored by SHA-256 under engine/documents/ (not committed) and recorded in the `document` table.
- A block, challenge or CAPTCHA page, or an HTML page where a file was expected, is refused and never stored (RBI's file host serves a human-verification page: blocked, left alone).
- Extracted tables and text go to engine/extracts/<source>/ as CSV (or GeoJSON) with a .meta.json naming the source document hash, URL, method and validation problems. Licence/attribution is carried in the note (DataMeet CC BY 4.0).
- Sources and their status are tracked in docs/SOURCE_COVERAGE_AUDIT.md.

## 2026-11-26: Housing.com on the Indian IP
The US VPN trial was blocked (challenge). Nash approved the Indian IP with the headless browser for housing.com only (decision file docs/access_decisions/housing-2026-11-26.md), as already done for IndiaProperty. Any challenge page stops the source.
