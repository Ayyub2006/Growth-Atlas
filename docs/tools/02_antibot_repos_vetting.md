# Anti-bot / anti-scraping bypass repos: security and risk vetting

Date: 2026-11-20. Scope: READ-ONLY desk review. Nothing was installed or executed. No tool was tested against any website.
Method: `gh api` metadata (repos, users, releases, contributors, issues), source tarballs of the repos extracted into an isolated scratch dir and
only grepped (never run), README review. Binary release assets were listed, not downloaded.

Limits of this review (mark UNVERIFIED where relevant): static grep is not a full audit; no dependency-tree CVE scan was run; star-growth history could
not be pulled (stargazer timestamps endpoint returned 404 for the sampled repo), so star-spike analysis is UNVERIFIED; WebSearch/WebFetch were not needed
because first-party data answered most questions; claims about third-party anti-bot vendors' current detection rates come only from maintainers' own
READMEs/issues, which is the brief, and are inherently self-reported.

## 0. Bottom line

- None of the mainstream OSS repos below showed telemetry, phone-home, remote-code-fetch or obfuscated code in the source grep. Trust is mostly good for the
  established ones. The real risks are (a) legal/ToS exposure, (b) arms-race durability, (c) supply chain at install time (browser binaries, PyPI/npm
  packages built separately from the repo), and (d) fake/SEO-spam repos that dominate GitHub search for "cloudflare bypass".
- Search for "cloudflare bypass scraper" on GitHub returns mostly 0-4 star SEO-spam repos (README is a ScraperAPI affiliate advert, or the repo has empty
  0-byte source files). Treat any such repo as hostile/worthless. Examples seen: tegaxi4/, hrjwlq584/, Hardik-Joshi123/cloudflare-bypass-scraper.
- Durability of every bypass technique is poor: maintainers' own trackers show detections, broken releases and unsolved captchas. Do not build a
  business-critical pipeline on bypass.

## 1. Per-repo table

Scores: 1 = do not use, 5 = high trust. Stars/forks/pushed as of 2026-11-20. "Genuinely OSS?" = source present, release artifacts reproducible from repo.

| # | Repo | Category | Stars/Forks | Last push | Licence | Maintainer (acct age) | Trust |
|---|------|----------|------------|-----------|---------|------------------------|-------|
| 1 | D4Vinci/Scrapling | scraping framework + stealth fetchers + CF solver + MCP | 104,625 / 10,945 | 2026-11-17 | BSD-3 | D4Vinci, solo (2016, 4.2k followers; 1,713 of commits) | 3 |
| 2 | daijro/camoufox | anti-detect Firefox build | 13,503 / 1,156 | 2026-11-19 | MPL-2.0 | daijro (2020) + JWriter20, heydryft | 4 |
| 3 | lexiforest/curl_cffi | TLS/HTTP2 impersonation (libcurl binding) | 6,905 / 581 | 2026-11-20 | MIT | lexiforest (2018) + perkfly | 5 |
| 4 | bogdanfinn/tls-client | TLS impersonation (Go, shared libs) | 1,948 / 314 | 2026-11-18 | BSD-3 | bogdanfinn (2016), solo | 4 |
| 5 | Danny-Dasilva/CycleTLS | TLS impersonation (Go + Node) | 1,535 / 220 | 2026-11-18 | GPL-3.0 | Danny-Dasilva (2017) | 3 (not source-audited) |
| 6 | ultrafunkamsterdam/nodriver | undetected CDP browser driver | 4,950 / 445 | 2026-10-26 | AGPL-3.0 | ultrafunkamsterdam (2016), solo | 4 |
| 7 | ultrafunkamsterdam/undetected-chromedriver | patched chromedriver (legacy) | 12,910 / 1,345 | 2025-07-05 | GPL-3.0 | same | 3 (stale) |
| 8 | Kaliiiiiiiiii-Vinyzu/patchright | patched Playwright | 5,222 / 251 | 2026-11-13 | Apache-2.0 | org created 2023-10, Vinyzu + Kaliiiiiiiiii; sponsor Scrappey | 3 |
| 9 | rebrowser/rebrowser-patches | patches for puppeteer/playwright | 1,468 / 86 | 2026-11-02 | MIT | org (2022); commercial service behind it | 3 |
| 10 | berstend/puppeteer-extra (stealth plugin) | JS stealth plugin | 7,423 / 780 | 2024-07-18 | MIT | berstend (2012) | 3 (abandoned, UNVERIFIED code review) |
| 11 | AtuboDad/playwright_stealth | Python stealth port | 992 / 95 | 2024-07-29 | MIT | AtuboDad | 2 (stale) |
| 12 | FlareSolverr/FlareSolverr | Cloudflare challenge proxy server | 16,274 / 1,304 | 2026-10-24 | MIT | org; ngosang (241), ilike2burnthing (121) | 4 |
| 13 | ThePhaseless/Byparr | FlareSolverr alternative (FastAPI) | 2,115 / 115 | 2026-11-19 | GPL-3.0 | ThePhaseless (2017), solo + renovate bot | 3 |
| 14 | VeNoMouS/cloudscraper | requests-based CF JS-challenge solver | 6,824 / 637 | 2025-06-10 | MIT | VeNoMouS (2011) | 2 (stale, obsolete vs modern CF) |
| 15 | 2captcha/2captcha-python | captcha-solving API client (exists; human/AI solving service) | 814 / 143 | 2026-10-20 | MIT | vendor org | 4 as code, but it is a paid service for defeating captchas: see legal |
| 16 | t0ken-ai/AgentSearch | AI-agent search/scrape advertising bypass | 2 / 0 | 2026-08-13 | MIT (claimed) | org created 2026-02-14, 0 followers | 1 (prior machine review rejected; see below) |
| 17 | ScrapeGraphAI/Scrapegraph-ai | LLM scraping library (not a bypass tool) | 32,872 / 3,356 | 2026-10-06 | MIT | org (2024) | 4, but upsells hosted API |

