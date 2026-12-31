# Gujarat Realty Atlas Collection Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A resumable, polite, auditable multi-source collection engine that runs on Nash's Mac (Indian connection), stores hashed snapshots and parsed records locally, and exports verified bundles for the VPS-hosted Atlas.

**Architecture:** One asyncio process (several can run against the same database). A Postgres frontier (persistent queue, `FOR UPDATE SKIP LOCKED` leasing) feeds a worker pool; every fetch passes four gates in order: access gate (consent), robots cache, circuit breaker, per-host rate limiter. Responses become immutable content-addressed snapshots (contacts redacted at write); adapters parse snapshots into records. Everything is timed and logged. The engine never evades protections: a 403/429/captcha is classified `blocked`, trips the breaker, and stops.

**Tech Stack:** Python 3.12 (uv), PostgreSQL 16 in Docker (image already local), psycopg 3 (`psycopg[binary,pool]`, async), plain numbered SQL migrations with a small runner, httpx[http2], selectolax, lxml, trafilatura, pdfplumber, pydantic v2, PyYAML, zstandard, pytest, pytest-asyncio, aiohttp (test server only), ruff, Playwright (optional extra, JS pages only).

**Why Postgres (Nash, 2026-11-20):** matches the blueprint's Postgres warehouse, so the same schema moves to the VPS unchanged; multiple workers and sources can share one queue safely; real concurrency, JSONB for parsed records, partitionable request log. Snapshot bodies stay as content-addressed files on disk (metadata and hashes in Postgres), not `bytea`.

**Spec:** `docs/Gujarat_Realty_Atlas_Blueprint.txt` (section 6 backend, section 10 ops), `docs/SOURCE_LIST.md` (tiers, rates), `docs/DECISIONS.md` (admin-only personal data, consent-first, Redlib scope), `docs/tools/01_crawling_frameworks.md`, `docs/tools/02_antibot_repos_vetting.md`.

**Deviation from the framework survey (recorded):** the survey ranked Scrapy first. This plan builds a thin custom asyncio core instead, because consent gating, probe mode, per-source budgets, one shared Postgres frontier+state, and content-addressed snapshots would all need to bypass or wrap Scrapy's scheduler and pipelines. Scrapy's ideas (AutoThrottle, JOBDIR resume, dedupe fingerprint) are reimplemented in small tested modules. Libraries stay off-the-shelf for HTTP, parsing and PDF.

## Global Constraints

- Location: `~/gujarat-realty/engine`, package `atlas_engine`, `src` layout. One-command verify: `make check` (ruff + pytest).
- Database: Postgres 16 container `atlas-pg` from `engine/docker-compose.yml`, bound to `127.0.0.1:5433` only, named volume, credentials from `.env` (`DATABASE_URL`), never published on the LAN. Schema changes only through `engine/migrations/NNNN_name.sql` applied in order and recorded in `schema_migration`. Tests run in a throwaway schema per test (`CREATE SCHEMA t_<uuid>`, `search_path`, dropped after), so no test touches real data.
- Python 3.12 via uv; no global installs; no secrets in code; `.env` not committed, `.env.example` committed.
- Honest User-Agent: `AtlasResearchBot/0.1 (+contact: <env ATLAS_CONTACT_EMAIL>)`. No UA spoofing, no fingerprint impersonation, no stealth browsers, no captcha handling, no proxy rotation. A challenge page = `blocked`.
- Consent states per source: `approved | pending_consent | blocked | excluded`. Only `approved` may run full crawls. `pending_consent` allows `probe` mode: at most 4 URLs per source per day, robots-respecting, one request per 10 s. `blocked`/`excluded` never fetch.
- Defaults per host: 1 request / 3 s, concurrency 1, jitter ±30 %, honors robots Crawl-delay if larger. Sources may override only upward in speed when their YAML says `rate_decision: <path to access decision file>`.
- robots policy: 404/410 → allow; 401/403 → disallow all; 5xx/unreachable → disallow and retry later (max age 24 h); parse failure → disallow.
- Breaker: 3 consecutive 403/429/challenge responses open the source breaker for 1 h (doubling to 24 h); half-open allows 1 request.
- Response caps: 10 MB HTML/JSON, 50 MB PDF; request timeout connect 10 s / read 30 s; max 5 redirects, redirects must stay on the same registrable domain or an allow-listed host.
- Snapshots immutable and content-addressed (sha256, zstd). Contacts (emails, Indian phone numbers) redacted before write; vault ingestion is OFF unless source YAML has `contacts: vault` and an approved decision file.
- Time tracking: monotonic clock for durations, UTC ISO-8601 for timestamps; per-request ttfb/total ms stored.
- Personal data in logs: never. URLs logged with query strings redacted.
- Files under 400 lines, functions under 50 lines, immutable dataclasses/pydantic frozen models.

