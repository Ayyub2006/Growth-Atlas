# Developer profile pages (shipped 2026-12-12)

Pages: `/gujarat/developers` (index, builders with 3+ projects) and `/gujarat/developers/{slug}` (one per builder; under 3 projects is `noindex, follow`). Design: `docs/superpowers/specs/2026-12-12-developer-profile-pages-design.md`; plan: `docs/superpowers/plans/2026-12-12-developer-profile-pages.md`.

## Data (live DB check, delta 2026-12-10) and the reconciliations
- Projects 17,129; units on 17,096 (99.8%); block inventory on 13,787 (39,133 rows, 35,354 distinct blocks: duplicates, so the newest observation per (project, block) is used).
- **Join to the register.** 9,747 staged projects have no `rera_no`, so the exact reg_no join reaches 7,379. Exact normalized name + start date + completion date, unique both ways, reaches 9,725 more: 17,104 of 17,129 linked. Ambiguous matches are dropped, never guessed.
- **Booked share.** The units table's `units_booked` is blank or partial (104k booked vs 924k on block inventory for the same projects), so booked and unbooked come ONLY from block inventory. Units totals agree between the two sources (1.7236M vs 1.7196M over 13,755 shared projects, 12,328 exact). Where a project has no block inventory its total comes from the units table and booked is not shown.
- **Carpet area.** `carpet_area` is per unit on some lines and a line total on others (median flat line 4,899 sqm), so only residential BHK lines inside 15 to 400 sqm give typical sizes (units-weighted). No total carpet or sold-area figure is shown: it would be a guess.
- `units_completed` and `months_delayed` are 0 everywhere in the export and are never read. Wording is "past declared completion date", never "delayed" or "completed".
- `promoters.json` caps each builder's list at 6; `web/data/developer-projects.json` carries the full list for the 86 builders with more (max 50).

## Files
`platform/src/atlas_platform/developer_facts.py` + `scripts/build_developer_facts.py` (writes `web/data/developer-facts.json`, 17,104 projects, 5.8 MB), `platform/src/atlas_platform/promoters.py::overflow_lists`, `web/lib/developer-profile.ts` (model, series, rules table `RULES`), `web/components/atlas/developer/*`, `web/app/[state]/developers/**`, `web/app/developer.css`, sitemap level `developer`.

## Refresh
Re-run `build_promoter_rollup.py /root/atlas-drops/promoter_batches_full` and `build_developer_facts.py` after a delivery, commit the JSON, release. ponytail: static JSON per release; when deliveries become daily, serve facts from an API (the research API already exists).

## MacPc research (nothing delivered yet)
Tables `ext_macpc.developer_web`, `developer_project_ext`, `developer_mention` (migration 0090), `GET /api/v1/developers/research?id=&district=`, spec `MACPC_DEVELOPER_INTAKE_SPEC_20261212.md`, targets `developer_research_targets_20261212.csv` (699 builders). Mentions are withheld below 5 rows or 2 sources (enforced in the view); quotes are at most 15 words (enforced by the schema). The merge CLI for these tables is built when the first delivery arrives (ledger status `planned`). A visitor right-of-reply form is deferred to the change that first shows real mentions.