Notes: #5, #10, #11, #14, #15 were reviewed on metadata only (no source tarball). Scores for those are lower-confidence (UNVERIFIED code).
Note on 104k stars for Scrapling: very high for a 2024-10 repo. Star-history/spike analysis could not be completed (UNVERIFIED). Substance is real
(680 files, tests, CI, docs in 10 languages, 352 watchers) but see sponsor/promo signal below. Treat the number as not a trust proxy.

## 2. Findings per repo (source grep: telemetry, exec/eval, hardcoded domains, binaries)

Grepped for posthog/sentry/mixpanel/amplitude/analytics/telemetry, eval/exec/os.system/subprocess/child_process, curl|sh, and non-docs URLs.

1. **Scrapling** - No telemetry in runtime code (hits for "amplitude"/"google-analytics" are entries in an ad-domain blocklist, `engines/toolbelt/ad_domains.py`).
   One committed binary: `agent-skill/Scrapling-Skill.zip` (opaque; do not unpack blindly). Deps small (lxml, cssselect, orjson, tld, w3lib). Browser/CF
   engines pull Playwright/patchright/browserforge extras. Red flags are commercial not technical: README carries many paid proxy/solver banners (DataImpulse,
   NodeMaven, Evomi "auto CAPTCHA solving and anti-bot bypass", TikHub, Byteful, HyperSolutions), utm-tagged. Hype ("BEST web scraping framework", Discord/X
   push) and a solo maintainer carrying 90%+ of commits. Disclaimer: "educational and research purposes only ... comply with local and international
   scraping and privacy laws". Has a published MCP server (`server.json`): an MCP/agent surface raises prompt-injection exposure when run by an agent.
2. **Camoufox** - Telemetry is disabled in the Firefox config (`camoufox.cfg`, good). Python client uses `requests` to fetch release metadata/builds from
   GitHub; `subprocess.Popen` only to launch the browser. One non-GitHub host appears: `sundial.daijro.dev` in `ci/` scripts only (CI test harness, not
   shipped client path; UNVERIFIED what it does). Release assets are 6 platform zips built by in-repo CI (`ci/` dir exists); builds are not independently
   reproduced (UNVERIFIED). Large opaque browser binary is the main supply-chain surface. Pins Playwright `<1.63` (tight coupling). No ToS disclaimer found in README grep.