## Review Focus

- robots.txt returns 5xx/times out: crawl must pause, not proceed (test in Task 6).
- Redirect to a different host (including `http://` downgrade or an IP literal): must be refused and recorded (Task 8).
- Gujarati/Hindi text, non-UTF8 charsets and BOM: stored and parsed without mojibake (Task 7, 10).
- Process killed mid-run (SIGKILL): leased URLs return to the queue, no partial snapshot file is ever readable (Task 3, 7, 13).
- Retry-After as seconds, as HTTP-date, and garbage: handled without crash (Task 4).
- Same content under many URLs, and same URL with changing content: content dedupe vs versioning both correct (Task 7).
- Interstitial pages (cookie wall, "Pardon Our Interruption", Cloudflare "Just a moment") returning HTTP 200: classified `blocked`, not stored as data (Task 5).
- Giant or compressed-bomb responses: aborted at the cap (Task 8).
- Wall-clock changes (NTP jump, DST): durations unaffected (Task 4, 9).

---

## Plan revision 1 (Fable PLAN-gate, 2026-11-20): authoritative where it conflicts with tasks below

1. **Gate is one atomic reservation (Task 2):** `reserve(src) -> GateDecision` does `INSERT ... ON CONFLICT DO UPDATE SET count = count + 1 WHERE count < limit RETURNING count`; no row = denied. `DailyBudget` lives in the same `gate_usage` table (`probe_count`, `fetch_count`, UTC day). A 304 still counts against rate limit and budget.
2. **Blocks persist (Task 2/5/8):** table `source_state(source_id, blocked_at, blocked_reason, cleared_by)`. The gate denies PROBE and FULL while `blocked_at` is set until a human runs `atlas-engine source clear <id> --reason "..."`. In PROBE mode the breaker threshold is 1, enforced inside the Fetcher.
3. **No `render` / Playwright in v1 (Task 1/8):** removed from config and dependencies; add later only with a request-interceptor design. Redirects: exact `src.hosts` allow-list only (no public-suffix logic); robots is re-checked against each redirect target before following.
4. **Leases vs rate limits (Task 3/4):** lease at most `concurrency` items per host per call, plus `Frontier.extend(item_id, seconds)` called after `HostLimiter.acquire()`. `HostLimiter.raise_floor(host, seconds)` is fed from `RobotsVerdict.crawl_delay`; PROBE-mode floor is 10 s.
5. **Redaction scope (Task 7):** `application/pdf`: store the pdfplumber-extracted, redacted text as the snapshot; keep the raw PDF only when `contacts: vault` is approved. HTML/JSON: decompress, decode, redact, re-encode, and sha256 is the hash of the redacted bytes. Fixtures required: `tel:`/`mailto:` hrefs, spaced and hyphenated numbers (`98250 12345`, `+91-98250-12345`), JSON-escaped `\u002B91`, Gujarati digits, and GujRERA-shaped JSON with synthetic contacts (blueprint: nothing outside the vault).
6. **Breaker (Task 5):** keyed by host; one host trip stops every source on it; half-open uses an atomic claim (`UPDATE breaker SET state='probing' WHERE state='half_open' RETURNING`); `401/403/406/451` and challenge pages are `blocked`.
7. **Task re-sizing:** new Task 9a (before the runner): `Adapter` protocol, `ParsedSnapshot`, `Record` (with `adapter_version`), and the `record` table. Task 10 splits into 10a discovery adapters (sitemap, rss) and 10b parsing adapters (gujrera_json, html_listing, pdf_text). `request_log` is NOT partitioned in v1 (index on `at`). Add `atlas-engine reparse <source> --since` (re-run parsers over stored snapshots).
8. **Panel, not one-shot (Task 3/7):** `complete(item_id, revisit_after: timedelta|None)` flips the row back to `pending` with `not_before`. Snapshot write order: temp file, fsync, rename, then DB row; a crash between leaves a harmless orphan file, never a row pointing at nothing.
9. **Config consistency (Task 1):** one floor, `rate_seconds >= 3.0` unless `decision_file` is set; `consent: approved` requires `decision_file`; `contacts: vault` requires `decision_file`; `Settings.from_env` fails fast when `ATLAS_CONTACT_EMAIL` is unset. Every Tier A YAML ships as `pending_consent` at 3.0 s until its decision file exists. `db.py` is created once, in Task 1.
10. **Decision-file template moves to Task 2:** `docs/access_decisions/TEMPLATE.md` with front-matter `source, approved_on, expires, rate_seconds, contacts, approver, evidence`.
11. **Operations (Task 11/15):** retention: snapshots indefinite, `request_log` 90 days, `logs/engine.jsonl` rotated. `make db-backup` (pg_dump + snapshot dir copy to a target path). `status` prints free disk; runs refuse to start below 5 GB free. Out of scope for this build: contact vault ingestion, entity resolution, scheduler, metric builder (blueprint section 6 later phases).
12. **Task 14 live validation, revised:** purpose is "verify robots and block classification from an Indian connection", not data collection. Probe snapshots from non-approved sources are `evidence_only`: never parsed, never exported (export filters on approved sources). Per portal: fetch robots.txt first; if 401/403/`Disallow: /`, zero page fetches; otherwise homepage plus at most 3 robots-allowed URLs at 10 s spacing, stop at the first `blocked` and write `source_state.blocked_at`; one run total, not daily. GujRERA is Tier B and runs only after item 5 passes. Record the country only, never the IP.
13. **Blind spots covered:** per-host advisory lock in `RobotsCache` refresh; migrations use unqualified table names (test isolation via `search_path`) and the migrate lock key includes the schema; probe mode disables `Adapter.discover()`; `canonicalize` keeps path case and treats `http` and `https` as distinct fingerprints.

