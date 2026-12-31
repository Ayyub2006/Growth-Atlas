# 01 - Crawling frameworks survey (Gujarat realty data engine)

Date: 2026-11-20. Method: `gh api` repo/release metadata (verified), README greps (verified where stated), memory knowledge elsewhere.
Legend: VERIFIED = read from GitHub API/README today. UNVERIFIED = from prior knowledge; GitHub API rate limit (5000/hr) was hit mid-survey so source-level telemetry greps could NOT be completed.

## 1. Metadata (verified via gh api, 2026-11-20)

| Candidate | Repo | Stars | Last push | Latest release | Licence | Lang | Maintainer |
|---|---|---|---|---|---|---|---|
| Scrapy | scrapy/scrapy | 65.5k | 2026-11-19 | 2.20.0 (11-06) | BSD-3 | Python | Org (Zyte-backed) |
| scrapy-playwright | scrapy-plugins/scrapy-playwright | 1.5k | 2026-11-02 | 0.0.48 (07-10) | BSD-3 | Python | Org (scrapy-plugins) |
| Crawlee JS | apify/crawlee | 26.5k | 2026-11-20 | 3.18.2 (09-29) | Apache-2.0 | TS | Company (Apify) |
| Crawlee Python | apify/crawlee-python | 9.7k | 2026-11-20 | 1.11.2 (11-10) | Apache-2.0 | Python | Company (Apify) |
| Crawl4AI | unclecode/crawl4ai | 87.6k | 2026-11-20 | 0.9.6 (11-20) | Apache-2.0 | Python | Individual-led (still pre-1.0) |
| Firecrawl | firecrawl/firecrawl | 205k | 2026-11-20 | 2.11.0 (06-19) | AGPL-3.0 | TS | Company (Mendable) |
| Colly | gocolly/colly | 25.6k | 2026-10-16 | 2.2.0 (2025-03) | Apache-2.0 | Go | Community org; slow releases |
| Katana | projectdiscovery/katana | 17.9k | 2026-11-19 | 1.8.0 (10-05) | MIT | Go | Company (ProjectDiscovery), security-recon tool |
| Playwright | microsoft/playwright | 100.7k | 2026-11-20 | 1.65.1 (11-13) | Apache-2.0 | TS (py/go/java bindings) | Company (Microsoft) |
| Lightpanda | lightpanda-io/browser | 42.3k | 2026-11-20 | 1.0.5 (11-20) | AGPL-3.0 | Zig | Company |
| Browserless | browserless/browserless | 14.0k | 2026-11-20 | 2.64.2 | NOASSERTION (SSPL / commercial dual) | TS | Company |
| Browsertrix-crawler | webrecorder/browsertrix-crawler | 1.2k | 2026-11-19 | 1.15.4 (11-11) | AGPL-3.0 | TS | Org (Webrecorder, non-profit-ish) |
| Heritrix3 | internetarchive/heritrix3 | 3.4k | 2026-11-20 | 3.19.0 | Apache-2.0-style (API says NOASSERTION) | Java | Internet Archive |
| ArchiveBox | ArchiveBox/ArchiveBox | 29.1k | 2026-11-20 | 0.9.77 | MIT | Python | Org/individual-led |
| Scrapling | D4Vinci/Scrapling | 104.6k | 2026-11-17 | not checked | BSD-3 | Python | Individual |
| trafilatura | adbar/trafilatura | 7.2k | 2026-11-20 | 2.3.1 (10-06) | Apache-2.0 | Python | Individual (academic-backed) |
| mozilla/readability | mozilla/readability | 11.6k | 2026-08-04 | no GH releases (npm) | Apache-2.0 | JS | Org (Mozilla) |
| Apache Tika | apache/tika | 4.2k | 2026-11-20 | no GH releases (ASF dist) | Apache-2.0 | Java | ASF |
| pdfplumber | jsvine/pdfplumber | 10.9k | 2026-10-15 | 0.11.10 (06-15) | MIT | Python | Individual |
| PyMuPDF | pymupdf/PyMuPDF | 11.2k | 2026-11-20 | 2.1 (11-02) | AGPL-3.0 (or Artifex commercial) | Python/C | Company (Artifex) |
| docling | docling-project/docling | 70.8k | 2026-11-20 | 2.151.1 (11-19) | MIT | Python | Org (IBM Research -> LF AI) |
| marker | datalab-to/marker | 41.0k | 2026-11-20 | not checked | Apache-2.0 code (model weights have separate licence - UNVERIFIED) | Python | Company |
| httpx | encode/httpx | 15.8k | 2026-11-16 | 0.28.1 (2024-12!) | BSD-3 | Python | Org; release cadence stalled |
| aiohttp | aio-libs/aiohttp | 16.6k | 2026-11-20 | 3.14.5 (10-11) | Apache-2.0 | Python | Community org |

