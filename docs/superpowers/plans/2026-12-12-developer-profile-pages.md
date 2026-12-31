# Developer Profile Pages Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A page per Gujarat builder (`/gujarat/developers/{slug}`) plus an index, built from GujRERA data we already hold, with sections that fill automatically when MacPc delivers research.

**Architecture:** A pure Python rollup (`developer_facts.py`, same pattern as `promoters.py`) joins `web/data/promoters.json` to per-project unit, inventory, date and price facts from the live register and writes `web/data/developer-facts.json`. A pure TS module (`web/lib/developer-profile.ts`) derives every chart series and every strength/weakness from that file. Server-rendered page + section components reuse `dash/charts.tsx`. MacPc research lands in new `ext_macpc.developer_*` tables; their sections render an honest empty state until rows exist.

**Tech Stack:** Next.js (app router, `web/`), vitest, Playwright e2e, Python 3.12 + pytest (`platform/`), Postgres migrations.

**Spec:** `docs/superpowers/specs/2026-12-12-developer-profile-pages-design.md`

## Global Constraints

- Gujarat only. Government bodies (`type == "COMPETENT AUTHORITY/ GOVERNMENT"`) get no page. Individuals' names never exist in the data (withheld by design).
- No contacts of any kind on visitor pages. Builder website URL (when MacPc supplies it) may be linked.
- Wording: "past declared completion date" / "within declared dates"; never "delayed", "late", "completed", "avoid" or any composite score or ranking verdict on a named firm.
- Every figure has a source line (`Panel` `source` prop) and the coverage line "N of M projects" against the stored GujRERA snapshot (as of the `as_of` in promoters.json).
- Builders with fewer than 3 projects: `noindex, follow`, not in index list, not in sitemap. 3+ projects: indexable and in sitemap.
- Unit "sold" is labelled "booked" (the register's word). `units_completed` and `months_delayed` are 0 everywhere in the data: never read them.
- Per project, ONE inventory basis, tagged `block` (booked/unbooked from block inventory, 13,787 projects) else `unit` (units_booked of units_total from the units table). Never mixed within a project; the page states the basis.
- Design: Jantri gold brand and existing dash look; flow ui-ux-pro-max, build, unslop (polish), impeccable (fix P0/P1), web-js-performance, qa-browser at 375/768/1440 dark+light. No videos, no ffmpeg.
- Do not touch the area-level Developers rollout gate (area pages keep their current behavior).
- Tests: targeted only per task; one e2e batch at the end. Release via `/root/atlas-release/release.sh <sha>`, then Cloudflare purge, `bash deploy/warm.sh`, `/canary`.

## Review Focus

- Builder with exactly 1 project, or 1 project with null dates/units: page renders, no NaN, sections with no data say so, `noindex`.
- `units_booked > units_total` on a unit row: clamp to total and flag, never a negative "pending".
- Builder with 200+ projects: page stays under 300 KB HTML; project table paginates/collapses.
- Same firm name in two districts: two slugs, no collision, no merged totals.
- A builder whose projects have no units or inventory rows: inventory panel hidden with a coverage line, not zeros.

---

### Task 1: Developer facts rollup (platform)

**Files:**
- Create: `platform/src/atlas_platform/developer_facts.py`, `platform/scripts/build_developer_facts.py`, `platform/tests/test_developer_facts.py`
- Output: `web/data/developer-facts.json`

**Interfaces:**
- Produces `build_facts(projects: list[dict], units: list[dict], blocks: list[dict]) -> dict[str, dict]` keyed by `reg_no`. Each value: `{start: str|None, completion: str|None, status: str|None, units_total: int|None, units_booked: int|None, units_unbooked: int|None, basis: "block"|"unit"|None, carpet_sqft_total: float|None, carpet_sqft_booked: float|None, bhk: dict[str,int], land_sqm: float|None, price_min: float|None, price_max: float|None, extensions: int|None}`.
- File shape: `{"as_of": str, "projects": {reg_no: <value above>}}`.

- [ ] **Step 1: Profile the text columns before coding.** On `ucrscraper` (`docker exec -i realty-atlas-db-1 psql -U atlas -d atlas`, schema `intake_intake_gujarat_delta_20261210`) print distinct formats of `extensions`, `status`, `area_unit_src`, `area_basis`, `unit_class` and 5 sample rows each. Record findings as a comment block at the top of `developer_facts.py`.
- [ ] **Step 2: Failing tests** in `test_developer_facts.py`: `test_block_basis_wins_over_unit_basis` (project with block rows 10 booked/5 unbooked and units_total 30 => basis "block", total 15 booked 10 unbooked 5), `test_unit_basis_when_no_block_rows` (total 20 booked 4 => unbooked 16), `test_booked_clamped_to_total`, `test_zero_and_blank_text_become_none`, `test_carpet_converted_to_sqft_by_area_unit_src` (use the unit values Step 1 found), `test_units_completed_and_months_delayed_never_emitted`.
- [ ] **Step 3: Run** `cd platform && PYTHONPATH=src .venv/bin/python -m pytest tests/test_developer_facts.py -q`. Expected: FAIL (module missing).
- [ ] **Step 4: Implement `build_facts`** pure (no I/O); parse text columns defensively. Script reads the three staged tables from the latest delta schema via the same ssh/psql route `build_promoter_rollup.py` uses, and writes the JSON with `as_of` from the drop date.
- [ ] **Step 5: Run tests; expected PASS.** Run the script; expected `projects` count within 1% of 17,129 and `basis` non-null on at least 17,000.
- [ ] **Step 6: Commit** `feat(platform): developer facts rollup (units, inventory, dates, price per project)`.

### Task 2: Profile model and rules (web/lib)

**Files:**
- Create: `web/lib/developer-profile.ts`, `web/tests/unit/developer-profile.test.ts`

**Interfaces:**
- Consumes: `@/data/promoters.json` (shape in `DevelopersBlock.tsx`), `@/data/developer-facts.json` (Task 1).
- Produces:
  - `developerSlug(p: {id: string; district: string}, all: {id: string; district: string}[]): string` (slug from id name part; append `-{district}` only on collision).
  - `getDeveloper(slug: string): Developer | null` and `listDevelopers(): DeveloperSummary[]` (3+ projects, no government type).
  - `Developer = { slug, name, type, district, projects: DevProject[], indexable: boolean, coverage: {total: number; withUnits: number; withDates: number} }`.
  - `DevProject = { reg_no, name, area: string|null, start: number|null, completion: string|null, units_total, units_booked, units_unbooked, basis, carpet_sqft_total, price_min, price_max }`.
  - `series(d: Developer)` returning `{timeline: Row[]; areas: HRow[]; buildTime: {own: number|null; market: number|null; n: number}; inventory: {booked: number; unbooked: number; basis: string; n: number}|null; price: RRow[]; bhk: Col[]}` matching `charts.tsx` types.
  - `insights(d: Developer): {kind: "strength"|"weakness"; text: string; figure: string; source: string}[]` from a single `RULES` const table (id, threshold, wording).
- Rules (thresholds in the table): R1 declared build time vs same-start-year Gujarat median: own at least 6 months shorter = strength, at least 6 longer = weakness (needs 3+ projects with both dates). R2 spread across 3+ cities = strength. R3 booked share of inventory vs district median by 10 points (needs inventory on 3+ projects). R4 share of projects with at least one extension, using the format found in Task 1, at or above 50% with 3+ projects = weakness. Wording uses only the allowed phrases.

- [ ] **Step 1: Failing tests:** `slug collision appends district`, `government and individual types excluded`, `indexable only at 3+ projects`, `R1 strength fires at -6 months and not at -5`, `R1 needs 3 projects with both dates`, `no insight when inventory basis missing`, `wording never contains delayed|late|avoid|score`, `booked clamped, pending never negative`, `builder with 1 project and null dates returns empty series without NaN`.
- [ ] **Step 2: Run** `cd web && npx vitest run tests/unit/developer-profile.test.ts`. Expected FAIL.
- [ ] **Step 3: Implement** to pass. Market medians computed once at module load from the facts file (cohort = start year).
- [ ] **Step 4: Run; expected PASS.** Commit `feat(web): developer profile model, series and rule-derived insights`.

### Task 3: Profile page and sections

**Files:**
- Create: `web/app/[state]/developers/[slug]/page.tsx`, `web/components/atlas/developer/DeveloperProfile.tsx`, `web/components/atlas/developer/sections.tsx`
- Test: `web/tests/unit/developer-page.test.ts`

**Interfaces:**
- Consumes: Task 2 `getDeveloper`, `series`, `insights`; `Panel, HBars, Cols, RangeBars, Lines` from `dash/charts.tsx`.
- Produces: default page export; `generateMetadata` returning `robots: {index: d.indexable, follow: true}`, title "{name}: projects, units and build record in Gujarat", canonical URL.

- [ ] **Step 1: Use `Skill('ui-ux-pro-max')`** for layout direction on the existing gold brand; sections in spec order: header with coverage line; timeline (declared start to completion bars); where they build (areas HBars + links to area pages); declared build time vs market; price range; inventory stack with basis note; BHK and carpet-area mix; project table (collapsed beyond 25 rows, rows link to area pages); strengths and weaknesses; three "awaiting research" panels (website and group; past and planned projects with units built; community opinions) reading Task 6 tables and showing the honest empty state when empty.
- [ ] **Step 2: Failing tests** in `developer-page.test.ts` (render to string): `renders one h1 and no duplicate ids`, `every panel has a source line`, `metadata is noindex for a 2-project builder and index for a 5-project builder`, `unknown slug calls notFound`, `no contact fields or phone/email patterns in output`.
- [ ] **Step 3: Implement** server components, `export const dynamic = "force-dynamic"` only if the data load requires it; otherwise `generateStaticParams` for indexable builders only.
- [ ] **Step 4: Run** the unit test; expected PASS. Then `Skill('unslop')` (polish mode), `Skill('impeccable')` audit, fix P0/P1.
- [ ] **Step 5: Commit** `feat(web): developer profile page`.

### Task 4: Index page, sitemap, cross-links

**Files:**
- Create: `web/app/[state]/developers/page.tsx`
- Modify: `web/lib/seo.ts:115` (add `"developer"` to `SITEMAP_LEVELS`), `web/lib/sitemaps.ts` (`entriesFor` branch), `web/components/atlas/DevelopersBlock.tsx` (link row name to the profile when the builder is indexable)
- Test: extend `web/tests/unit/sitemaps.test.ts` (existing file; if absent create `web/tests/unit/developer-sitemap.test.ts`)

**Interfaces:**
- Consumes: `listDevelopers()`. Produces: sitemap level `developer` listing exactly the indexable builders; `/gujarat/developers` searchable list (name, district, projects, areas).

- [ ] **Step 1: Failing tests:** `developer sitemap lists exactly the 3+ project builders`, `no city is named "developers" in the city sitemap data` (guards the route collision with `[city]`), `DevelopersBlock links only indexable builders`.
- [ ] **Step 2: Run; FAIL.** **Step 3: Implement.** **Step 4: Run; PASS.** Commit `feat(web): developers index, sitemap level, block links`.

### Task 5: MacPc intake tables and spec

**Files:**
- Create: `platform/migrations/0090_developer_intake.sql`, `docs/platform/MACPC_DEVELOPER_INTAKE_SPEC_20261212.md`, `platform/tests/test_developer_intake_ledger.py`
- Modify: `platform/src/atlas_platform/intake/coverage.py` (new group `developer research (MacPc, 2026-12-12)`: status `planned`, naming the Developer profile block, tables `developer_web*`, `developer_project_ext*`, `developer_mention*`)

**Interfaces:** Tables in `ext_macpc`: `developer_web(developer_id text pk, website_url text, founded_year int, group_name text, summary text, source_url text, fetched_at timestamptz)`, `developer_project_ext(developer_id text, reg_no text null, project_name text, city text, status text check in (completed,ongoing,planned), units_total int, units_sold int, units_built int, area_planned_sqft numeric, area_built_sqft numeric, area_sold_sqft numeric, source_url text, as_of date)`, `developer_mention(developer_id text, source_site text, url text, mentioned_on date, excerpt text check (length(excerpt) <= 120), topic text, polarity text null, fetched_at timestamptz)`. `developer_id` equals the `promoters.json` `id`. SELECT granted to `atlas_public` as for other `ext_macpc` tables.

- [ ] **Step 1: Failing test:** `uncovered(["developer_web_gujarat","developer_mention_gujarat"]) == []` and `disposition("developer_web_gujarat")[1] == "planned"`.
- [ ] **Step 2: Run; FAIL.** **Step 3:** migration + ledger entry + spec doc (columns, rules: public sources only, excerpt at most 15 words, no personal data, no contacts, MacPc reads the page text, deliveries follow `INTAKE_PLAYBOOK_20261128.md`). **Step 4:** tests pass; apply migration through the normal release path (never by hand on prod). Commit `feat(platform): developer research intake tables, ledger entry and MacPc spec`.

### Task 6: Wire research sections to the tables

**Files:**
- Modify: `web/lib/developer-profile.ts` (add `research(d)` reading `ext_macpc.developer_*` through the existing API client), `web/components/atlas/developer/sections.tsx`
- Modify: API route that serves `ext_macpc` reads (find via `rg "ext_macpc" api/` and follow the existing pattern; add `GET /api/v1/developers/{developer_id}/research`).
- Test: `platform/tests/test_developer_research_api.py`, extend `developer-page.test.ts`

**Interfaces:** `GET /api/v1/developers/{developer_id}/research` returns `{web: {...}|null, projects: [...], mentions: [...]}`; mentions are returned only when at least 5 rows from at least 2 distinct `source_site` exist, else `[]`.

- [ ] **Step 1: Failing tests:** `mentions withheld below 5 rows or below 2 sources`, `mentions shown with date, link and "opinion" label above threshold`, `excerpt over 120 chars rejected`, `empty tables render the honest empty state`.
- [ ] **Step 2: Run; FAIL.** **Step 3: Implement.** **Step 4: PASS.** Commit `feat: developer research sections fed by MacPc tables`. (Visitor right-of-reply form is deferred to the change that first enables real mention data; recorded in the spec.)

### Task 7: E2E, security pass, release

- [ ] **Step 1:** Add one test to `web/tests/e2e/visitor-matrix.spec.ts`: three real builders (1 project, 5 projects, 200+ projects): status 200, one H1, no duplicate ids, panels have source lines, `robots` matches the rule, no page errors; run only that test.
- [ ] **Step 2:** `Skill('web-js-performance')` pass, then `Skill('qa-browser')` at 375/768/1440, dark and light; fix findings.
- [ ] **Step 3:** `Skill('security-audit')` guidance mode on the new API route and migration (public read of `ext_macpc`).
- [ ] **Step 4:** Update `docs/platform/` (feature ledger, `how-we-calculate` rule table, data-credits line), then `release.sh <sha>`; purge Cloudflare; `bash deploy/warm.sh`; `/canary`; spot-check three live builder pages.
- [ ] **Step 5:** Message MacPc the intake spec and the three research asks (website and group, past and planned projects with units built, mentions).

## Self-review
- Spec coverage: sections 1-9 map to Tasks 2-3; intake to 5-6; noindex/sitemap to 4; constraints in Global Constraints; right-of-reply deferred (stated).
- Types: `DevProject`, `series`, `insights`, `build_facts` names are used consistently across Tasks 1-3 and 6.
- Proportion: tasks carry signatures, test names and thresholds; bodies left to the implementer.