3. **curl_cffi** - Cleanest profile. Two runtime deps (cffi, certifi). Wheels are built by CI, only `subprocess` in build scripts. No telemetry. Bundles the
   curl-impersonate fork (native code). Impersonation by design; no captcha solving. Maintainer also sells a related commercial "impersonate.pro" service
   (URL `peet.impersonate.pro` seen in tests): soft upsell, not intrusive.
4. **tls-client** - Source clean. Distributes prebuilt `.so/.dll/.dylib` shared libraries as release assets (opaque native binaries loaded by Python/Node
   wrappers) built from Go source in repo; you must trust the release pipeline or build yourself. Example code contains two `pipedream.net` request-bin URLs
   (examples only, harmless but note that they would send your test traffic to a third-party endpoint if run). Wrappers loading prebuilt DLLs are the main
   supply-chain risk category here.
5. **CycleTLS** - GPL-3.0, Go + Node, similar shared-binary model. Metadata only (UNVERIFIED code).
6. **nodriver** - 10k lines mostly generated CDP bindings. No telemetry, no network calls beyond the browser it drives. Docs mention nowsecure.nl only.
   AGPL-3.0: copyleft that matters if you expose it as a network service. Open issues are about Chrome 156 CDP breakage (breaks with every Chrome release).
7. **undetected-chromedriver** - Small (15 files). `patcher.py` uses `urlopen` to download chromedriver from Google's storage and then **binary-patches
   the downloaded executable at runtime** (by design). Untouched since 2025-07; 1,142 open issues. README admits "still unsupported" in places and has
   long stale changelog. Superseded by nodriver. Vendored copy inside FlareSolverr.
8. **patchright** - Source here is a patch set on top of Playwright (69 files). No telemetry found. README is half advertising: "Sponsored by Scrappey" with
   curl example for a paid scraping API, and mentions "Clearcote", their proprietary patched Chromium (closed). CI issues: "Release Failed: v1.65.0/v1.65.1 - Tests
   Failed" open now. Disclaimer present: educational only, users solely liable for legal violations. Org account is only 3 years old.
9. **rebrowser-patches** - Patch scripts for Playwright/Puppeteer (patcher.js shells out to `patch`). No telemetry in repo. Operated by a company that sells
   a commercial detection-bypass/testing service (UNVERIFIED commercial detail). 0 open issues = low community feedback rather than perfection.
10-11. **puppeteer-extra-stealth / playwright_stealth** - stale since mid-2024; evasions are old and known to detectors. Metadata only.
12. **FlareSolverr** - Real code, long-lived org, 4 repos, release tarballs `flaresolverr_linux_x64.tar.gz` / windows zip are **PyInstaller bundles** (opaque binaries
    that embed a vendored undetected_chromedriver and Chromium downloader). Source has no telemetry; `build_package.py` calls PyInstaller. Test list references torrent
    sites. README says verbatim: "At this time none of the captcha solvers work." Open issues ask for hCaptcha/Vercel bypass. Runs an unauthenticated local HTTP
    server (bottle) that drives a browser to any URL you send it: never expose it beyond localhost.
13. **Byparr** - FastAPI + a browser driver, no telemetry/exec found, renovate bot pins deps (good hygiene). README: "does not guarantee ... any challenge will be bypassed".
    Solo maintainer. Tests/targets reference torrent trackers (1337x, YGG).
14. **cloudscraper** - Last push 2025-06; its approach (solving CF JS challenges without a browser) targets old Cloudflare versions. Metadata only.
15. **2captcha-python** - Existence note only: legit-looking vendor SDKs for paid captcha-solving services (2captcha, Anti-Captcha, CapSolver, 9kw; FlareSolverr
    issues ask to integrate several). Sends the page's captcha data to a third party and pays for human/AI solving. Highest legal-intent signal of all: it exists specifically to defeat an access control.
16. **AgentSearch** - (cf. prior local rejection: closed-source phone-home binary). Repo today: 2 stars, 0 forks, org 9 months old with 0 followers, but ships
    10 translated READMEs, `SKILL.md`, `LEGAL.md`, `IMPROVEMENT_BACKLOG.md` (thin repo with heavy promo scaffolding = classic fake-hype pattern). Not re-audited in this pass beyond metadata; stay with the earlier rejection.