Issue trend: open-issue counts are modest relative to size (Scrapy 170, Crawlee 149/86, Playwright 54, Katana 23, Browserless 10, Crawl4AI 341, Firecrawl 883, docling 1056). Counts only, no time-series checked -> trend UNVERIFIED. Firecrawl and docling have the heaviest backlogs.

## 2. Feature matrix (politeness / resume / JS / PDF / proxy / storage)

| Candidate | robots.txt | Per-domain rate/concurrency, backoff | Persistent queue / resume | JS render | PDF | Proxy/session | Storage/snapshot | Mac ARM |
|---|---|---|---|---|---|---|---|---|
| Scrapy | Yes, `ROBOTSTXT_OBEY` (default in new projects) | `DOWNLOAD_DELAY`, `CONCURRENT_REQUESTS_PER_DOMAIN`, AutoThrottle, RetryMiddleware, HttpCache | Yes: `JOBDIR` pauses/resumes (disk queue + dupefilter); scrapy-redis for distributed | Via scrapy-playwright (Playwright handler) | Downloads bytes only; extract separately | Proxy middleware, cookies jar; Zyte API optional | Feeds, item pipelines, HTTP cache | Yes |
| scrapy-playwright | inherits Scrapy | inherits; browser contexts add memory cost | inherits JOBDIR (browser state not resumable) | Yes (Chromium/Firefox/WebKit) | n/a | per-context proxy | n/a | Yes |
| Crawlee JS | Yes (opt-in helper) UNVERIFIED default | maxRequestsPerMinute, maxConcurrency, autoscaled pool, retries | Yes: RequestQueue persisted to ./storage, resumable | Playwright/Puppeteer crawlers | n/a (download only) | SessionPool, ProxyConfiguration | Dataset/KVS on disk | Yes |
| Crawlee Python | Yes: `respect_robots_txt_file` option (verified in source) | `ConcurrencySettings` (max_tasks_per_minute etc., verified import), retries | Yes: persisted request queue in ./storage (README-level, UNVERIFIED in detail) | Playwright/Camoufox crawler, plus BeautifulSoup/Parsel/HTTP crawlers | n/a | SessionPool, proxies | Dataset/KVStore | Yes |
| Crawl4AI | Optional `check_robots_txt` flag, DEFAULT FALSE (verified) | Rate limiter/dispatcher exists; per-domain strictness UNVERIFIED | Deep crawl `resume_state` crash recovery (README verified); not a general dedupe queue | Yes (Playwright, built in) | Has PDF scraping strategy (UNVERIFIED quality) | Proxy + session support | Markdown output, cache | Yes |
| Firecrawl (self-host) | Respects robots by default (UNVERIFIED) | Queue-based (Redis + workers); self-host lacks cloud "fire-engine" anti-bot | Redis/BullMQ jobs; heavy stack | Yes (Playwright service) | Yes, PDF parse | proxy env | Markdown/JSON API | Docker, heavy |
| Colly | Yes (opt via `RobotsTxt` handling) | `LimitRule` per-domain delay/parallelism | No built-in persistent queue (storage interface; Redis/SQLite 3rd-party) | No (chromedp externally) | No | Proxy switcher, cookie jar | Storage interface | Yes (static binary) |
| Katana | scope/robots-aware crawling flags | rate-limit flags | Resume file support (`-resume`) UNVERIFIED | Headless mode | No | proxy flag | stdout/JSONL | Yes |
| Playwright | n/a (library) | n/a | n/a | Best-in-class | PDF print only; viewer downloads bytes | proxy/context per session | HAR, trace, screenshots, storageState | Yes |
| Lightpanda | n/a | n/a | n/a | Partial Web API coverage, CDP subset (UNVERIFIED compat) | no | - | - | macOS ARM builds exist (UNVERIFIED) |
| Browserless | n/a | session limits | n/a | Hosted/self-host Chrome | no | - | - | Docker |
| Browsertrix-crawler | Yes (configurable) | scope, delay, workers | Yes: crawl state + resume via Redis/save-state | Yes (Chromium) | Captures PDFs into WARC | proxy | WARC/WACZ snapshots | Docker (ARM image UNVERIFIED) |
| Heritrix3 | Yes | politeness policies (delay factor) | Yes (BDB frontier, checkpoints) | No | captured as bytes | - | WARC | JVM, any OS |
| ArchiveBox | no robots (user-driven) | none | queue DB | via Chrome | yes | - | WARC/PDF/screenshot | Docker/pip |