---

### Task 1: Scaffold, config and source registry

**Files:**
- Create: `engine/pyproject.toml`, `engine/Makefile` (targets `db-up`, `db-down`, `migrate`, `check`), `engine/docker-compose.yml`, `engine/.env.example`, `engine/.gitignore`, `engine/migrations/0001_init.sql`, `engine/src/atlas_engine/__init__.py`, `engine/src/atlas_engine/config.py`, `engine/src/atlas_engine/db.py` (pool, `migrate()`, test-schema fixture helper), `engine/config/sources/*.yaml` (one per source), `engine/tests/conftest.py`, `engine/tests/test_config.py`, `engine/tests/test_db.py`
- Modify: repo root `.gitignore` (create repo with `git init` at `~/gujarat-realty`)

**Interfaces:**
- Produces: `class SourceConfig(BaseModel, frozen=True)` fields `id: str, tier: Literal["A","B","C"], consent: ConsentStatus, hosts: tuple[str,...], rate_seconds: float=3.0, concurrency: int=1, daily_budget: int=500, probe_max: int=4, render: bool=False, contacts: Literal["drop","vault"]="drop", adapter: str, seeds: tuple[str,...], decision_file: str|None`; `def load_sources(dir: Path) -> dict[str, SourceConfig]`; `class Settings` (`database_url`, snapshot dir, contact email from env); `async def create_pool(url) -> AsyncConnectionPool`; `async def migrate(pool) -> list[str]` (applied versions, idempotent, advisory-locked so two processes cannot race).

