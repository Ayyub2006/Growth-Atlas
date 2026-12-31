# Unit supply + planning notices modules (release 3) Implementation Plan

> Execution: inline in the Atlas session (Nash 2026-11-26: no agents). Checkbox steps.

**Goal:** Visitor-facing, source-dated modules built from the GujRERA v3 units/projects and AUDA raw batches already in `raw.file_batch` (ids 13, 14, 17), plus the City board grid fix.

**Architecture:** One migration adds published views over the LATEST matching raw batch (pattern of `published.jantri_coverage`, 0048). Chain: units row `prj_reg_id` -> projects row `rera_no` -> `gujrera_latest.fields->>'reg_no'` (3,856/3,856 join live) -> `entity_id` -> `project_locality.area_id`. Two API routes; boards render stacked bars with a working Table toggle.

**Tech Stack:** Postgres views, FastAPI (`platform/src/atlas_platform/api/routes.py`), Next.js boards (`web/lib/boards/*.ts`, `web/components/tpl/boards/*.tsx`), pytest with `seeded` fixture.

**Spec:** Codex handoffs 2026-11-26 (session transcript) + `docs/platform/REDESIGN_BRIEF.md`.

## Global Constraints
- No re-import: read raw batches by file-name pattern, newest id wins.
- Exact duplicate unit lines (all columns equal) count once (2 lines, 191 units in v3). Other repeats are real lines.
- `units_completed` is never published (every value is 0; meaning unverified).
- Booked share: project-level only. A project's booked = the value once if every line carries the same booked value, else the sum of line values. Excluded and counted when booked > units total, or no booked value. Denominator always shown.
- Coverage label: v3 covers Ahmedabad district only (3,856 of 17,129 registry projects). State board says "Ahmedabad district, GujRERA filings", never Gujarat-wide.
- Small groups are SHOWN (public GujRERA filings, Nash: sparse data must stay useful) with `low_coverage = projects < 5` and the project denominator; the UI labels them "Few filings: indicative". No ranking of low-coverage groups; booked share only when projects_valid >= 5. Unknown (no linked projects) stays absent, never 0.
- Due-year copy: "declared completion year" (filed date), never units delivered.
- AUDA: dated list of documents (observed date, file link, scheme number if parsed). No area claims, no summaries. DeshGujarat/Adani not shown.
- Non-Ahmedabad city grid is alphabetical, never geographic; whole-city badge "No area range yet".

## Review Focus
- Locality with 1-4 linked projects -> module shown with low_coverage=true and the denominator; booking null.
- Units batch reloaded (new id) -> views follow the newest batch only, no double count.
- Project with lines in two classes -> project counted once per class, units per class exact.
- City other than Ahmedabad -> unit module absent (no coverage), not "0 units".
- Booked equal on every line of a 2-line project -> taken once (test).

---

### Task 1: City board grid + badge
**Files:** Modify `web/lib/boards/city.ts`; Test `web/tests/unit/city-board.test.ts` (or nearest existing board test).
- [ ] Test: for city "surat", every tile `ga` is row-major alphabetical, no tile in column 7 gap logic, `river` false, mapSrc contains "alphabetical, not a map"; whole-city `sel.badge === "No area range yet"`.
- [ ] Implement `schematic = citySlug === "ahmedabad"` branch; copy changes.
- [ ] Run web unit tests; commit.

### Task 2: Migration 0049 unit supply views
**Files:** Create `platform/migrations/0049_unit_supply.sql`; Test `platform/tests/test_unit_supply.py`.
**Produces:** `published.unit_mix(scope_level text 'district'|'locality', scope_id text, unit_class text, projects int, units int, as_of timestamptz)`, `published.unit_due_year(scope_level, scope_id, year int, units int, projects int)`, `published.unit_booking(scope_level, scope_id, projects_valid int, projects_over int, projects_none int, booked int, total int, as_of)`, `published.planning_notice(source text, url text, file_name text, scheme text, observed_at timestamptz)`.
- [ ] Tests: exact-duplicate line counted once; newest batch only; booked repeated-on-every-line taken once; booked>total excluded and counted in projects_over; 1-4 project group shown with low_coverage=true; booking null under 5 valid projects; no `units_completed` column anywhere.
- [ ] Write views (internal `model.unit_line` view is not granted to atlas_public); grant published views.
- [ ] Run `pytest platform/tests/test_unit_supply.py`; commit.

### Task 3: API
**Files:** Modify `routes.py`; Test same file.
**Produces:** `GET /supply/units?district=&locality=` -> `{as_of, coverage:{projects_with_units, registry_projects_district}, mix:[{unit_class, projects, units}], due:[{year, units, projects}], booking:{...}|null}`; `GET /context/planning-notices?city=ahmedabad` -> `{items:[{url,file_name,scheme,observed_at}]}` (empty for other cities).
- [ ] Tests as role atlas_public; implement; commit.

### Task 4: Boards
**Files:** `web/lib/api.ts`, `web/lib/boards/{city,state,area}.ts`, new `web/components/atlas/UnitSupply.tsx` (stacked bar + due-year columns + table toggle, server-rendered `<details>` table so it works without JS).
- [ ] City (Ahmedabad), State (labelled Ahmedabad district), Area (if locality group published). Notices list on Ahmedabad City board.
- [ ] Build + Playwright existing suite; commit.

- [ ] SEO lastmod (Codex): unit-module content must enter page change receipts (page_state hash) so sitemap lastmod moves when units change; changed_at = content change, collected_through = displayed data date.

### Task 5: Design pass + deploy
- [ ] unslop polish mode, impeccable audit, fix P0/P1; 375/768/1440 screenshots.
- [ ] Backup DB, deploy, migrate, canary, browser screenshots to Nash.

### Task 6: Public projects and connectivity (after Task 5)
- [ ] Sourced city block for Ahmedabad: GMRC project overview (gujaratmetrorail.com/project-overview2/) Phase I/II corridor + operational-station status, GMRC reports links, AUDA TP Scheme page. Status/date/link only; no price uplift, no station distance without verified coordinates.

### Task 7: Pre-indexable-launch SEO (Codex 2026-11-26)
- [ ] web/lib/sitemaps.ts: derive sitemap cities from the published directory (not hard-coded Ahmedabad/GIFT).
- [ ] City generateMetadata: indexability from city-level evidence (registry/index/market), not `localities.length > 0`; test a non-Ahmedabad city.
- [ ] Unit-module content enters page_state hashes so page_lastmod moves when units change.

### Task 8: Board Budget Lens (Codex 2026-11-26: before ads; inline)
- [x] lib/lens.ts `parseBudget(draft): number|null`, `clampBudget(lakh)` (30-200, step 5), `compareRows(lens, here)` (carpet / super built-up apart; basis-less range only as indicative) — tests/unit/lens.test.ts.
- [x] lib/boards/area.ts `lensUrl(lakh, slugs[], city, type)`; `compareSlugs` = this area + 2 others (API max 3); `lensAvail` per type from this area's own evidence.
- [ ] components/atlas/LensControls.tsx (typed field, Flat/House/Plot switch with disabled "no data yet", comparison table) in the Area board `{{lensExtra}}` slot (bind.py keeps it); AreaView owns budget/type state, aborts stale fetches.
- [ ] e2e tests/e2e/budget-lens-board.spec.ts (live): typing 100 -> "1 crore" label and request budget_inr=10000000; invalid draft restores and sends nothing; type switch sends type=; comparison has 3 rows; 360px no overflow.
- [ ] Sponsor placeholders stay honest: non-clickable "Sponsored space available" (no link/role=button) — assert in the same spec.