17. **Scrapegraph-ai** - Not a bypass tool; included as the "AI-agent scraping" comparator. Sends page content to LLM providers by design (data egress) and upsells a hosted API.

## 3. Cross-cutting red flags and popularity-vs-substance

- Promo density: Scrapling and patchright READMEs are partly ad space for proxy/solver vendors (affiliate/utm links). Not malicious, but the maintainers have
  commercial incentives to overstate bypass capability.
- Self-description: nodriver and undetected-chromedriver descriptions claim "passes ALL bot mitigation systems" / bypass Cloudflare, Imperva, hCaptcha. Their own
  issue trackers show this is not true today (see section 4).
- Solo-maintainer bus factor: Scrapling, nodriver, uc, tls-client, Byparr.
- Binary blobs that are the real attack surface: Camoufox browser zips, tls-client shared libs, FlareSolverr PyInstaller bundles, uc runtime-patched
  chromedriver, Scrapling-Skill.zip. If used at all: pin versions, install from PyPI/npm with hashes, run in a throwaway container with no secrets and no
  access to your LAN, outbound-allowlist egress.
- Sibling/typosquat risk: names like "undetected-chromedriver", "playwright-stealth", "cloudscraper" have many lookalike PyPI/npm packages. Verify
  the exact package name and publisher before any install (UNVERIFIED which lookalikes currently exist).
- Search-result spam: first-page GitHub results for "cloudflare bypass" are SEO/affiliate or empty repos; some such repos in the wild are malware lures. Never run "bypass" releases or .exe/.zip downloads from unknown repos.

## 4. Does the technique work against modern protections? (from maintainers' own trackers)

Cloudflare / Akamai / PerimeterX (HUMAN) / Imperva / DataDome all combine TLS+HTTP2 fingerprint, JS/browser fingerprint, IP reputation and behaviour scoring.
Only the first two are addressed by these tools. IP reputation (datacenter IPs) and behaviour/volume are not solved by any repo, hence the proxy-vendor sponsorships.

| Category | Evidence in maintainers' own docs/issues | Verdict |
|----------|-----------------------------------------|---------|
| Stealth drivers (nodriver, uc, patchright, rebrowser, camoufox, stealth plugins) | Camoufox open issues: "Akamai Bot Manager on fedex.com tracking detecting camoufox", "getting detected after change from browserforge to fpgen". nodriver open issue: CDP breaks on Chrome 156. Patchright: failed releases. Patchright README concedes InitScripts are timing-detectable and console API is disabled. uc untouched since 2025-07, 1,142 open issues. | Intermittent. Works on weaker Cloudflare/low-tier sites, fails or flips on Akamai/PerimeterX/DataDome, needs residential IP. Re-breaks every Chrome/Firefox/Playwright minor release. |
| TLS/HTTP fingerprint clients (curl_cffi, tls-client, CycleTLS) | Solve only the network-layer fingerprint. No JS execution; Turnstile/JS challenges, sensor-data (Akamai/PerimeterX) cookies and behaviour checks remain. Profiles must be updated per browser release. | Durable only against fingerprint-only checks; useless against JS-challenge walls. Most honest and maintained of the lot. |
| Cloudflare solvers (FlareSolverr, Byparr, cloudscraper) | FlareSolverr README: "none of the captcha solvers work"; open issues for hCaptcha, Vercel challenge. Byparr README: "does not guarantee ... any challenge will be bypassed" and likely needs valid network/IP reputation. cloudscraper stale since 2025-06. | Weakest durability. Expect periodic outages after each Cloudflare update; cloudscraper effectively obsolete. |
| Proxy rotation / scraping-API wrappers | Not code that bypasses anything; rents residential IPs and a vendor's browser farm (Scrappey, Evomi, ScraperAPI, etc.). | Works by outsourcing the arms race; per-request cost, vendor sees all traffic, and ToS/legal and ethically-sourced-IP risk (residential proxy networks of unclear consent) transfer to you. |
| Captcha-solving integrations | 2captcha etc. exist; FlareSolverr open issues show integrations rot. | Exists, paid, flagged as active circumvention. Not recommended. |
| AI-agent scrapers advertising bypass | AgentSearch: thin repo, no track record. Scrapegraph-ai: not a bypass. | Hype-heavy; treat claims as marketing. |

