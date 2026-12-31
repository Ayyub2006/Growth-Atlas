# Session log

## 2026-11-20
Research (sources, tools, bypass-repo vetting) then built the collection engine test-first (Postgres,
Fable plan gate, 15-task plan). 259 tests incl. subprocess e2e (kill -9, SIGTERM, persistent block).
Live validation on 10 sources. Decisions in docs/DECISIONS.md. Repo prepared for push to
automationsbyelite/PropertyAtlas (private).

## 2026-11-21
Format-resilience layer built test-first after Fable's plan gate (F0 boundaries and sandbox, F1 sniff/decode/
containers/tabular, F2 lenient JSON and embedded data, F3a/b normalisers and gazetteer, F4 typed projection,
fallback selectors, drift, quarantine replay, F5 forward-compatible export). Docs: docs/FORMAT_RESILIENCE.md.

## 2026-11-25
Plan 2 Tasks 6-8: Next.js site from the prototype, brand system (web/DESIGN.md) applied to the admin templates, SEO layer,
Compose + Caddy preview on 127.0.0.1:8088, deploy/deploy.sh (migrate-db, seed, publish), canary and launch_check.
Maps are self-hosted (pmtiles); until /tiles/basemap.pmtiles exists the boundary layer is the fallback.
## 2026-11-26 (late) RESUME POINT: India country page data for growthatlas.com

**Goal:** upgrade the first version of the country page on growthatlas.com with country/state/city data (growth by state, property types, cities). Plan: `docs/INDIA_PAGE_DATA_PLAN.md`. Usage guide for the Atlas session: `docs/ATLAS_COUNTRY_PAGE_GUIDE.md`.

**Done:** v5 drop published (`data-drop-2026-11-26-v5`: Houssed, Square Yards rent/projects, MagicBricks additions, places layer, national reference tables). Since v5, extracted and pushed (NOT yet in a drop): NHB monthly credit series + Sep-2024 state table, RBI urban population / construction GSVA by state, MoSPI Q1 2026-27 GVA, Cushman Q3 office, Knight Frank affordability, RBI Handbook 2026 rates + sectoral credit, RBI SIBC workbook, RBI State Finances stamp duty by state, state-name crosswalk (`scripts/build_state_crosswalk.py`). Latest commit 14962b2.

**Next steps (in order):**
1. MagicBricks expansion crawl (sale run was on its last page; commercial and rent follow; per-source daily_budget 3500). When all three finish: `python scripts/mb_coverage.py`, then `scripts/finalize_collection.sh`.
2. v6 drop: `export_drop.py <new dir> 2026-11-26 --delta --best-parse`, copy `docs/ATLAS_COUNTRY_PAGE_GUIDE.md` and `docs/INDIA_PAGE_DATA_PLAN.md` in, zip data + reference, `gh release create data-drop-2026-11-26-v6 --prerelease` on automationsbyelite/PropertyAtlas, then `export_drop.py --mark <dir> data-drop-2026-11-26-v6`. Nash asked for this send-to-Atlas once MagicBricks is done. Scan new files for phone/email first (digit runs inside sha256 hashes are not phones).
3. Notify the Atlas session: its session name is UNKNOWN (the id used before was this session's own; the only peer seen, `22-d1`, is unconfirmed). Ask Nash for the name; do not message an unidentified session.
4. Before any rate chart: reconcile repo rate (Handbook last change 5.25% on 2025-12-05 vs RBI current-rates page 5.50% in Oct-Nov 2026) against an MPC press release.

**Open gaps:** RERA counts by state (MoHUA tracker link is 404, rera.mohua.gov.in hung in Chrome, dashboard national only; try Parliament answers or ask Nash for a manual save), registrations by state, rental yield by city, other states' locality prices (needs an access decision per portal), infrastructure pipeline, circle rates outside Gujarat.

**Mechanics learned:** RBI document host (rbidocs.rbi.org.in) serves a block page to scripts; RBI publication pages on rbi.org.in carry tables as HTML and ARE fetchable (Handbook 2026 index: `AnnualPublications.aspx?head=Handbook%20of%20Statistics%20on%20Indian%20Economy`, each table `PublicationsView.aspx?id=N`). Files over 10 MB cannot come through the Drive connector: Nash must put them on the Mac (`~/Downloads`). Chrome tool cannot save downloads. Do not use `rm -rf` in commands (denied by policy): export into fresh directories instead. Atlas Data Drive folder also holds `gujarat_real_estate_atlas_complete.xlsx/.csv` from another account with a seller_name column: NOT ingested (personal data rule).

## 2026-11-27 UPDATE: full handover to Atlas published
- **Published (private pre-releases on automationsbyelite/PropertyAtlas):** `data-drop-2026-11-27-v6-full` (consolidated FULL drop: 94 tables, 1,009,110 rows, `load_all.sh`, handover README, country-page guide; rehearsed in Postgres with 0 mismatches) and `import-other-cities-2026-11-27` (85,292-listing snapshot for Chandigarh/Jaipur/Kanpur/Lucknow/Thiruvananthapuram, seller_name dropped, contacts removed). Ledger marked for v6. Latest commit 2270e6e + discovery refresh.
- **Bug fixed:** ERR-019 (GujRERA projection stale: 9,856 fetched vs 3,856 projected; drops had missed ~6,000). Exporter now refuses a stale GujRERA table and checks GujRERA first; finalize runs `project-gujrera`.
- **Redaction:** reference-table contact masking is targeted (`REFERENCE_REDACTIONS` in export_drop.py: named columns and kinds only; the generic helper over-redacted ids and index values). Never apply `redact_contacts` to whole tables.
- **Still to do:** (1) Nash to save `new_platforms_gujarat.json` (40 MB, Atlas Data Drive folder) to `~/Downloads`: process like the other provided files (every row/column, drop seller_name, mask contacts, verify against source) and ship as a delta; (2) MagicBricks rent (running) and commercial (queued after rent via /private/tmp/claude-501/mb_finish.sh: it was skipped once with `vpn_down`) then coverage audit + finalize + small delta drop; (3) GujRERA crawl continues daily (3 s, 3,000/day, ~7,200 pages left) and Jantri nightly (21:00-06:00 IST window, 6,000/day cap, 361 of 22,565 villages done): each later delta needs `project-gujrera` first (finalize does it); (4) Atlas session NAME unknown: ask Nash, do not message unidentified sessions; (5) verify repo rate (5.25 vs 5.50) before any rate chart; (6) RERA by state still blocked.
