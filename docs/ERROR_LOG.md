# Error log

Newest first. Format: id, symptom, root cause (evidence), fix, regression guard.

- ERR-011 Web: React error #418 (hydration failed, whole page re-rendered on the client) on about 1 cold load in 10, every
  route, only when scripts arrive slowly (SSH tunnel; 0 of 45 on loopback). Evidence: React dev build showed the cursor
  already inside `<main><div class="wrap">` when `div.wrap` was claimed, plus a `useId` prefix mismatch in SearchBox;
  the DOM snapshots (outerHTML) taken at DOMContentLoaded matched in sampled good and bad loads. That excludes a persistent
  difference at that moment only; it does not prove the server bytes were identical or that nothing mutated the DOM earlier.
  Root cause: `app/error.tsx` (a client component in its own chunk) sits on the root error boundary, so the root had to
  wait for that late chunk. A/B at 100 ms latency, cold contexts: with error.tsx about 10 percent; without it 0 of 112;
  with `app/global-error.tsx` instead 0 of 112. A Suspense around the body only cut it to 3 of 140. Fix: error.tsx
  replaced by global-error.tsx (same wording and Try again button, HTTP 500 kept). Guard: tests/e2e/hydration.spec.ts
  is a cold-load SAMPLING check (20 loads at 100 ms latency per route type; it detects a roughly 10 percent bug only on a path
  with real latency: it passed 6x20 against a local loopback server running the pre-fix build and failed 4 of 20 against the
  pre-fix container over the SSH tunnel). Second root cause: deploy/sync.sh used rsync without --delete, so the deleted
  error.tsx stayed on the host and the first "fixed" deploy (62bc14f) still served the racing chunk: 7 of 7 hydration tests
  failed on it, 102 of 102 checks passed after sync.sh deleted it. Fix: scoped --delete per source tree in sync.sh, guard
  deploy/test_sync_delete.sh (fails with the delete removed, host-only map-assets, .env, platform/data, web/perf survive).
  Never add app/error.tsx back. The consent bar survives a recovery anyway (ConsentSync, tests/e2e/consent-recovery.spec.ts,
  which forces a recovery with tampered server text).
- ERR-031 (2026-12-08) magicbricks/magicbricks_rent/magicbricks_commercial/proptiger/
  indiaproperty needed manual `nohup ... &` relaunches many times across 2026-12-04 through
  2026-12-08 - every time one stalled (SOCKS5 hang matching ERR-027, a Postgres deadlock on
  `reclaim_expired()`, or simply reaching the end of its due queue when more became due later
  the same day), nothing restarted it until a human noticed. Root cause: these 5 sources were
  never registered as their own supervisor jobs - they only ran via `portal_sweep.sh`
  (config/supervisor/jobs.yaml's `portal_sweep` entry), which crawls its source list
  sequentially, once per day (`interval_seconds: 86400`), with `stall_seconds: 0` (no stall
  detection at all). A process that died mid-run just sat dead for up to 24h. Fix: gave each of
  the 5 its own dedicated job (`source_magicbricks`, `source_magicbricks_rent`,
  `source_magicbricks_commercial`, `source_indiaproperty`, `source_proptiger`, plus
  `source_housing` which had never been in the rotation at all) - continuous, `stall_seconds:
  900`, same restart-with-backoff and stop_sql-budget pattern as the existing `gujrera_crawl`
  job. Removed them from `config/sweep_sources.txt`; narrowed `portal_sweep`'s own job to just
  `squareyards`, kept as a backup net since squareyards's real driver (a VPN-exit-rotation
  script) lives outside the repo entirely and isn't supervised either. Guard:
  `tests/supervisor/test_config.py::test_the_crawl_budget_in_the_supervisor_matches_the_source_daily_budget`
  already existed and caught nothing wrong here, but now also covers these 6 new jobs; verified
  it (and the full suite) pass before committing.
- ERR-030 (2026-12-07) `housing` source tripped its circuit breaker on 2026-12-04 and never
  recovered on its own: confirmed persistently blocked (1 request, 1 "blocked" result) on a fresh
  retry 3 days later, well past the breaker's 1-hour cooldown. Root cause: not yet determined -
  housing.com is a known bot-defensive site (already requires `render: browser` + `ignore_robots`
  in its config), and a single probe 3 days apart isn't enough evidence to say whether this is a
  stricter detection threshold since 2026-11-26's approval, an IP-reputation issue specific to the
  current egress, or something else. Not chased further: housing is this engine's lowest-volume
  source (daily_budget 30/day across 6 cities) and the other 8 available sources are all healthy.
  Guard: none added yet - needs either a second investigation pass with more evidence (vary the
  exit, check response body/status for a challenge page vs. a hard IP ban) or a decision to drop
  housing from the active source list if it stays dead. Flagging here so a future session doesn't
  waste time rediscovering this from scratch.