## 3. Extractors

| Tool | Role | Notes |
|---|---|---|
| trafilatura | HTML -> main text/metadata, RSS/sitemap discovery, JSON/XML out | Strong for news/articles; pure Python; good India-news fit; no JS |
| readability (Mozilla) | article extraction (JS) | Lower recall vs trafilatura on benchmarks (UNVERIFIED); only worth it in a Node stack |
| Apache Tika | any-format text (PDF, DOC, XLS) via Java server | Broad but JVM, mediocre table structure, no OCR by default |
| pdfplumber | text-layer PDFs, TABLES | MIT, pure Python (pdfminer.six); best for tabular govt notices with text layer; slow; no OCR |
| PyMuPDF | fast text/layout/render | AGPL-3.0 unless commercial licence: fine for internal-only use but a landmine if the product is ever served to users. Use `pymupdf` only after licence decision |
| docling | layout-aware PDF/DOCX -> markdown/JSON, OCR, tables | MIT, IBM-led; heavy ML deps (torch, models ~GBs); MPS on Apple Silicon (UNVERIFIED); Gujarati/Hindi OCR quality UNVERIFIED |
| marker | PDF -> markdown | Model-weight licence restrictions (UNVERIFIED) |

HTTP clients: httpx (sync+async, HTTP/2, but last release Dec 2024 - cadence concern, still active pushes) ; aiohttp (healthy, async only). Neither gives politeness/queues; use inside a framework only for JSON XHR.

## 4. Red flags
- Firecrawl: AGPL-3.0; self-host is a multi-service stack (Redis, Playwright svc, Postgres optional) and lacks the cloud anti-bot engine; large backlog (883 issues). AGPL fine internally, restrictive if exposed as network service. Telemetry in self-host: UNVERIFIED.
- Lightpanda: AGPL-3.0; **telemetry ON by default** (README verified; disable with `LIGHTPANDA_DISABLE_TELEMETRY=true`); incomplete Web API coverage; pre-mature for govt portals with heavy JS (ASP.NET WebForms/postbacks) - UNVERIFIED.
- PyMuPDF: AGPL-3.0 / commercial.
- Browserless: licence NOASSERTION (SSPL/commercial dual) - needs licence check for production; the cloud product wants tokens.
- Browsertrix-crawler: AGPL-3.0; archival oriented, not structured extraction.
- Crawl4AI: robots.txt checking is OFF by default (verified) - must enable explicitly; fast-moving 0.x releases (several per week) -> pin versions; large issue count; LLM-extraction paths send page content to external LLM APIs if configured. Anonymous telemetry: UNVERIFIED (grep not completed).
- Colly: last release Mar 2025; no resume, no JS.
- Katana: security-recon tool, wrong shape (URL discovery, no extraction pipeline).
- httpx: release gap since Dec 2024.
- Scrapling: individual maintainer, anti-bot/stealth framing - an ethics/ToS signal contrary to a "polite" crawler brief; not shortlisted.
- Telemetry/phone-home: only Lightpanda confirmed. Scrapy, Crawlee, Playwright, Tika, trafilatura, pdfplumber, docling: none known, source grep UNVERIFIED (rate-limited). Before adoption run a one-time offline check (`pip download` + grep, or network egress log on first run).
- No cloud-account requirement for Scrapy, Crawlee (Apify platform optional), Playwright, Crawl4AI, docling.

## 5. Scores (1-5; 5 = best fit)

Columns: (1) polite rate+robots, (2) persistent queue+dedupe, (3) JS render, (4) PDF/HTML extraction, (5) Mac now + VPS later, (6) maintenance health, (7) security/trust.