Arms-race durability verdict: POOR across the board. Detection vendors ship updates continuously, free tools lag by days to months, individual maintainers
burn out (uc, puppeteer-extra, cloudscraper stalled), and each tool's own tracker shows breakage. Success rates are not published; any figure you see
in a README is UNVERIFIED. Expect permanent maintenance overhead and silent data gaps.

## 5. Legal / ToS stance (summary, not legal advice)

- Maintainer disclaimers (Scrapling, patchright) push all liability to the user ("educational only", "comply with local and international laws"). Others state nothing.
- Circumventing a technical access control (Cloudflare/Akamai challenge, captcha) against the site operator's wishes can breach the site's ToS and, depending on
  jurisdiction, computer-misuse law (India: IT Act 2000 s.43/66; UAE: Federal Decree-Law on cybercrime; US: CFAA/contract claims). Personal data scraped (names,
  phones, owner details from realty/RERA portals) engages India's DPDP Act 2023 and, for any EU/UAE data subjects, GDPR/PDPL. Anti-bot circumvention is typically
  viewed worse than ordinary polite crawling because intent to evade is documented in your own tooling.
- Operationally: IP bans, account bans, takedown/cease-and-desist letters, and reputational risk for the user's brands. Get proper legal advice before any
  bypass-based collection for Gujarat portals.

## 6. Lawful alternatives that avoid the arms race (recommended order)

1. **Official APIs / open data**: Gujarat RERA (GujRERA) portal public registers and project listings, e-Dharti/Anyror land record services, state open-data portal
   (data.gujarat.gov.in), data.gov.in; documented APIs have rate limits and stable schemas.
2. **Licensed data feeds / partnerships**: commercial realty data vendors, listing-portal partner/feed programs (99acres, Magicbricks, Housing.com, PropTiger
   partner feeds), brokerage or developer data-sharing agreements. Cost is predictable and legally clean.
3. **Written permission**: email the portal operator / GujRERA authority asking for a bulk export, an API key or an allowlisted crawler identity. Keep the written
   response on file; often granted for research or non-competing use.
4. **RSS, sitemaps, robots.txt-permitted endpoints, public bulk downloads**: use declared `sitemap.xml`, feeds, "download CSV" buttons, with a descriptive User-Agent,
   conservative rate and obey robots.txt. No evasion needed.
5. **User's own logged-in browser at low volume**: manual or assisted browsing in the user's own session (e.g. browser extension that saves pages the user is
   viewing, a human-paced export), within the portal's ToS. Not a bot farm; stay at human volume.
6. **Change the source**: government gazette/notification PDFs, court/cause lists, newspaper public notices, municipal tender sites often have lighter protection and clearer public-data status.

Recommendation for gujarat-realty: do not adopt any bypass tool as a dependency. If a technique is ever pursued, scope it to a legal review first, keep it in a
disposable container with no credentials, rate-limit hard, and design the pipeline so a broken scraper degrades gracefully (freshness guard + alert, same pattern as
the dubai tracker announcement-stall lesson).

## 7. Open items / UNVERIFIED

- Star-growth history (spikes) for all repos: UNVERIFIED (endpoint unavailable).
- Source-level review of CycleTLS, cloudscraper, puppeteer-extra, playwright_stealth, 2captcha-python, AgentSearch (this pass), rebrowser company details: UNVERIFIED.
- Reproducibility of released binaries (Camoufox zips, tls-client libs, FlareSolverr bundles) vs repo source: UNVERIFIED.
- `sundial.daijro.dev` purpose, contents of `Scrapling-Skill.zip`: UNVERIFIED (not opened).
- Dependency CVE scan not done.
- Any lookalike/typosquatted package names on PyPI/npm: UNVERIFIED.
- Scratch source copies live in the session scratchpad only (grepped, never executed); delete when done.