- ERR-029 (2026-12-03) The RBI HPI Q1:2026-27 press release extract shipped to Atlas was 0 rows
  (empty) despite `validation_problems: []` reporting clean. Root cause: the saved raw document
  genuinely contains the full article text (confirmed by grepping it directly - the real title
  "All-India House Price Index for Q1:2026-27" and body paragraphs are present), but the
  one-off "selectolax headed sections" extraction method used for this file could not find
  matching heading selectors on this particular RBI page layout, so it silently produced zero
  sections instead of failing loudly - a false-negative extraction, not a fetch failure. Separately
  confirmed the press release's own `prid=63436` URL no longer serves the article on a fresh plain
  GET (returns RBI's generic Press Releases listing shell instead) even though it was correct at
  capture time, so a live re-fetch was not an option; the fix pulled the real text straight out of
  the already-saved raw document instead. Fix: manually re-extracted the four real sections (intro,
  QoQ highlight, YoY highlight, attribution) from the saved raw document into a new dated CSV/meta
  pair; cross-checked the resulting figures (117.5 index, +1.1% QoQ, +3.6% YoY) against independent
  secondary coverage of the same release, which matched exactly. Also resolved in the same pass: a
  question from Atlas about `current_rates_snapshot_2026_11` showing Policy Repo Rate 5.50 while
  Atlas's own `policy_rates_history` showed 5.25 as of 2025-12-05 - verified directly against the
  saved raw RBI page (which gives 5.50 across all six current weekly columns) that 5.50 is correct
  and current; `policy_rates_history` is simply stale past 2025-12-05 and is missing at least one
  rate move back up to 5.50 sometime in 2026. Guard: none added to the pytest suite (this was a
  one-off reference-data extraction, not engine crawl logic); flagged to Atlas so they don't treat
  a future `validation_problems: []` + 0-row result from this one-off method as automatically safe.
- ERR-028 (2026-12-03) `squareyards_projects` collected zero records for two full days despite being
  correctly wired into the engine and crawl config. Root cause: when the 2026-12-01 amendment relaxed
  `vpn_ready()` from "must be US" to "must not be India" for Square Yards, `vpn_exit: not_india` was
  added to `squareyards.yaml` and `squareyards_rent.yaml` but missed on their sibling
  `squareyards_projects.yaml`, which was left on the strict default - so every launch through the
  EU-labeled PrivadoVPN rotation pool (the only pool the rotation script uses) failed `vpn_ready()` and
  exited immediately with `stopped_reason: vpn_down`, 100% of the time, with no exceptions logged
  (worker_squareyards_projects_privado.log showed nothing but repeated `vpn_down` lines). Compounding
  factor found in the same pass: the scratch rotation script
  (/private/tmp/claude-501/privado_rotate.sh, not in the repo) never included `squareyards_projects` in
  its `SQUAREYARDS_SOURCES` list at all, so even a correctly-configured source would not have been
  launched or polled by the rotation/self-heal logic. Fix: added `vpn_exit: not_india` to
  squareyards_projects.yaml (matching its siblings, documented as a new amendment in its own decision
  file at docs/access_decisions/squareyards-projects-2026-11-26.md rather than silently widened); added
  `squareyards_projects` to the rotation script's source list; also tightened the script's dead-worker
  poll interval from 300s to 90s so a transient bad VPN exit (seen repeatedly on squareyards/
  squareyards_rent, self-healing but with multi-minute gaps) is retried faster. Guard: none added to
  the pytest suite (the bug was in scratch ops config/script, not engine code); the operational guard
  is the sweep monitor now showing `squareyards_projects*` with real request counts increasing.
- ERR-027 (2026-12-01) MagicBricks/Square Yards processes launched through the new PrivadoVPN SOCKS5 proxy
  occasionally hang on shutdown instead of exiting after completing their run: 0% CPU, no open sockets, alive
  for 1h+, and SIGTERM does nothing (the async signal handler never gets scheduled). Root cause not fully
  isolated (httpx + socksio's connection teardown appears to deadlock under some exit conditions; did not
  reproduce on a second run through the same exit city, so it is intermittent, not deterministic). Permanent
  guard rather than a root-cause fix for now: the hourly rotation script (/private/tmp/claude-501/privado_rotate.sh,
  not in the repo - it only holds exit-city labels and reads credentials from engine/.env) now SIGTERMs, waits
  5s, then SIGKILLs anything still alive before starting the next hour's processes, so a hang can never
  accumulate zombies across rotations. Worth root-causing properly if it recurs; the four stuck processes
  from the first rotation were found and killed manually before this guard was added.
- ERR-026 (2026-12-01) `ATLAS_VPN_PROXY_URL=socks5://...` crashed every source immediately with a misleading
  "error connecting in 'pool-1':" message (looked like a Postgres connection failure, was not). Root cause:
  `socksio` (required by httpx for `socks5://` proxy URLs) was never installed; constructing the proxy
  `httpx.AsyncClient` inside `open_engine()` raised an ImportError, and the half-built engine's DB pool logged its
  own teardown warning on the way out, burying the real exception. Fix: added `socksio>=1.0` to pyproject.toml,
  `uv sync`. Also found and fixed while testing the new proxy: `vpn_ready()` hard-required a US exit, so the
  first working non-US PrivadoVPN exit correctly refused with `vpn_down` - this was the EXISTING check doing its
  job, not a bug, but Nash's instruction tonight (rotate through "least latency top 10 except India") needed the
  rule relaxed from "must be US" to "must not be India"; done in src/atlas_engine/vpn.py with tests updated.
- ERR-025 (2026-11-30) Jantri's recorded daily usage (gate_usage.garvi_jantri) showed 64,655 requests for today
  against the agreed 6,000/day cap (9,000 after 7 clean days) — a 10x-looking overshoot. Checked carefully before
  alarming: ACTUAL network traffic to the government site was exactly 6,000 requests (confirmed two independent
  ways: the JantriClient hard-stops at `max_requests` internally, computed once from the correct pre-run budget;
  and `jantri_day.requests` — a separate history table fed by the same `client.requests` — also shows exactly
  6,000). The over-cap number was a pure bookkeeping bug, never real traffic. Root cause: `collect_rates()` is
  called once per district visited within a single run, reusing one `JantriClient` whose `.requests` counter is
  cumulative across the whole run; its internal `flushed` baseline (how much of that cumulative count has already
  been reported to `add_usage`) reset to 0 on every call instead of carrying over, so each district switch
  re-reported the client's WHOLE running total again, not just the new requests since the last report. Fix:
  `collect_rates()` takes a `flushed` parameter and returns the updated value in its summary; cli.py's jantri-rates
  command threads it across the while-loop instead of letting each call start over at 0. Consequence if left
  unfixed (not what happened tonight, since today's run already legitimately used the full cap): a run interrupted
  before reaching the real cap, then resumed later the same day, would wrongly look already-over-budget and lose
  real remaining capacity — a wasted-opportunity bug, not a safety one, since the hard per-run request ceiling is
  independent of this bookkeeping and was never at risk. Guard:
  test_calling_collect_rates_twice_on_the_same_client_does_not_re_flush_already_recorded_usage.
- ERR-024 (2026-11-30) `project.rera_no` wiped for all 17,129 rows: running `project-gujrera` (to fix a stale
  projection before the v6.2 drop) without `--search-csv` silently left the public registration number blank, since
  rera_no is NOT present in the stored GujRERA detail snapshots at all (only the internal numeric prjRegId is); it
  only ever came from a separate search-CSV join that nothing in the repo rebuilds. Found when Atlas reported the
  v6.2 gujrera_projects_gujarat_2026-11-30.csv had rera_no empty on every row, breaking its unit-to-register join for
  every district but Ahmedabad (Atlas kept the older file, so nothing public broke). Fix: the promoter lookup
  (fetch_promoters.py) already captures the public reg_no for every project it has visited (from the same
  alldatabyprojectid response); scripts/build_gujrera_search_csv.py reshapes those promoter CSVs into the search-CSV
  format `project-gujrera --search-csv` expects, no new requests needed. Re-ran project-gujrera with it, restoring
  rera_no for every project the promoter run has covered so far (Ahmedabad complete, part of Gandhinagar and
  Vadodara); districts the promoter run has not reached yet stay blank until it gets there. Guard:
  test_build_gujrera_search_csv (dedup across files, unmatched rows excluded, header matches load_search_csv).
- ERR-023 (2026-11-30) Redaction regression from my own ERR-022 fix: removing the 200-contact wipe-cap left the masking
  step with no cost bound. A regex built from one alternative per distinct written-form contact scales badly in Python's engine; a real
  Proptiger listing page (full of 10-digit-like numbers: PIN codes, project IDs) took 5+ minutes per page instead of seconds, stalling the
  crawl without erroring. Found live while investigating a slow crawl, confirmed by reproducing the cost on a synthetic page (17s for 3,000
  distinct candidates). A follow-up attempt to fix it by capping and skipping detection above a count threshold was caught by automated
  review before being shipped as fail-open (a genuine contact beyond the cap would go unmasked); that was reverted in favour of a real fix:
  masking now uses a trie (`_mask_longest`), O(text length x longest spelling) instead of O(text length x contact count); the remnant check's
  phone path uses a precomputed boundary-aware digit-window set (`_boundary_digit_windows`) instead of one regex search per candidate. A
  second bug surfaced while building that: `dict.setdefault(key, expensive_call())` evaluates `expensive_call()` on every invocation
  regardless of whether `key` is already cached (Python evaluates arguments eagerly) — the "cache" was rebuilding its one value on every one
  of 3,000 calls. Fixed with an explicit `if key not in cache` check. End-to-end: 3,000-contact page redacts in 0.68 s (was 17+ s via the
  regex path, unbounded via the first "fix"). Guard: test_redact (trie correctness, trie performance, full-pipeline performance with the
  common case where the decoded pass already consumes every candidate, the fail-closed case still wipes correctly).
- ERR-022 Whole-page redaction wipe (2026-11-27 13:12 UTC to 2026-11-28 ~11:00 UTC): my stricter contact redaction (commits 82020c8..1838334) fell back to wiping a whole cell when a
  written-form phone could not be located and "six of its digits showed in the result". On a 1 MB web page six digits always show, so snapshots of MagicBricks (rent, commercial) and
  Square Yards (sale, rent) pages were stored as the 16-byte text "[REDACTED:phone]": 1,693 pages, no records parsed, and the runs looked like "nothing new" (the earlier "Square Yards
  refresh found 0 new records" claim was wrong for this reason). Root cause: `_remnant_visible` matched digits scattered across the whole text (and an e-mail local part anywhere).
  A second wipe path was the 200-distinct-contact cap (a real MagicBricks page holds ~110, Square Yards more). Fix: the phone remnant check needs the whole number (not inside a longer digit run), e-mail needs the address or `local@`, the cap is gone (one linear pass patches every contact); `SnapshotStore.write` raises `ExtractFailed` (handled per URL by the runner, not a crash) when a whole page becomes one redaction marker.
  Recovery: the 1,693 affected queue rows were made due again. Guard: test_redact (big page, local part), test_snapshots (wiped page refused).
- ERR-020 Found while looking for more data on the GIFT City / Adalaj corridor: the Jantri collection order was wrong. Villages were scored
  by how many GujRERA addresses contain their name, with no regard to district, so rural villages sharing a city locality's name
  (NARODA in Panchmahal, Mahisagar, Arvalli: score 235) went first, and the Gandhinagar corridor villages (Sargasan, Kudasan, Koba,
  Adalaj) scored 0-9 and would have waited weeks. Evidence: top pending villages query; corridor scores 0/2/9 before, 160/148/110/72 after.
  Fix: `score_villages_by_district` counts only projects of the village's own district (GujRERA `GJ-` district ids mapped to Jantri
  names; unknown district counts everywhere); `refresh_scores` (run at the start of every collection) uses it.
  Guard: tests/test_jantri_rank.py (homonym village and refresh_scores district tests).
- ERR-019 Found while preparing the full Atlas drop: 9,856 GujRERA projects were fetched but only 3,856 were in the typed `project`
  table, so earlier drops (and the delta ledger, which said "nothing new") left about 6,000 projects out. Root cause: `project-gujrera`
  only ran in the 00:01 UTC daily refresh and `finalize_collection.sh` did not run it, so any export made later the same UTC day read a
  stale table. Evidence: queue done 9,856 vs project count 3,856; after `project-gujrera` the table held 9,856. Fix: finalize runs
  `project-gujrera`, and the exporter now refuses to export GujRERA when more than 25 fetched pages are missing from `project`.
  Guard: tests/test_delivery.py::test_export_refuses_a_stale_gujrera_projection.
- ERR-018 Found at a status check: the crawl used its daily budget and exited cleanly with `stopped_reason: gate_denied`; the supervisor
  took that wording at face value, did not recognise a budget stop and restarted the run every 30 s. Root cause: the job's own text
  was trusted over the database. Fix: when a `stop_sql` probe is configured, a budget answer from the database always wins; the job's
  wording is only used when there is no probe. Guard: test_supervisor (authoritative budget probe), plus the config test that ties the
  supervisor budget number to the source's daily_budget.
- ERR-017 Findings from putting the supervisor into service (all fixed test first). (1) The launchd plist put an unescaped `&&` into
  XML (`plutil` rejected it): now escaped and a test parses it with `plistlib`. (2) `stop()` waited for the next 60 s health tick before
  ending children; it now terminates them at once. (3) Security review: `smtplib.SMTP_SSL` without a context does not verify the
  server certificate; the sender now passes `ssl.create_default_context()` and a test requires CERT_REQUIRED and host-name checking.
  Guard: tests/supervisor (45 cases) incl. a real failure drill (kill -9 of the crawl: restarted after 30 s with a crash alert).
- ERR-016 The Jantri daily runner stopped itself after listing all 34 districts: its "next district with pending villages" query
  used an unqualified `node_id` in a self-join (`column reference "node_id" is ambiguous`), so rates never started and the Jantri
  release watcher, which exits when the runner is gone, stopped too. Found at the status check, about 40 minutes later. Fix: qualify
  the column (`n.node_id`); both jobs restarted and rates began. Guard: run the query once by hand after editing the script (done);
  open item: a heartbeat that alerts when a background job exits before its work is done.
- ERR-015 Security review of the multi-format intake (2 findings, fixed test first). (1) Archives were unpacked recursively
  without a depth or shared byte limit (nested zip bombs); `load_tables` now refuses an archive inside an archive
  (`nested_archive_refused`) and every member shares one decompressed-byte budget. (2) A profile could give a data role
  (`listing`, `published_rate`) to a section that had no records, and any error inside `run_intake` escaped; skipped sections
  now only take informational roles, listing roles must exist in the loaded tables, and any internal error returns a held
  report (`internal_error`). Guard: test_intake_tables (zip cases) and test_intake_run.
- ERR-014 Real-data run of the multi-format intake exposed three defects the unit tests had missed. (1) The CSV sniffer counted
  raw commas per line, so any CSV with quoted commas ("Satellite, Ahmedabad") was classified as plain text and never parsed;
  it now reads the first records with a real CSV parser (quotes and quoted newlines) and checks consistent field counts.
  (2) Parity between CSV and XLSX failed on 160 prices because the producer's float noise (`11100000.000000002` vs
  `11100000`); numeric comparison is now relative (1e-9) and intake rounds inputs to 6 decimals so noise cannot move a
  rounding boundary (3937 vs 3938). (3) `bathrooms` "2.0" vs "2" differed between formats; it is now a canonical bounded count like bhk.
  Guard: test_sniff (3 cases), test_intake_tables, test_intake (noise and bathrooms), test_intake_run (same cleaned output
  from CSV, JSON and XLSX). Real files: CSV, JSON and XLSX of the 2026-11-25 export give identical cleaned listings.
- ERR-013 Security review of the intake cleaner (2 findings, fixed test first). (1) A bedrooms/price/area value written
  in exponent form (`1E+999999999`) passed `to_decimal` and was expanded by `format()`/`int()` into a huge string: `to_decimal`
  now accepts only plain digits with one optional decimal point (no exponent, sign, NaN, Infinity), values are bounded
  (price/area below 10^15, BHK up to 50, invalid BHK flagged `bhk:invalid`), input text is capped at 512 characters and the
  title BHK regex is bounded. (2) Third-party text starting with `=`, `+`, `-` or `@` could run as a spreadsheet formula
  when the cleaned CSV is opened in Excel: every free-text output column now gets a leading quote. The already-emailed
  cleaned file had no such cells and regenerates byte-identical (sha256 9ecf79d1...). Follow-up: the first fix missed `source_platform` and `source_family`, so the sanitiser now escapes every column except an explicit set the code generates itself. Guard: tests in test_intake and
  test_numbers.
- ERR-012 Independent code review of the normaliser, projector, export and Jantri tracker (8 findings, all fixed
  test first). HIGH: one malformed snapshot (`"NaN"` cost, `"3 months"`, non-numeric id, huge exponent) raised and
  aborted the project backfill; `_money` now rejects non-finite, negative and oversized values, counts go through
  `_int`, and each row is guarded (`failed` counter). MED: free text in the daily export was not redacted (now passes
  `redact_contacts`); PAN and Aadhaar patterns missed non-ASCII digits (built from the all-Nd class; Aadhaar first
  digit checked after conversion); unit rows truncated 2.5 BHK to 2, kept a source zero carpet area and an unredacted
  raw label; Jantri marked a taluka `done` when the expected select was missing (now `failed`). LOW: words such as
  "decade" parsed as months (full names and abbreviations only); a phase-only name lost its key; `Area.value` stayed 0
  on a source zero. Guard: tests in test_project_gujrera, test_gujrera_export, test_redact, test_periods,
  test_names, test_area, test_jantri.
- ERR-011 NHB FY24 city HPI export had 41 cities and 3 wrong rows (Ahmedabad 125.20 vs 203; found by the
  Atlas session). Root cause (evidence: page dump of the 2023-24 report, pp.349-356): the extraction began on
  p.352, so it skipped the first 12 cities of Annexure III (it starts at the bottom of p.351), and p.353 holds
  the start of Annexure IV (market prices, under construction), whose rows were parsed as if they were
  Annexure III. Fix: split the pages at the "Annexure III" / "Annexure IV" markers before parsing; FY24 is now
  50 cities from pp.351-353 and Ahmedabad Mar-24 is 202.95. Guard: exports carry a `table` and page-range
  `source`, and a `cross_report_check_vs_next_FY_mar` column compares each FY Q4 with the next report's Mar
  value (50/50 within 0.49 points). Rule: a table's page range is set by its title markers, never by the
  page the title search first hit; the in-report YoY check only proves arithmetic. The extractor lives in the
  session scratchpad, not the repo, so there is no pytest guard yet: promote it into the repo with a fixture
  if NHB extraction becomes recurring.
- ERR-010 Fable REVIEW of the format layer (all fixed, test first): zero-card drift was invisible; Hindi/Gujarati
  relative dates used the wall clock; a per-sq-ft marker discarded an explicit total; Arabic-Indic and
  astral-plane digit phones were not redacted; the sandbox leaked a live worker on cancellation; the JSON-LD
  fallback accepted generic Product/Offer pages and hid selector breakage; replay handled one URL per
  snapshot, resolved before redoing and replayed drift rows with the same broken selectors; blocked runs
  could become the drift baseline; retraction deleted before quarantining; header detection picked a narrow
  banner row; HTML fragments and BOM-less UTF-16 were misclassified; unsupported content was dropped without
  a quarantine row; invalid JSON for the GujRERA adapter returned silence; the repaired-JSON cap was unwired.
- ERR-009 `orjson` turns integers beyond 64 bits into floats (`1e30`), silently losing precision on IDs.
  Found by `test_integers_beyond_64_bit_still_parse`. Fix: text with 19+ digit integers goes to the stdlib parser.
- ERR-008 Fable PLAN-gate (format layer): two central promises were false against the code at the time
  (`nothing raises`: pdfplumber errors were uncaught and would crash a run; `replay from original bytes`:
  snapshots hold redacted decoded text). Fix: total extraction (`ExtractFailed`), process sandbox, three
  separate runner boundaries with quarantine, documented replay limits.
- ERR-007b `str.join` over an async generator and unapplied patch replacements after reformatting were
  caught by tests, never shipped.

- ERR-007 Fable REVIEW-gate findings (all fixed, each with a failing test first):
  `queue.url` stored contacts (now refused, counted in `urls_refused`); jitter could undercut the 3 s
  floor and robots Crawl-delay (jitter now only adds); a transient robots failure marked the whole
  frontier dead (new `robots_unavailable` stop kind); no cross-process politeness and `extend()` unused
  (per-source advisory run lock + lease heartbeat); decision file was not cross-checked against the
  source (id, rate, contacts, dates, path escape); probe budget counted reservations not hops (one
  redirect max in probe); stop could not interrupt a long limiter wait; split/tag-separated phones
  missed; log extras not cleaned; UTC/local day mismatch in `status`; robots comment stripping could
  swallow rules (now mirrors parser line splitting, comment-only files deny); migration unlock masked
  errors; schema name interpolated into SQL; stale `running` runs; unbounded discovery depth;
  retention not implemented (`prune` command added).
- ERR-006b Commits made while a test was failing (twice) because `set -e` and pipes did not gate the
  commit. Process fix: gate commits on `make check > file && git commit`.

- ERR-006 `redact_contacts` raised on `&#xFFFFFF;`: `chr()` out of range. Fix: whole-run decode with
  digit-length guard. Guard: tests/test_redact.py out-of-range and 5000-digit cases.
- ERR-005 Security review findings (robots held a DB connection during network I/O, size cap after full
  read, unbounded parsed cache; URLs with contacts stored raw; encoded/obfuscated contacts missed; parsed
  fields, keys, numbers, request paths, logs and failure reasons not redacted; truncate-before-redact).
  Fix: streaming capped robots download with deadline, per-host in-process lock; redaction at every
  persistence boundary (`redact_fields`, `clean_reason`, `Frontier.fail`, log formatter). Guard: tests in
  test_robots, test_snapshots, test_redact, test_records, test_runner, test_logging, test_frontier.
- ERR-004 Record uniqueness ignored the URL, so identical pages under different URLs collapsed to one
  record. Fix: unique on (source, url, snapshot, adapter version, ordinal). Guard: test_records.
- ERR-003 Robots cache stored `(status, outcome, body)` unpacked in the wrong order: CheckViolation.
  Guard: test_robots (14 cases).
- ERR-002 A killed worker's in-flight URL stayed leased for 300 s. Fix: configurable lease (default 120 s).
  Guard: tests/e2e kill -9 resume.
- ERR-001 Commits made while lint failed: `make check | tail` hid the exit status. Process fix: no pipes
  around check commands before commit, or `set -o pipefail`. Two follow-up fix commits record it.
- ERR-002 (2026-11-26) Surat phone first screen showed two "0 areas" KPIs and the zero-area tabs again (live afcd9f9).
  Cause: in web/app/boards-mobile.css the city-only map card shared one comma selector list with the zero KPIs and
  tabs; changing that list's body from `display:none` to `order:2` un-hid all of them. Fix: separate rules (cbd684a).
  Same deploy: the new "Bedrooms" hero link wrapped at 320px (158+10+117 > 272px row) and pushed Bopal's first KPI
  below the consent bar; now a 44px "BHK" link with an accessible name. Guard: tests/e2e/first-screen.spec.ts
  (Surat + Bopal at 320-390), caught on the first live run. Lesson: never edit the body of a shared selector list.
- ERR-003 (2026-11-26) Full live QA on 7d75f7f: 14 of 77 failed. 4 = runner network drop (ERR_NETWORK_CHANGED), rerun.
  Surat: heat-map table "0" listing cells matched the zero-KPI guard -> shown as "none". GIFT City (has zones, so the
  area branch) drew an Ahmedabad-centred map with 0 of its zones plotted -> no map when nothing is plotted, a plain
  note instead; area maps centre on their own city's point. tiles-and-status: the no-basemap test forbade any
  "OpenStreetMap" text, but heat-map point positions are OSM data and keep their credit -> test checks the basemap
  credit string. OPEN, pre-existing since the board redesign (2026-11-25), not from this batch: home "/" has no map
  attribution block and board price cards lack the "About this range/status" disclosure (tiles-and-status 73/84/102);
  carried into the JobLens rebuild plan (ChartCard disclosure). Also tiles-and-status:33 (360/1440): its basemap-fallback
  part passes since b951f28; it then drives the pre-board locality explorer (map/list toggle, "Search localities"), which
  the boards no longer render on /gujarat/ahmedabad. To be rewritten against the rebuilt City page, not deleted.
- ERR-004 (2026-11-26) One HTTP 500 on /gujarat/surat during deploy 4a280b8 (probe 11:24:32Z). Cause: deploy.sh's
  `docker compose up -d` recreated the api container (started 11:24:33Z) while the web server was serving; apiGet made one
  fetch and threw ApiUnavailable on the refused connection. Fix: bounded retry in web/lib/api.ts on a refused connection or
  502/503/504 only (delays 250 ms, 600 ms; 3 attempts); a longer outage still throws (500, no stale data). Guard:
  tests/unit/api-retry.test.ts (red before, green after) + the deploy probe. Longer term (open): health-checked web/api
  rollout instead of in-place recreate (blue/green plan in the later queue).
- ERR-005 (2026-11-26) Restyle d59019e regressed phones: (a) board header 157px at 320-390 (cap 110): the nav was made to
  wrap to a 2nd row and the Preview pill shrank to an empty 24px; (b) CLS 0.23 on Slow 4G at 360: the late Hanken Grotesk
  swap from a wider generic fallback re-broke lines. Fix: one scrolling nav row with a fade cue + focus-scroll handler
  (every link reachable by Tab), pill full-size or hidden <=340px; Latin-only font preload + metric-matched "Hanken
  Fallback" (size-adjust 99.88%, ascent 100.12%, descent 30.34% from the font's own metrics). Local Slow 4G: CLS 0.0009
  home / 0.0003 Bopal. Guards: first-screen.spec, perf-boards.spec, visitor-matrix "board header" (Tab reach, one row).
- ERR-003 CLOSED (2026-11-26): "About this range" disclosure restored on board price cards (components/atlas/PriceAbout:
  city type tiles, area and Gujarat price sections; India has no price card). tiles-and-status 84/102 no longer fixme.
- ERR-006 (2026-11-26) Live c829cb4: React #418 hydration error on "/" only (Codex QA). Cause: an SVG <title> in the
  borrowing card had mixed text children (`No weekly reading for {days} days`); React 19 handles <title> specially and the
  server and client output differed. Fix: single template-string child. Guard: visitor-matrix "no page errors" on 5 pages
  (pageerror listener set before goto). Lesson: SVG <title> children must be ONE string.
- ERR-007 (2026-11-26) Saved dark theme ignored on board pages (Codex): the server rendered <html data-theme="light">, and
  React reset the attribute on hydration ~1.5 s after the init script had set it to dark; the boards also had no toggle.
  The old test checked only at DOMContentLoaded. Fix: no server-side data-theme; the init script sets the saved theme or
  light before first paint; ThemeToggle in every board header. Dark audit fixes: coverage-strip ink on gold/teal, Budget
  Lens ink on its gold card and its column headers, unit-supply coral, lens buttons themed, map boundary/no-data tokens
  (--pv-line, --pv-none-*), dark --s1/--s2 lifted off the map background. Guards: theme matrix re-checked after hydration
  and a hard reload on 4 pages, toggle round-trip, axe colour-contrast on 5 pages x 2 themes.
- ERR-008 (2026-11-26 14:13 UTC) deploy/sync.sh copied 24192bc source + REVISION to ucrscraper, then deploy.sh refused
  (14:00-23:00 UTC agent window). Live kept running 082fed1 (web container started 13:44), but the host's REVISION claimed
  24192bc. Fix: sync.sh applies the same window rule BEFORE copying anything (FORCE_IN_AGENT_HOURS=yes overrides, as in
  deploy.sh). State until the next deploy (after 23:00 UTC): host source = 24192bc staged, containers = 082fed1.
- ERR-009 (2026-11-26) The "Load interactive map" button was absolutely positioned over every SSR map preview (bottom-left,
  z-index 2). On the India maps it covered Tamil Nadu and Kerala and swallowed clicks on their state links, with and without
  JS, at 320/390 (Third Eye QA; reproduced: 8/8 e2e fail with "loadmap intercepts pointer events"). Fix: the button lives in
  a reserved row BELOW the map (.maprow, min-height 48px, a hint replaces it after load, so no layout shift). Guard: e2e
  "RERA map preview @320/390 JS/no-JS: Tamil Nadu/Kerala opens its page before the map loads".
- ERR-010 (2026-11-26) Stale map e2e: layer-keyboard (radio group) and all of map-layers drive the IndiaExplorer/GujaratExplorer
  layer UI, which no public route renders since the board redesign (/india 308 -> /, /gujarat = State board). Live 082fed1
  fails them identically, so not a regression. Skipped with the reason (not deleted). The two focus-handoff tests are scoped
  to [data-india-map] (home now has two maps). The 390 map-card test now asserts the load button sits below the map box,
  inside the card, over no preview link, and re-measures the frame after load (focusing a below-map button scrolls).
  Open debt: IndiaExplorer/GujaratExplorer are unrouted components; remove or re-route in a later change.
- FINDING-011 (2026-11-26, resolved (layout only); wording decision confirmed by session instruction) Consent bar covers 35% of a 320x568 phone (198px) and 19-22% at 390x844 on first
  load (measured on local 1d5fb58, home and Paldi). It stays usable (Accept/Reject/Manage, 44px buttons). Shrinking it means
  shortening or collapsing the pre-choice privacy disclosure, which is a consent-wording decision, so it is NOT changed
  silently. Options for Nash: (a) a one-line summary plus a "What we record" toggle keeping the full text one tap away;
  (b) keep the text and trim only padding (~16px gain).
  RESOLVED (layout only, 2026-11-26): option (a) built after the session instruction "FINDING-011 can be addressed with
  layout/presentation adjustments that preserve all privacy wording ... a clear expand path". Wording unchanged and fully
  in the DOM. On phones the text is clamped to 2 lines with "What we record" (aria-expanded; labels swap in CSS, no
  pre-hydration text rewrite). Keyboard focus on a clamped link expands it (delegated focusin, no :has()). A ResizeObserver,
  re-attached in sync(), keeps --consent-h in step so the footer stays clear. Measured at 320x568: 198px -> 136px collapsed,
  230px expanded. Note: the Privacy notice and cookie list links sit inside the clamp until expanded or focused.
- ERR-012 (2026-11-26, release 5) Home search problems on phones:
  - Below the fold: the search sat under the four KPI tiles and the consent bar (y about 848 at 390x844). Fixed: DOM order on phones; on screens of 360px or less the search comes straight after the h1. html `scroll-padding-bottom` follows the consent height.
  - Truncated placeholder: "Search a state, ci…". Fixed: now "Find a place".
  - No keyboard focus ring: the input has an inline `outline:0`. Fixed: the form shows a ring on `:focus-within`.
  - Guards: e2e checks first-screen clearance at 320x568, 320x800 and 390x844, focus into view with consent collapsed and expanded, that the placeholder fits, and that the focus ring shows.
- ERR-013 (2026-11-26, release 5) The phone header nav had no accessible name and no reliable "more links" cue. Fixed: it is named "Site sections". A `data-more` fade and a "›" cue (hidden from screen readers) show only while links remain to the right.
- ERR-014 (2026-11-27) platform tests: `tests/test_schema.py` run BEFORE `tests/test_publish.py` makes two publish tests fail
  (`test_changing_one_bopal_observation_changes_only_bopal`, `test_locality_without_a_matched_project_is_unknown_not_zero`). Found
  while checking migration 0054; it reproduces on the committed HEAD without 0054, so it predates it. The normal alphabetical order
  (`make test`: publish before schema) is green (1032 passed on 2026-11-27 earlier), so CI is unaffected. Root cause not yet found
  (test_schema leaves shared-DB state that publish reads). Not a product defect; run the files in default order or fix the leak.
  RESOLVED (2026-11-27): root cause = tests/test_schema.py's module fixture commits (autocommit) entities with fixed ids (1, 77, ...), four areas and
  two source_registry rows into the SHARED test DB and never removed them, so a later test taking id 1 from the sequence hit `duplicate key ... entity_pkey`.
  Fix: the fixture now yields and deletes everything it created (children first, FK-safe). Guard: both orders (schema,publish and publish,schema) pass: 53 passed each.
- ERR-015 (2026-11-27) warnings carried as debt (Nash: "no meaning of taking them along"): all fixed at the root. Impeccable: sponsor label 10px -> 11px, search placeholder lighter
  (#C3CFDB), headings balanced, ad slot inside a card is a divider (not a nested card), chart axis text scaled so it renders >= 11.5px on a phone (it drew at about 8px in a 640-wide viewBox),
  the intentional "no records" hatch recorded as an Impeccable ignore with its reason. Platform: psycopg_pool `open=` explicit in the two tests, `httpx2` added to the dev group (Starlette's TestClient deprecation).

- ERR-016 (2026-11-28) release gate counted only first-try passes: bedf072's live suite exited 0 (139 passed + 1 flaky + 10 skipped) but `ATLAS_MIN_PASS=140` compared against the "passed" line only, so the receipt ended `gate_failed` and the next chained release refused. Root cause: Playwright prints "N passed" and "N flaky" (passed on retry) on separate lines and the runner read one. Fix (runner + deploy/oneshot_release.sh): a flaky test counts toward the floor, is written to the receipt (`FLAKY accounting: ...`) and is capped (`ATLAS_MAX_FLAKY`, default 3; above it the gate fails). Skipped tests still do not count. The floor is NOT lowered.
  The flaky test itself: "Ahmedabad city pilot @320" waiting up to 20 s for the all-areas "Show all" button on the first attempt; the retry passed. Live timings at the time were normal (city page first byte about 1 s, total 2-4 s; /districts/ahmedabad/supply 1.3 s), so the likely cause is a slow hydration of the 860 KB page at 320 px while the 4-worker suite loads production. Watch: if it recurs in 2 more releases, raise the wait with a hydration marker (a `data-hydrated` attribute set on mount) instead of a longer timeout.
  ERR-016 root cause found (2026-11-28, release 105230Z: city pilot flaky on 3 of 3 viewports + 1 failed): the new e2e tests dismissed the consent bar with `.click().catch(() => {})`. When the bar had not rendered yet the miss was swallowed, the bar appeared later at the bottom, and it covered the "Show all" / sort buttons, so Playwright's click kept timing out (2 s per try, 20 s in total) until the retry happened to dismiss it in time. Measured single-worker the live page is interactive in about 3.5 s, so it was never slowness. Fix: wait for the bar and click it (as every older test does). Guard: the flaky cap (3) in the release gate now reports it; a swallowed `.catch` on the consent click is no longer used in the suite.
  ERR-016 CORRECTED root cause (2026-11-28, from the saved page snapshot of the failed run): the page was fine and the table WAS expanded. The test's retry loop clicked "Show all", counted rows immediately (before React re-rendered), failed the count, then re-ran the loop: the button now read "Show the first 20 only", so `getByRole(button, /Show all/)` never resolved and the click waited out the 20 s. It passed only when the render beat the count. The consent-bar race above was a real but separate weakness (kept fixed). Fix: the loop is idempotent (click only if the button exists) and uses a web-first `toHaveCount`. Lesson: read the failure artifact (error-context.md) before theorising; two hypotheses were wrong.

- ERR-017 (2026-11-28) OPEN (cause of the DEV mismatch found and fixed 2026-11-29 IST; the intermittent PRODUCTION #418 is NOT proven to be that cause): intermittent React #418 (hydration mismatch) on `/` during release 135335Z's live suite: visitor-matrix.spec.ts:606 failed twice at ~14:17 UTC and passed on the third attempt. Before the city merge (~14:28 UTC), so not caused by it. Not reproduced: 33 fresh loads of `/` at 390/1440 and 12 SSR fetches (byte-identical HTML) were clean; the 339-test run of 46c40a5 had it green. Evidence lost: the failing run's error-context.md was overwritten by my own probe run. Status: OPEN, not cleared. Instrumentation shipped (46c40a5): the test now reports x-nextjs-cache, age, etag, cache-control and time when it fails. Next step on recurrence: read that line first (cold or revalidating render vs real mismatch), then diff the SSR HTML against the hydrated DOM with a non-minified build. Do not close on a green rerun.
- ERR-018 (2026-11-28) release wrapper lost its supervision: my `pkill -f "oneshot-fast.sh ..."` matched my own shell and killed the wrapper while its `sync.sh` child kept deploying (c079604). The START line had also recorded an invalid 38-character rollback SHA because the runner never validated it. Fixed: all three runners now refuse a rollback that is not a commit in the repo or not the live revision, before anything is copied (deploy/test_oneshot_release.sh: malformed 38-char SHA case). Lesson: never `pkill -f` a pattern that appears in the calling command; wait on an exact PID. Honest receipt: reconcile-c079604-*.txt.

  ERR-017 UPDATE (2026-11-29 IST; dev probes run 00:41-00:55 IST = 19:11-19:25 UTC on 28 Nov): a 42-load dev probe (default, dark, India/US timezones, 390px, reduced motion; dev server so React prints the diff) showed "A tree hydrated but some attributes of the server rendered HTML didn't match the client properties" on 42 of 42 loads of `/`. The full diff names `<nav aria-label="Site sections">` under MainBoard with an extra `data-checked=""`: the inline head script in app/layout.tsx set data-checked / data-more on every `.tpl-board header nav` at DOMContentLoaded, BEFORE React hydrated. Fix (not suppression): the marker moved to a client effect, components/NavOverflowCue.tsx (same attributes, same CSS and listeners, re-marks after client navigation); the layout script keeps only the focusin scroll. Verified: the same 42-load dev probe after the fix = 0 messages on 42 of 42 loads and 0 on /, /gujarat, Ahmedabad, Bopal and the dataset page; the existing nav e2e (390/320 JS, 390 no-JS) passes; tests/unit/nav-hydration.test.ts forbids the head script touching those navs again. STILL OPEN: React's production build does not report attribute mismatches, so this dev finding may be distinct from the intermittent production #418 (text/element mismatch) seen at 14:17 UTC on 28 Nov. Close only after (a) a production-build probe and a live browser check show zero #418 and (b) the next suites and real traffic stay clean; the hydration test already records cache state/age/etag on failure.

  ERR-017 OBSERVATION WINDOW (2026-11-29 IST, read-only; ERR-017 stays OPEN): saved evidence from the three releases after the dev fix, 21:20 to 21:58 UTC on 28 Nov (02:50 to 03:28 IST), all against production. (1) b448b9a full live suite, 363 tests, 352 passed + 1 flaky + 10 skipped: the five `no page errors (hydration included)` tests (/, /gujarat, /maharashtra, /gujarat/ahmedabad, /gujarat/ahmedabad/paldi) passed with no pageerror and no console error; the only retry was `Ahmedabad area finder @320 keyboard-typed name` (rows not yet filtered after typing "pal"), which is a typing-before-handler-attached timing race, not a React error. (2) 1f3b1a0 (3 tests) and cd95b90 (4 tests): no pageerror or console error, including the new /datasets/gujrera-pipeline and city pages. (3) Production web container logs, last 3 h: 0 hydration/#418/digest lines (a client-side #418 would not appear in server logs anyway). **Gap:** there is no client-side error telemetry (no error beacon, no table), so "absent from the suites" is the only evidence; that is about 400 page loads, a window too small to call an intermittent error fixed. Not closed. If #418 recurs: use the cache headers now in the test failure line and reproduce on a production build (not dev) at the failing URL/viewport/time-zone. Candidate regression guard (not built; needs a reviewed privacy-safe design): a rate-limited `window.onerror`/React `onRecoverableError` beacon carrying only error code, route and build id.

  ERR-017 ROOT CAUSE FOUND (2026-11-30 IST; still OPEN until production shows zero over a large sample). Evidence: the production js_error beacon (analytics.event, event_type js_error) already held 35 React #418 events since 25 Nov (34 headless-Chrome test/monitor traffic, 1 real visitor on `/`), so the "no telemetry" gap above was wrong. A 200-load probe of production `/gujarat/ahmedabad` showed #418 on 32 (16%); `/privacy`, `/`, `/gujarat`, Bopal and Surat were clean (0/300 and 0/20 each). A dev server reproduced it on the city page 10/25 with React's diff pointing at the hero section. Bisect: removing the async server component `GujaratListingsLink` (heroNote) from the hero took it to 0/25. Cause: an async server component that suspends inside the board hero races hydration (streamed markup vs hydrating tree). Fix 1 (439f1e4): the page awaits the glance and passes a synchronous `GujaratListingsLinkView`; production probe afterwards 5/150 (3.3%, down from 16%). Fix 2 (0ad7c99): `lib/settle.ts` resolves the remaining async server components (HeatDotMap, the non-compact listings link) before they enter the city and state trees. Regression guard: the production probe (150 loads of the Ahmedabad page, expected 0) is part of the release check; a unit/e2e guard that no board prop is an unresolved async element is the next step. Probe script: scratchpad probe418.js (Playwright, fresh context per load, counts pageerror/console #418).
  ERR-017 PROBE after 6981040 (2026-11-30 IST, 16:30-17:30; stays OPEN): production still shows #418 on 2-5% of fresh loads: /gujarat 2/60, 3/55, 4/100, 1/100 with /api/v1/ads blocked; /gujarat/ahmedabad 2/60; Bopal 0/60. NOT reproducible off production: dev 0/80 (also with 6x CPU throttle), local `next build` + `next start` 0/140 (also with 150 ms/400 kB/s network throttle). SSR HTML is byte-identical across 8 fetches, and the hydrated DOM after an error equals the SSR DOM (text and structure, only post-hydration data-ready on the consent bar differs), so the visible page is correct; cost is a full client re-render. Blocking ads did not clearly remove it (1 vs 4 of 100, inconclusive). Next: ship the privacy-safe onRecoverableError beacon (code, route, build id) so production can say which boundary fails; do not close before that sample is clean.
  ERR-017 BEACON (2026-11-30 evening): the js_error beacon now carries `mut` on hydration errors: the tag.attribute names (max 8, unique, names only, no values or text) that something other than React changed before hydration, recorded by a head MutationObserver. Query: `select props->>'mut', count(*) from analytics.event where event_type='js_error' and props->>'err' like '%418%' and not is_bot group by 1`. Baseline to subtract: html.data-theme, html.data-consent, div.data-ready (consent bar), nav.data-checked. Still OPEN until a clean sample.

- ERR-019 (2026-12-07 IST) release 6c43d0d (console parity) failed its canary and rolled back automatically to 30b2172: `next lint` rule `@next/next/no-html-link-for-pages` flagged a plain `<a href>` to a console route in AdminAds.tsx. The vitest unit gate does not run lint, so it passed. Fixed with next/link (720df43) and re-released. REGRESSION GUARD: run `npx next lint` and `npx tsc --noEmit` in /root/wt-release/web before any release that touches web/components (done by hand each release since; add to the release gate if it recurs).
- ERR-020 (2026-12-08 IST) signed-in console QA found three defects the unit tests missed: (1) listing-site names (`square_yards`) leaked through admin reads because the masking regex only matched the joined spelling (fixed in dcafe7c, test covers separated spellings); (2) import upload and source mapping rejected the "Source A/B" labels the page shows, because a label holds a space and the id check ran before the label was mapped back (fixed in 2771574); (3) the mapping reply and the write log showed the real source id (fixed in 8a72e6f). Lesson: a unit test with a seeded id of the same shape as production ("drive_squareyards", label "drive_Source B") catches the whole class; QA signed in on production data before retiring an old service. Detail: docs/platform/CONSOLE_PARITY_20261207.md (QA log).
- ERR-021 (2026-12-08 IST) daily full suite red 5-8 Dec (rev af24afb 5/6/7 Dec: 8, 8, 9 failed; rev 720df43 8 Dec: 2 failed, 5 flaky, 433 passed). Diagnosis from the saved logs (/root/atlas-release/full-suite/full-2026120xT0930Z.log): (1) `city template 1 on /gujarat/<city>` and `a board page carries exactly one header` failed 5-7 Dec and were green on 8 Dec after the intervening releases; (2) `city template 2 on /delhi/delhi` fails on 8 Dec with a REAL defect: duplicate id `dc-h` (DelhiCivicBlock's Group label collided with DataCoverage's h2 id); fixed by renaming the Delhi label to `delhi-civic-h`; (3) `vitals /gujarat/surat @360 slow 4G` (LCP/INP, borderline 2.4-2.9 s) is red in every run since 3 Dec: still OPEN, not a regression of the console work. The 7 Dec 09:30Z run is also red for the same Surat vitals. A green full run is still owed. The source switch page also took about a minute with no progress text (UI now says so).

## ERR-022 (2026-12-08): Surat vitals red since 3 Dec (LCP 2.3-2.8 s, INP 200-216 ms)
- Repro: `perf-boards.spec.ts` at 360px, Slow 4G, 4x CPU, cold cache.
- Root cause (measured with a PerformanceObserver on the live page): the LCP element was the consent bar text, not page content. The bar sat last in `<body>`, so it painted only after the whole page streamed (2.1-3.2 s), and at 10,400 px² it outranked the Surat heading (5,390 px², painted at ~1.5 s).
- Fix: `ConsentBar` rendered right after the skip link in `web/app/layout.tsx` (it is `position:fixed`, so layout is unchanged). Release 1e6a0b1.
- Result live: Surat LCP 1.2 s, INP 152 ms; Bopal LCP 1.26 s; home 1.87 s. Vitals + consent specs 20 passed.
- Guard: `perf-boards.spec.ts` stays in the daily full suite. Rule: a fixed overlay must be early in the DOM, or it becomes the LCP.

## ERR-023 — daily full suite red 9 Dec: header-search test strict-mode violation (test-side)
- Repro: full suite 12-09 09:30Z on 1e6a0b1: `GIFT City and a state page carry the same header search` failed (`.b-hs input` resolved to 2 elements); Karnataka district outlines @390 no-JS failed with `page.goto: Test ended` (same run had `ERR_NETWORK_CHANGED` on 2 flaky cases).
- Root cause: since 214b018 (12-07) the shared SiteHeader and the BoardHeader are both in the DOM and one steps aside, so a bare `.b-hs input` locator is not unique. The test was not updated. Karnataka passes alone 2/2 (network blip on the suite host, not product).
- Fix: assert exactly one VISIBLE search (`.b-hs input:visible` count 1), which also guards against a double search appearing. Focused live rerun 3/3.
- Guard: the test itself. A green full run is still owed (next 09:30Z).

## 2026-12-30: www certificate rate limit and web→API "other side closed"
- Repro/evidence: stack Caddy logged ACME 429 for www; its HTTP challenges showed up unanswered in the edge log. Web logged ~49 "fetch failed: other side closed" in 24 h on reused sockets.
- Cause: the loopback-only stack Caddy still declared the public domain (cert); uvicorn closed idle sockets after 5 s (inferred: not reproduced synthetically).
- Fix: public blocks removed from deploy/Caddyfile; --timeout-keep-alive 130 on api/admin/portal. Guard: platform/tests/test_edge_config.py. Live 3134cae.
- To confirm: web log still shows no "fetch failed" after 24 h.