- [ ] **Step 1: Write failing tests**: `test_load_sources_validates_yaml` (valid file loads; unknown consent value raises ValidationError), `test_rate_below_robots_floor_rejected` (rate_seconds < 1.0 without decision_file raises), `test_tier_c_cannot_be_approved` (tier C + consent approved raises); in `test_db.py`: `test_migrate_is_idempotent`, `test_migrate_concurrent_callers_apply_once`, `test_pool_refuses_non_loopback_url_in_dev` (host must be 127.0.0.1/localhost unless `ATLAS_ALLOW_REMOTE_DB=1`).
- [ ] **Step 2: Run** `uv run pytest engine/tests/test_config.py engine/tests/test_db.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** models and loader in `config.py`; scaffold via `uv init`, add deps, `docker-compose.yml` (postgres:16, 127.0.0.1:5433, volume `atlas_pgdata`, healthcheck), Makefile `check: db-up && ruff check && ruff format --check && pytest -q`.
- [ ] **Step 4: Run tests**; expected PASS, then `make check` green.
- [ ] **Step 5: Commit** `chore: scaffold engine and source registry`.

### Task 2: Access gate and probe mode

**Files:** Create `src/atlas_engine/gate.py`, `tests/test_gate.py`

**Interfaces:**
- Consumes: `SourceConfig`.
- Produces: `class Mode(Enum): FULL, PROBE`; `class GateDecision(NamedTuple): allowed: bool, mode: Mode|None, reason: str`; `class AccessGate: def __init__(self, pool: AsyncConnectionPool, clock: Callable[[], datetime]); async def check(self, src: SourceConfig) -> GateDecision; async def record_fetch(self, src_id: str) -> None`. Probe usage persisted in Postgres `gate_usage(source_id, day, count)` and incremented atomically (`INSERT ... ON CONFLICT DO UPDATE ... RETURNING`), so two processes cannot exceed 4.

- [ ] **Step 1: Tests**: `test_approved_allows_full`, `test_pending_allows_probe_only_up_to_4_per_day`, `test_pending_fifth_probe_denied_with_reason`, `test_blocked_and_excluded_never_allowed`, `test_approved_with_expired_decision_file_denied` (decision file front-matter `expires: YYYY-MM-DD`), `test_two_concurrent_checkers_cannot_exceed_probe_limit`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** `AccessGate` over a `gate_usage` table; decision file read from `decision_file` YAML header.
- [ ] **Step 4: Run, expect PASS.** **Step 5: Commit.**

### Task 3: URL canonicalization and persistent frontier

**Files:** Create `src/atlas_engine/urls.py`, `src/atlas_engine/frontier.py`, `src/atlas_engine/db.py` (schema + migrations), `tests/test_urls.py`, `tests/test_frontier.py`

**Interfaces:**
- Produces: `def canonicalize(url: str) -> str` (lowercase host, drop fragment, sort query, strip tracking params `utm_*,gclid,fbclid`, resolve default ports); `def url_fingerprint(url) -> str`; `class Frontier` (all methods async, over the pool): `add(source_id, url, priority=0, depth=0, not_before=None) -> bool` (False if duplicate; unique index on `(source_id, fingerprint)`, `INSERT ... ON CONFLICT DO NOTHING`); `lease(source_id, n, lease_seconds=120, worker_id) -> list[QueueItem]` (single statement `UPDATE ... WHERE id IN (SELECT ... FOR UPDATE SKIP LOCKED) RETURNING`); `complete(item_id)`; `fail(item_id, retry_in: float|None, reason: str)`; `reclaim_expired() -> int`; `counts(source_id) -> dict[str,int]`. Migration `0001_init.sql` also creates the `queue` table with a partial index on `(source_id, priority DESC, not_before) WHERE state='pending'`. States `pending|leased|done|failed|dead`; `max_attempts=5` then `dead`.

- [ ] **Step 1: Tests**: canonicalization table test (utm stripped, query order, trailing `#frag`), `test_add_dedupes_by_fingerprint`, `test_lease_respects_not_before_and_priority`, `test_expired_lease_is_reclaimed_after_simulated_crash` (second Frontier on a second connection), `test_fail_backoff_then_dead_after_max_attempts`, `test_concurrent_leases_never_overlap` (20 concurrent workers, 200 items, every item leased exactly once), `test_lease_skips_rows_locked_by_other_transaction`.
- [ ] **Step 2: Run, FAIL.** **Step 3: Implement** with psycopg 3 async and the SQL above. **Step 4: PASS.** **Step 5: Commit.**

