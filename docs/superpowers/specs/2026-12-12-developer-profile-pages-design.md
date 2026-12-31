# Developer profile pages ("AI Inspector"), Gujarat (design, 2026-12-12)

Status: awaiting Nash's approval. Approach A chosen by Nash: registry-first, research slots in later.

## Intent
Nash: one page per Gujarat builder/developer where we hold GujRERA detail. A visitor sees everything knowable about the builder in one place: projects done, running and planned, units built/sold, area planned/built/sold/pending, what people say online, strengths and weaknesses, with meaningful charts. Goal: a page that acts as an inspector of the builder.

## Goals
- `/gujarat/developers/{slug}` per builder; `/gujarat/developers` index. Built from data we already hold; sections fed by MacPc deliveries appear automatically when data lands (dynamic-site rule: no code change per delivery).
- Strengths and weaknesses are derived by rules from facts, each with its number, source and date. Never a free-text verdict.
- Every figure carries a source line (existing `.dp-s` convention) and says plainly when a section has no data yet.

## Non-goals and anti-goals
- Atlas does NOT collect web, website or community data (MacPc owns all data collection, Nash 2026-12-01).
- No contacts (phone, email, address of a person) on visitor pages (contacts admin-only, Nash 2026-12-10). Builder website URL is a public fact and may be linked.
- No individuals' names (existing pilot rule: individuals/proprietors are counted, name withheld).
- No composite "score" or ranking verdict on a named private firm, no "avoid" language. Anti-goal: anything that reads as an accusation we cannot source.
- No Facebook scraping (not reliably collectable; legal exposure).

## Constraints (found in the repo)
- 11,823 promoters in `web/data/promoters.json` (as of 2026-11-24): id, type, district, projects, areas, list[{reg_no, name, area, start}], first/last start. 715 have 3+ projects, 35 have 10+. 27 are government bodies (excluded from pages).
- Per-project facts in `published.project_public` (reg_no, district, start_date, completion_date, declared price min/max, area/city links). Booked/unbooked inventory in `ext_macpc.gujrera_block_inventory_gujarat` rolled up per project.
- Thin-page rule: fewer than 3 projects = served `noindex, follow`, kept out of the sitemap, and out of the index list.
- Coverage is always stated against the stored GujRERA snapshot, not "all projects on the portal today".
- Area-level Developers rollout stays gated on Nash saying "roll out"; this work must not trigger it. Builder pages are linked from the existing city Developers block only.
- Release flow: `release.sh`, purge Cloudflare, `warm.sh`; vitest unit gate; e2e batched, targeted only.
- Design: Jantri gold brand; flow ui-ux-pro-max, build, unslop (polish), impeccable, web-js-performance, qa-browser at 375/768/1440 dark and light.

## Approaches considered
- A. Registry-first, research slots in later. CHOSEN (Nash). Ships on data we hold; thin sections fill as MacPc delivers.
- B. Wait for full research, then build. Rejected: nothing ships until MacPc finishes hundreds of builders.
- C. Atlas collects web/community data. Rejected: breaks the MacPc-owns-collection rule; raises Facebook/legal problems.

## Page sections (v1, from data we hold)
1. Header: name, constitution type, district(s), "N projects in the GujRERA snapshot as of {date}", coverage line.
2. Project timeline: all projects by start year and declared completion (chart: gantt-style bars, one row per project).
3. Where they build: areas and cities with project counts (bar + map points using existing area points).
4. Declared build time: their median vs the market median for the same start-year cohort (reuse `d-buildtime` logic).
5. Price range and mix of declared unit prices (range chart), with price-quality caveat.
6. Inventory: booked / unbooked units rolled up across projects where block inventory exists (stacked bar), with coverage "N of M projects".
7. Project list: table of every project (name, reg_no, area, start, declared completion, status), linking to the project/area page.
8. Strengths and weaknesses (rule-derived, each with number and source): e.g. "declared build time 12 months shorter than market median", "N projects across M cities", "booked share X% vs city Y%", "start-to-completion declared beyond market 75th percentile". Rules live in one table, each rule listed in "How we calculate".
9. Sections awaiting MacPc, shown with an honest empty state until delivered: Website facts and past/planned projects; units built/sold and area planned/built/sold/pending; community opinions.

## MacPc intake (new, to spec in `docs/platform/`)
Table family `ext_macpc.developer_*`, keyed by developer id (the promoter id slug) and reg_no where project-level:
- `developer_web` (website URL, founded year, group/parent, public summary text with source URL and fetched_at).
- `developer_project_ext` (reg_no or project name+city, status: completed/ongoing/planned, units total/sold, area planned/built/sold sqft, source, as_of).
- `developer_mention` (developer id, source site, URL, date, short excerpt under 15 words, topic tag, polarity optional). Excerpts are the visitor-facing quote; no full-text copies. Opinions are labelled as opinion, dated, linked. Shown only for builders with at least N mentions across at least 2 sources (N set by builder; default 5), and each carries a "report an error / right of reply" link to the admin console inbox.
- Receipts and coverage ledger entries added so a delivery cannot be forgotten (`intake/coverage.py`).

## Decided by Nash
Approach A. Community opinions shown as dated, linked, opinion-labelled quotes, only where enough mentions exist.

## Left to the builder
Slug rules for duplicate names, chart library (reuse `web/components/atlas/dash/charts.tsx`), exact thresholds for strengths/weaknesses rules, mention threshold tuning, build/data-flow (static JSON now, DB later), tests.

## Data check, live DB 2026-12-12 (Nash: "we must have the unit-level data by now")
Nash was right. Staged `intake_intake_gujarat_delta_20261210` (text columns, cast on read):
- Projects 17,129 (status: new 13,853, ongoing 3,236, completed 40; land area 12,005; total cost 11,734; extensions field on all).
- Units `gujrera_units_gujarat`: 23,655 rows over 17,096 projects (99.8%): units_total 2.02M, units_booked 115,938, carpet_area on 23,590 rows, unit_class/bhk. `units_completed` is 0 everywhere, `months_delayed` is 0 everywhere: unusable, do not show.
- Block inventory: 39,133 rows over 13,787 projects: booked 924,987 / unbooked 796,771 (different basis from units_booked; builder must reconcile and state the basis; the pipeline block already uses block inventory).
- Promoters: all 11,823 builders carry exact reg_no lists (`promoters.json`), join to units/projects by reg_no.
Effect on v1: units total, sold (booked), pending (total minus booked), carpet area planned/sold/pending, BHK mix and land area now come from our own data per builder. MacPc is still needed for: built/handed-over units and true status, website and group, past/planned projects outside GujRERA, and community mentions.

## Calls I made (builder read, no subagent: guard denied one)
- Status wording: the register has declared dates, not delivery. Pages say "past declared completion date" and "within declared dates", never "delayed", "late" or "completed", until MacPc supplies verified status.
- Same firm name in two districts is two profiles until MacPc/registry confirms they are one entity (id stays `name|type`, slug adds district only on collision).
- Right of reply: reuse the admin attention queue (migration 0087); a visitor "report an error" form writes there. No new inbox.
- Mentions ship as schema and intake only in v1; the visitor block renders when the threshold is met.
- Index and sitemap: builders with 3+ projects only; all 11,823 minus governments get a `noindex` page only if reached by link.

## Open for sign-off
Nothing blocking; calls made by me are marked above where unspecified (mention threshold 5 across 2 sources; index lists 3+ projects only; government bodies excluded).
