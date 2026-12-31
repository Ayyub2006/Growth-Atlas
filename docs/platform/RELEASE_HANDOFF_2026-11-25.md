# Release handoff: QA branch to the web/deploy owner (2026-11-25, from the QA/analytics worker)

**This file deliberately names no "latest" or "exact" SHA to deploy.** QA keeps finding issues, so any SHA written here is stale within the hour.
The deploy SHA is resolved and frozen at deploy time (step 1 below), and the active owner records it in the Acknowledgement section.

**Owner (one): agent `a38717cf31a2f2342`**, named by the orchestrator (see "Orchestrator decision" at the end); it owns `/root/pa-web3` and the private preview for this release and must acknowledge a frozen SHA below before acting.

## RELEASE 2 (supersedes the stale lines below where they conflict; written 2026-11-25 23:25 UTC, before any release 2 deploy)
- **UPDATE 01:00 UTC: the live baseline MOVED.** `/opt/realty-atlas/REVISION` is now 693e1534101fd665574722403fec2604ffee2efe (clean), the tip of `platform/plan1` after the release 1 QA fixes (363b8e9 lens geometry, b6b3e21 slot test, e2a8496 INP filter, e1bd8a8 canary, 693e153 Bopal indexability gate). `platform/release` now includes that tip by merge. The rollback REVISION for release 2 is whatever `/opt/realty-atlas/REVISION` reads AT FREEZE (re-read it then; it may move again), NOT c30111f and NOT 030361a. Live schema at freeze is read the same way.
- **Release 1 first deploy:** `platform/plan1` c30111f470ac33d435388a53602d87bdbed748a6 deployed by the release owner at ~23:10 UTC; `/opt/realty-atlas/REVISION` reads it, clean; migration 0040 is applied (`0040_card_unknown_basis.sql` is the latest). So "0040 pending" and "no ranges live" below are history, not state. Release 1's own gate receipts belong to c30111f and certify nothing about release 2.
- **Release 2 = branch `platform/release`:** c30111f plus GIFT City (migrations 0041 `city_district`, 0042 retire the old Ahmedabad GIFT City locality), the growthatlas.in domain config (Caddy, ports 80/443, cert volume), the Growth Atlas brand, state-naming titles, WebSite JSON-LD and og:site_name. It is a SEPARATE SHA with its own full same-SHA gates; no release 1 receipt may be reused.
- **Single owner for release 2:** the QA worker session (Sonnet 5.5), named by Nash ("you are the release manager") and confirmed by the coordinator; the release 1 owner `a38717cf31a2f2342` does not deploy release 2. Starts only on the coordinator's explicit "release 1 finished" message.
- **Baseline for release 2 (read-only, 23:13 UTC):** REVISION c30111f clean; latest migration 0040. Pre-0040 reference (22:57 UTC): Ahmedabad 80 known and 0 ranged, `project_locality` 2,734, old GIFT City area 112 held 2 false matches (Shree Hari Gift City, Hanspura: entities 21887 and 32276). The release 2 rehearsal must be run on a copy of the LIVE database (post-0040) and report before and after: Ahmedabad localities known (expect 79) and ranged, `project_locality` rows, GIFT City city and zone counts, and confirm the two Shree Hari projects are in neither GIFT City nor any new city.
- **Backup for release 2:** the 22:57 dump (`pre-release-20261125T2257Z.dump`, 12,597,468 bytes, `pg_restore -l` exit 0) is the PRE-RELEASE-1 state and must NOT be used to roll back release 2 (it would drop release 1's 0040 and republish). A FRESH `pg_dump -Fc` is required immediately before the release 2 deploy, with `pg_restore -l` exit 0 and a non-empty list recorded here BEFORE migrating.
- **Rollback scope for release 2:** it covers 0041 (new table `city_district`), 0042 (data moves: aliases of the old Ahmedabad GIFT City locality deleted, its entities unplaced, `retired_locality` rows, DELETE grants on `locality_card_calc` and `locality_supply_calc`, backup table `retired_gift_city_backup`) and the republished cards and project assignments. A CODE-ONLY rollback cannot undo 0042's data moves: the schema stays and the old locality stays hidden. Full rollback = restore the fresh pre-release-2 dump into a clean target or with `pg_restore --clean --if-exists`, then redeploy the REVISION read at freeze (693e153 as of 01:00 UTC). A lighter, partial undo is possible from `retired_gift_city_backup` (re-insert aliases and entity area ids) but is not the supported path.
- **Public switch:** deploying the domain branch with ports 80/443 open IS go-live (the Caddy host serves regardless of `PUBLIC_LAUNCH`). Order: tests green on the exact SHA, rehearsal, fresh backup, deploy, `launch_check.sh` READY, then firewall last, then TLS, `/healthz`, outside `/admin` 403, redirects, real-browser QA.
- **Acknowledgement for release 2** (fill at freeze, on branch `platform/release-ack-2`, so the frozen SHA does not move): owner; rollback REVISION (read at freeze; 693e1534101fd665574722403fec2604ffee2efe as of 01:00 UTC); fresh backup path, size and `pg_restore -l` exit; frozen 40-hex SHA; UTC time.

## Status (as of 2026-11-25; NOT a schedule)
- **Owner and database step: decided by the orchestrator (see "Orchestrator decision" at the end of this file).** Agent `a38717cf31a2f2342` is the deploy owner for this
  release (scope widened), resumed by a scheduled orchestrator trigger at 23:07 UTC; it still must write its acknowledgement below with the frozen SHA before merging,
  deploying or testing. Earlier text in this file that says UNASSIGNED is superseded by that section.
- Preview REVISION and the receipts under `web/perf/` describe an OLDER commit than the branch tip (030361a at the last read). They certify nothing
  about the tip.
- Public launch stays blocked until a complete same-SHA pass.

## Current state of the code at the branch tip (as of 2026-11-25 20:10 UTC)
- Pricing: observed minimum to maximum of every usable asking price, widened 15% each side; no ratio, rank or percentile exclusion; one price gives a range; ranges are never a single number.
  Cues: "indicative" (limited data or area measure not stated) and "wide range" (spread above 6x). Prices with no stated area basis form their own bucket.
- End-to-end audit fixes (commit bb09bfe and the two after it): typed prices (a locality whose only range is a house or plot range leads with that range, type named, and is indexable and in the
  sitemap); index-only city pages and lean non-Gujarat state pages (search no longer 404s); search finds states and India, with distinct options for a state and city of the same name; the state sitemap
  lists every indexable state page; the hydration warning, focus loss when the map replaces the Load button, and focusable table wrappers are fixed. Details: `docs/FEATURE_LEDGER.md`, audit section.
- New browser specs the release owner should expect in the full suite: search-urls, state-pages, sitemap-states, a11y-regions, house-slots-compact, locality-findings, locality-list-mobile,
  ranking-scroll, map-layers, layer-keyboard, visitor-copy. Some need the real API behind the web app (search-urls, state-pages, sitemap-states).
- Deliberately NOT done before the gates (they change first-screen height or need backend work): compact mobile first screen, price-range display emphasis, "What changed" from one import,
  plot-size bands.

## Rehearsal on a throwaway copy (2026-11-25 19:00 UTC; production untouched)
A `pg_dump` of the preview database (13 MB, taken read-only) was restored into a scratch database, which was dropped afterwards. On that copy the standard `atlas-platform migrate-db`
applied 0040 and `atlas-platform publish` ran in under 9 seconds with exit 0 (80 localities). Result with the current code: **63 of 80 Ahmedabad localities get at least one range**
(117 range cards, all in the unspecified-basis bucket; 123 unspecified-basis cards stay Tracking as there is no price), no range has a missing or zero low edge. Examples: Bopal flats
Rs 2,200-14,200 (about 6.5x top to bottom after the 15% widening, raw spread about 4.6x, so it carries the plain "indicative" cue; only spreads above 6x get a "wide range" cue), Bopal houses 5,600-19,900, Bopal plots 7,700-17,300; Sanand plots 200-10,400 ("wide range"); Dholka plots 300-500. On the same copy a scratch API served the real data to the web app: the Bopal locality page shows "Bopal has project counts and an asking-price range" with Rs 2,200-14,200/sqft and an
"indicative" cue, and the Budget lens API returns size ranges (Bopal Rs 75 lakh: 520-3,410 sqft; Dholka plots 300-500 per sqft). This is evidence the standard deploy step will work on real data,
not a same-SHA gate. The copy and its scratch API were removed.

## Review state (as of 2026-11-25 17:55 UTC; update before the window)
- Fable reviewed the range work 5564283..44eb596 and returned REVISE. The fixes are bf0b5eb (zero low edge, neutral public reason codes, cues, no `families_used`,
  `lock_timeout`) and 6650aab (observed min-to-max rule: outlier filter from 5 listings; its 5% trim from 20 was dropped in the follow-up commit). The coordinator ruled that no further Fable pass is needed
  on c4e96df and 6cc5add (UX: compact empty ad slots, locality findings, map focus fix) because tonight's gates cover them. The 5% trim at 20 or more listings was dropped, and the median/3..x3 filter is ALSO removed on this branch after a real counterexample (Sanand plots, unknown basis: `drive_squareyards` and `square_yards` share one origin family, so `family_span` sees 19 listings with median about Rs 4,167 per sqft; the ratio rule alone drops the three cheap, valid large-area rates 328/337/549 and keeps the 8,961 high, narrowing the expanded span from about Rs 200-10,400 to about Rs 1,400-10,400). Rule here: the true observed minimum to maximum of every usable price, widened 15% each side; only non-prices and unit errors above 1,000,000 per sqft are dropped; a wide spread is flagged, never removed.
- Dev-server test passes (platform: full suite 890 passed, 3 skipped, ruff clean, raw `pytest exit=0` on the code at tip 1ff9f4c or later; 121 to 129 web unit tests; focused browser specs against a real-data throwaway copy) are NOT same-SHA live gates. Nothing here has been deployed or gated on a frozen SHA.
- Owners: deploy owner and database step per the "Orchestrator decision" section (authorization commit 2a24ac1 is on `origin/platform/plan1`, so it is part of any deploy SHA
  resolved from that branch; the owner confirms that with `git merge-base --is-ancestor 2a24ac1 <frozen SHA>` before deploying). The **frozen SHA** below is still blank until the owner
  writes it.

## Historical SHAs (for orientation only; none of these is a deploy target)
- d42e5f9: the `pa-web3` branch head (`platform/plan1-web3`) when QA took over.
- 8281c23, then 7d9266a: earlier QA tips written into previous versions of this note. Later QA commits (ranking card, mobile locality list, false-empty
  fix, launch-check 4 hardening, map notices, ledger entries) sit on top, so the tip has moved past both.
- Migrations: a read-only check at 19:00 UTC of the preview database's `schema_migrations` shows 0038 (applied 10:42 UTC) and 0039 (13:18 UTC) are ALREADY applied; only
  **0040** (the unspecified-basis price bucket) is pending, and applying it plus the republish remains the separate, deliberate step.
- **Range-only prices (commits 5564283 and 44eb596) are NOT live.** The preview still shows "Tracking" everywhere because migration 0040 has not been applied
  and the public cards have not been republished (`publish`); until both run, no range appears. This is the one remaining user-visible gap for the range work.

## Orchestrator decision (2026-11-25 ~18:00 UTC)
- **Deploy owner:** agent `a38717cf31a2f2342`, scope widened for this release. A scheduled orchestrator trigger resumes it at 23:07 UTC.
- **Database step: AUTHORIZED, same runner, preview only (PUBLIC_LAUNCH=false).** Order:
  1. `pg_dump -Fc` backup to `/opt/realty-atlas/quarantine/pre-release-<ts>.dump`, size > 0;
  2. the STANDARD `deploy/sync.sh` → `deploy.sh`, which applies 0038-0040 and runs publish;
  3. no ad-hoc SQL and no platform code edits.
  Rollback: `pg_restore` the dump, then redeploy the previous REVISION.
- **Pricing rule (current, df21a27):** every usable asking price counts: the true observed minimum to maximum, widened 15% each side, with no ratio, rank or percentile exclusion; only non-prices and unit errors above 1,000,000 per sqft are dropped; wide spread is flagged, never removed. (History: 6650aab had a median/3 to x3 filter and a 5% trim at 20+ listings; both were dropped. Nash may override.)

## Deploy-time procedure (the owner does this, in order)
0. **Database step: AUTHORIZED by the orchestrator decision below (preview only, `PUBLIC_LAUNCH=false`), same runner as the deploy owner.** Order:
   a. Record the CURRENT `REVISION` SHA (the rollback target) in the Acknowledgement section, and the schema state: `select name from schema_migrations order by 1 desc limit 3` (at 19:00 UTC
      the latest was 0039; the column is `name`). Only 0040 should be absent; the standard migrate is idempotent.
   b. `pg_dump -Fc` backup (size > 0), then prove it is readable BEFORE any migration, without a pipe (a pipe into `head` hides pg_restore's exit code):
      `pg_restore -l "$dump" > "$listfile"; echo $? ` must print 0 and `[ -s "$listfile" ]` must hold; only then `head "$listfile"` for the record.
   c. The STANDARD `deploy/sync.sh` then `deploy.sh`, which applies migrations 0038-0040 and publishes; no ad-hoc SQL, no platform code edits.
   Rollback: restore into a CLEAN target database, or into the live one with an explicit `pg_restore --clean --if-exists` (plain `pg_restore` into populated tables fails on
   existing rows), then redeploy the recorded previous REVISION. The dump already contains 0038 and 0039, so a restore returns to the pre-0040 schema, which the previous code runs on. After the deploy, confirm 0040 is applied (`select name from schema_migrations where name like '0040%'` returns a row). `deploy/deploy.sh` refuses 14:00-23:00 UTC. After it runs, confirm a locality page and the Budget lens show a range.
1. **Resolve and freeze.** `git fetch origin`, then `git rev-parse origin/platform/plan1`. That full SHA is THE deploy SHA. Write it in the
   Acknowledgement below BEFORE merging, deploying or testing, and stop adding commits. If the tip moves afterwards, the gates start over from the new SHA.
2. **Integrate.** The tip descends from the `pa-web3` head, so it fast-forwards; keep the analytics fixes. Deploy that exact commit; `REVISION` must
   read clean at it.
3. **Gates, all on that SHA:** full browser suite (not a filtered run), analytics e2e, Firefox + WebKit cross-browser, mobile Lighthouse. Run Playwright
   straight to a log and keep the raw exit code (`...> run.log 2>&1; echo $? > exit_code.txt`; a pipe into grep/head hides it). Keep `git rev-parse HEAD`
   and each log beside its receipt under `web/perf/runs/<timestamp>/`. Keep failures visible until each is classified with evidence.
4. `deploy/launch_check.sh` against the same SHA. Checks 4, 5, 7 and 8 must name that SHA (4 needs the geo receipt and reviewed evidence note), complete, pass.
5. Lighthouse: 030361a gave India/Gujarat mobile 94 (< 95) and an incomplete run. Do not relax thresholds. Controlled A/B (with and without the 7.9 KB
   inline analytics script, same SHA, idle host, interleaved) before blaming it. Do not pause or throttle trading services.

Checks 1-4 and 6 were also NOT OK on the preview at the last read.

## Trigger durability and manual fallback
- The 23:07 UTC resume of the deploy owner is a one-shot orchestrator trigger (`2eea748a`) that is **session-only**: per its own tool result it is not written to disk and dies if
  that Claude session exits. It is NOT durable across a restart. Do not read this file as a guarantee that anything will run at 23:07.
- Manual fallback if the session is gone: at or after 23:07 UTC any operator or orchestrator session resumes agent `a38717cf31a2f2342` with a message that quotes the
  "Orchestrator decision" section, or runs its steps by hand in order (record the previous REVISION, backup and `pg_restore -l` check, `deploy/sync.sh` then `deploy.sh`, then the
  same-SHA gates). A persistent systemd timer or cron job is a HIGH-risk system change and was not created here; Nash or the orchestrator would have to approve one.

## Consent-cover physical clearance (2026-11-25 21:20 UTC; FIXED on dev, release-equivalent re-check still owed)

Before the fix, at 360x800 Dholka was -31 px and Asarwa -78 px (long names wrapped the h1 and headline). Fix: a `max-width:400px` block in `web/app/globals.css` tightens h1, headline, price-note and chip type and spacing. No copy, no consent-bar change, jump links keep 44 px targets.

Method: fresh rehearsal copy of the preview DB, scratch API, local dev server, DOMContentLoaded plus 0.5-1.2 s, slack = consent.top - chip.bottom (px, need >= 0).

| Check | Result |
|---|---|
| 360x800 Bopal / Dholka / Asarwa / Gota | +77 / +60 / +60 / +77 |
| 375x812 Bopal / Dholka / Asarwa / Gota | +89 / +89 / +72 / +89 |
| Sweep, all 80 Ahmedabad localities, 360x800 | min +46, none negative |
| Sweep, all 80 Ahmedabad localities, 375x812 | min +68, none negative |
| first-screen.spec.ts (10 tests, dev) | 10 passed, raw exit 0 |

320 px addendum (21:50 UTC, same method, dev server): with the first fix only, 320x800 had one overlap (Sindhu Bhavan Road -10 px). A `max-width:340px` rule in `globals.css` fixed it: 320x800 sweep of all 80 Ahmedabad localities is min +20 px (Sindhu Bhavan Road), none negative; Asarwa +60, Dholka +60, Bopal +77; first-screen.spec.ts 10 passed after the change. 320x700 is NOT a first-screen pass: the bar leaves 519 px, so the chip sits under it on first load on all 80 pages (worst -110 px). An independent probe confirmed that at 320x700 the chip scrolls above the bar after 200 px and the footer clears the bar at page bottom, so this is treated as designed scroll behaviour. The 320x800 numbers are sensitive to settle time and to which CSS was live (another probe saw transient values mid-edit); re-measure the settled state on the preview.

Caveats: dev server, not a release-equivalent preview and not the same SHA gate. The official consent-cover.spec (networkidle) is still not run on a production-equivalent stack; the deploy owner must re-measure Dholka and Asarwa at 360x800 on the real preview. Only Ahmedabad localities were swept; other cities and widths below 360 are unmeasured.

## Acknowledgement (the active owner fills this in before merge, deploy or tests)
Owner (name/agent): (none yet)
Previous REVISION SHA (rollback target): (none yet)
Backup path and `pg_restore -l` result: (none yet)
Resolved and frozen deploy SHA (full 40 hex): (none yet)
UTC time: (none yet)