| Candidate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | Comment |
|---|---|---|---|---|---|---|---|---|
| Scrapy (+scrapy-playwright) | 5 | 5 | 4 | 2 | 5 | 5 | 5 | Best engine core; extraction via separate libs |
| Crawlee Python | 4 | 4 | 5 | 2 | 5 | 4 | 4 | Good all-in-one, younger than Scrapy; Python 1.x recent |
| Crawlee JS | 4 | 5 | 5 | 2 | 5 | 5 | 4 | Mature; but TS stack |
| Crawl4AI | 3 | 2 | 5 | 4 | 4 | 3 | 3 | LLM-markdown oriented, 0.x churn, robots default off |
| Firecrawl self-host | 3 | 3 | 4 | 4 | 2 | 3 | 3 | Heavy, AGPL |
| Colly | 4 | 2 | 1 | 1 | 5 | 3 | 5 | Fast static crawler only |
| Katana | 3 | 2 | 3 | 1 | 5 | 4 | 4 | Wrong tool |
| Playwright | n/a | n/a | 5 | 1 | 5 | 5 | 5 | Render component, not crawler |
| Lightpanda | n/a | n/a | 2 | 1 | 3 | 4 | 2 | Telemetry default, AGPL, immature |
| Browserless | n/a | n/a | 4 | 1 | 3 | 4 | 3 | Only if remote browser pool needed |
| Browsertrix-crawler | 4 | 4 | 4 | 2 | 3 | 4 | 3 | Archival WARC; AGPL |
| Heritrix3 | 5 | 5 | 1 | 1 | 3 | 4 | 4 | Archival, JVM, no JS |
| ArchiveBox | 1 | 3 | 3 | 2 | 4 | 4 | 4 | Snapshot tool, not a crawler |
| trafilatura | - | - | 1 | 5 (HTML/RSS) | 5 | 4 | 5 | Pair with Scrapy for news |
| pdfplumber | - | - | - | 4 (text PDFs, tables) | 5 | 3 | 5 | |
| PyMuPDF | - | - | - | 5 speed | 5 | 5 | 3 (AGPL) | licence decision |
| docling | - | - | - | 5 (layout/OCR) | 3 (heavy) | 5 | 4 | GPU/MPS, large models |
| Tika | - | - | - | 3 | 3 (JVM) | 5 | 5 | |
| httpx / aiohttp | 1 | 1 | 1 | 1 | 5 | 3 / 5 | 5 | Only for XHR JSON side calls |

## 6. Recommendation

**Primary: Scrapy core + scrapy-playwright (opt-in per-request, only for pages that need JS) + trafilatura (news/RSS/article HTML) + pdfplumber first / docling as heavy fallback for scanned or complex PDFs.**
- Why: only candidate scoring 5 on both politeness (robots, per-domain concurrency, DOWNLOAD_DELAY, AutoThrottle, retry/backoff) and resumability (`JOBDIR` with disk queue + dupefilter); permissive BSD licences, no phone-home known, 65k stars, release 2 weeks old, runs identically on Mac ARM and VPS. HttpCache gives free raw-response snapshotting for audit/replay. JSON XHR endpoints are just Scrapy requests (no extra HTTP client needed). Add an item pipeline that writes raw bytes + hash + fetch metadata to disk/SQLite for lineage.
- Would NOT handle: strong anti-bot/captcha walls (government portals with captchas must be handled by manual/licensed routes, not evasion); browser state is not resumable (JOBDIR resumes requests, not an in-page ASP.NET WebForms session - need explicit session/viewstate replay); PDF OCR (Gujarati/Hindi) is out of scope of Scrapy; JOBDIR dedupe is URL-fingerprint-only (no content-change detection - add own content-hash layer); no built-in scheduling/monitoring UI (use cron/systemd + logs, or Scrapyd later); single-process by default.

**Alternate A: Crawlee for Python** (Apache-2.0). Choose if you want one library with unified HTTP + Playwright crawlers, SessionPool, autoscaling and persisted queue with less glue. Would NOT: match Scrapy's ecosystem (AutoThrottle, middleware, feed exports, scrapy-deltafetch-like add-ons), has shorter track record; per-domain politeness is more manual (robots flag exists, verified; per-domain throttling UNVERIFIED).

**Alternate B: Crawl4AI (as a leaf fetcher, not the engine)** for ad-hoc JS-heavy pages to get LLM-ready markdown, and docling for PDFs. Would NOT: provide robust global dedupe/persistent frontier or per-host politeness guarantees; robots check must be enabled manually; fast 0.x churn - pin version and review telemetry/LLM egress before use.

Archival add-on if legal evidence snapshots matter: Browsertrix-crawler (WARC) run occasionally in Docker; accept AGPL since it is used as a standalone tool, not linked.

Not recommended: Firecrawl self-host (heavy, AGPL, backlog), Lightpanda (telemetry default, immaturity), Katana, Colly (no JS/resume), Scrapling (stealth positioning), Browserless (licence).

## 7. Open items (UNVERIFIED, to close before build)
1. Source-level telemetry grep for Crawl4AI, Crawlee, Firecrawl, docling (GitHub code-search rate-limited; re-run after reset, or clone to an isolated dir and `rg -i "posthog|telemetry|analytics|sentry"`).
2. Crawlee-python per-domain throttle and queue resume semantics - read docs.
3. docling and pdfplumber accuracy on actual Gujarat govt PDFs (Gujarati script OCR) - needs sample benchmark.
4. Terms/robots of each target portal (e.g., GujRERA, e-Dhartha/AnyROR, news sites) - legal/ethics review is separate from tooling.