### Task 4: Rate limiter, adaptive backoff and budgets

**Files:** Create `src/atlas_engine/ratelimit.py`, `tests/test_ratelimit.py`

**Interfaces:**
- Produces: `class HostLimiter: def __init__(self, min_interval: float, concurrency: int, jitter: float, clock: MonotonicClock, sleeper)`; `async def acquire(host) -> Slot`; `Slot.release(outcome: Outcome)` where `Outcome` has `status: int|None, retry_after: float|None, elapsed: float`; adaptive rule: interval *= 2 on 429/503 (cap 300 s), interval decays 10 % per 5 successes toward base; `def parse_retry_after(value: str|None, now: datetime) -> float|None`; `class DailyBudget: consume(source_id) -> bool` using UTC day.

- [ ] **Step 1: Tests with a fake clock**: `test_enforces_min_interval`, `test_concurrency_cap`, `test_backoff_doubles_on_429_and_decays`, `test_parse_retry_after_seconds_date_and_garbage`, `test_budget_resets_next_utc_day`, `test_wall_clock_jump_does_not_change_spacing`.
- [ ] **Step 2: FAIL. Step 3: Implement. Step 4: PASS. Step 5: Commit.**

### Task 5: Circuit breaker and block classification

**Files:** Create `src/atlas_engine/blocks.py`, `src/atlas_engine/breaker.py`, `tests/test_blocks.py`, `tests/test_breaker.py`

**Interfaces:**
- Produces: `def classify(status: int, headers: Mapping, body_head: bytes) -> Literal["ok","blocked","rate_limited","server_error","not_found","other"]` (detects Cloudflare "Just a moment", PerimeterX "Pardon Our Interruption", generic captcha markers on 200s); `class Breaker: async record(source_id, kind) ; async allow(source_id) -> bool; async state(source_id) -> Literal["closed","open","half_open"]` persisted in Postgres (`breaker` table, row-locked updates) so every process sees the same state.

- [ ] **Step 1: Tests**: fixtures with real challenge-page excerpts (stored in `tests/fixtures/`), `test_challenge_200_is_blocked`, `test_three_blocks_open_breaker_one_hour`, `test_half_open_single_probe_then_close_or_reopen_doubled`, `test_success_resets_streak`.
- [ ] **Step 2: FAIL. Step 3: Implement. Step 4: PASS. Step 5: Commit.**

### Task 6: robots.txt cache

**Files:** Create `src/atlas_engine/robots.py`, `tests/test_robots.py`

**Interfaces:**
- Produces: `class RobotsCache: async def can_fetch(self, url: str) -> RobotsVerdict` with `RobotsVerdict(allowed: bool, crawl_delay: float|None, reason: str)`; caches 24 h per host in Postgres (`robots_cache`); applies the global policy from Constraints; matches our UA token `AtlasResearchBot` then `*`.

- [ ] **Step 1: Tests (local aiohttp server)**: allow on 404, deny on 403, deny and `retry_later` on 500 and on timeout, wildcard and specific-UA groups, Crawl-delay surfaced, `Disallow: /` honoured, cache hit avoids refetch, parse error denies.
- [ ] **Step 2: FAIL. Step 3: Implement with Protego. Step 4: PASS. Step 5: Commit.**

### Task 7: Snapshot store, redaction and contact splitter

**Files:** Create `src/atlas_engine/snapshots.py`, `src/atlas_engine/redact.py`, `tests/test_snapshots.py`, `tests/test_redact.py`

**Interfaces:**
- Produces: `def redact_contacts(text: str) -> tuple[str, list[Contact]]` (emails; Indian mobile `+91`/`0`/10-digit starting 6-9; landlines with STD codes); `class SnapshotStore: def write(self, *, source_id, url, status, headers, body: bytes, fetched_at, timings) -> SnapshotRef` (atomic temp+rename, zstd, path `snapshots/ab/cd/<sha256>.zst`, row in Postgres `snapshot` table with url, status, sha256, byte length, charset, redaction_count, headers as JSONB, `fetched_at timestamptz`); `def read(ref) -> bytes`; identical bytes dedupe to one file, new row per observation; contacts never written when `contacts="drop"`.

- [ ] **Step 1: Tests**: `test_redacts_email_and_indian_phones_in_html_and_json`, `test_gujarati_text_roundtrip_and_non_utf8_charset`, `test_partial_write_never_visible` (kill mid-write by raising in the temp stage), `test_same_content_two_urls_one_file_two_rows`, `test_same_url_changed_content_two_versions`, `test_no_contact_text_in_any_stored_file` (scan the directory).
- [ ] **Step 2: FAIL. Step 3: Implement. Step 4: PASS. Step 5: Commit.**

### Task 8: Fetcher (gates, timing, caps, redirects, conditional GET)

**Files:** Create `src/atlas_engine/fetcher.py`, `tests/test_fetcher.py`

**Interfaces:**
- Consumes: `AccessGate`, `RobotsCache`, `Breaker`, `HostLimiter`, `SnapshotStore`, `DailyBudget`.
- Produces: `class Fetcher: async def fetch(self, src: SourceConfig, url: str, *, mode: Mode) -> FetchResult`; `FetchResult(kind: classify-kind | "gate_denied" | "robots_denied" | "breaker_open" | "budget_exhausted" | "error", status: int|None, snapshot: SnapshotRef|None, timings: Timings, reason: str)`; `Timings(queued_ms, wait_ms, ttfb_ms, total_ms, bytes)` measured with `time.monotonic`. Uses ETag/If-Modified-Since from the last snapshot; 304 → `kind="not_modified"` without a new snapshot; redirect hop check against `src.hosts`; streaming read with byte cap.

- [ ] **Step 1: Tests (local server)**: gate denial makes zero network calls, robots-disallowed URL not requested, redirect to foreign host refused, `http`→IP-literal redirect refused, 10 MB cap aborts, gzip bomb aborted, 304 handling, 429 sets limiter backoff and breaker count, challenge-200 classified blocked and NOT stored, timings populated, UA header exact.
- [ ] **Step 2: FAIL. Step 3: Implement with httpx.AsyncClient (http2, follow_redirects=False, manual hops). Step 4: PASS. Step 5: Commit.**

### Task 9: Runner, workers, run records and metrics

**Files:** Create `src/atlas_engine/runner.py`, `src/atlas_engine/metrics.py`, `tests/test_runner.py`

**Interfaces:**
- Produces: `class Runner: async def run(self, source_id: str, *, mode: Mode, max_items: int|None, stop: asyncio.Event) -> RunSummary`; tables `run(id, source_id, mode, started_at, ended_at, status)` and `request_log(run_id, url_fp, status, kind, queued_ms, wait_ms, ttfb_ms, total_ms, bytes, error)` (monthly range-partitioned on `at timestamptz`); parsed `record` table with `fields jsonb` and a GIN index; graceful stop on SIGINT/SIGTERM (finish in-flight, release leases); `RunSummary` with counts per `kind`, p50/p95 total_ms, bytes, req/min.

- [ ] **Step 1: Tests**: `test_probe_stops_at_four_urls`, `test_run_resumes_after_simulated_kill_without_refetching_done_urls`, `test_graceful_stop_releases_leases`, `test_breaker_open_stops_source_but_not_others`, `test_summary_percentiles`.
- [ ] **Step 2: FAIL. Step 3: Implement. Step 4: PASS. Step 5: Commit.**

### Task 10: Adapters (discovery and parsing)

**Files:** Create `src/atlas_engine/adapters/{base,sitemap,rss,gujrera_json,html_listing,pdf_text}.py`, fixtures in `tests/fixtures/`, `tests/test_adapters.py`

**Interfaces:**
- Produces: `class Adapter(Protocol): name: str; def seeds(self, src) -> Iterable[str]; def discover(self, snap: ParsedSnapshot) -> Iterable[str]; def parse(self, snap: ParsedSnapshot) -> Iterable[Record]`; `Record(source_id, url, kind, fields: Mapping, observed_at, snapshot_sha256)`. `sitemap`: sitemap index + gz, lastmod; `rss`: headline+link only; `gujrera_json`: seeds `getproject-details/<id>` from an ID range in YAML, records the 7 `data` blocks, empty `data` → record kind `no_project`; `html_listing`: CSS selector map from YAML (price, area, locality, title, id); `pdf_text`: pdfplumber text with Gujarati preserved.

- [ ] **Step 1: Tests with fixtures** (the real 8704 response shape without values, a sitemap index, an RSS feed, a listing HTML, a PDF): assert each yields expected record fields and that empty GujRERA `data` yields `no_project`.
- [ ] **Step 2: FAIL. Step 3: Implement. Step 4: PASS. Step 5: Commit.**

### Task 11: CLI and observability

**Files:** Create `src/atlas_engine/cli.py`, `src/atlas_engine/logging.py`, `tests/test_cli.py`

**Interfaces:**
- Produces: `atlas-engine probe <source> [--max 4]`, `run <source> [--mode full]`, `status [--source]`, `queue seed <source>`, `robots check <source>`, `export --since`. JSON structured logs to `logs/engine.jsonl` with query strings stripped; `status` prints per-source: consent, breaker state, queue counts, last run, req/min, block rate, budget left.

- [ ] **Step 1: Tests** with `CliRunner`: `probe` on a `pending_consent` fixture source fetches at most 4, `run` on `pending_consent` exits non-zero with the gate reason, `status` shows breaker state, logs contain no query strings.
- [ ] **Step 2: FAIL. Step 3: Implement (typer). Step 4: PASS. Step 5: Commit.**

### Task 12: Export bundle for the VPS

**Files:** Create `src/atlas_engine/export.py`, `tests/test_export.py`

**Interfaces:**
- Produces: `def export_bundle(db, snapshots, out_dir, since) -> BundleManifest`; writes `records.jsonl.zst`, `snapshots/` subset, `manifest.json` (counts, sha256 per file, engine version, schema version); `def verify_bundle(path) -> list[str]` returns problems; no contact data possible (asserted by scan).

- [ ] **Steps 1-5** as above; tests: manifest hashes verify, tampering detected, bundle contains no redacted-pattern matches.

### Task 13: Integration tests with a hostile local server

**Files:** Create `tests/integration/test_engine_e2e.py`, `tests/server.py`

- [ ] **Step 1: Write the tests**: a local server with routes for normal pages, a sitemap, 429 with Retry-After, challenge 200, slow loris, redirect loop, huge body, robots 5xx, flaky 500 then 200. Assert one end-to-end crawl: respects spacing (timestamps), retries flaky, trips breaker on challenge route, resumes after `kill -9` of the subprocess, ends with consistent counts.
- [ ] **Step 2: Run; fix defects found; Step 3: PASS; Step 4: `make check` green; Step 5: Commit.**

### Task 14: Live validation (consent-aware)

**Files:** Create `engine/config/sources/` entries for Tier A and the big four; `docs/validation/2026-11-20-live-validation.md`

- [ ] **Step 1:** Run `atlas-engine robots check` for every source from this Mac; record verdicts (re-verifies the research's robots findings).
- [ ] **Step 2:** Tier A dry runs: `probe` 4 URLs each for BAANKNET, Square Yards, one builder site, AUDA, one RSS feed, GujRERA `getproject-details/8704` (Indian IP check included).
- [ ] **Step 3:** Big four (99acres, MagicBricks, Housing.com, Makaan), `pending_consent`: `probe` at most 4 URLs each, only if robots allows; any block/captcha is recorded as `blocked` and the run ends. No retries, no evasion.
- [ ] **Step 4:** Write the validation report (what worked, timings, block classification, snapshot hashes) and commit.

### Task 15: Docs, access decision template, Fable review

**Files:** Create `engine/README.md`, `docs/access_decisions/TEMPLATE.md`, entries in `docs/ERROR_LOG.md` and `docs/FEATURE_LEDGER.md`

- [ ] **Step 1:** Write docs; decision template fields: source, date, robots verdict, terms verdict, permission evidence (email/contract), allowed rate, contacts policy, expiry, approver.
- [ ] **Step 2:** `make check` green; git diff summary; request `fable-advisor` REVIEW of the diff; fix CRITICAL/HIGH findings; commit.
