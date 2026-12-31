# Data intake platform (2026-11-28): how new data reaches the site, safely and smartly

Nash: "keep adding more and more data to make the site data rich ... the import infra must be flexible, robust and smart enough to understand what data is coming, and how and where to place it, so the frontend can access it correctly and show it to the visitor as and where needed."

## 1. Principles
1. **Nothing lands blind.** Every drop is fingerprinted, profiled and classified BEFORE any production-facing table is touched.
2. **Staging is the only door.** Raw tables go into an isolated `intake_<drop>` schema (all text, exactly as delivered). The site and the public API role can never read staging.
3. **A contract decides placement, not a human memory.** A YAML contract per dataset says how to recognise it, what its key is, how to type each column, what to drop for privacy, how to link it to Atlas areas, and what the site may read. Unknown data is staged and flagged `unclassified`; it is never guessed into production.
4. **The site reads views, never raw tables.** Each contract publishes one `published.*` view and one catalog row; the API serves only catalogued views.
5. **Receipts for everything.** Immutable rows say what arrived, what was loaded, what was merged, by whom, with counts and hashes. Every step is idempotent (the same drop twice changes nothing).
6. **Two identities (design, hardened in phase 3).** Intake (untrusted CSV parsing, staging only) and merge (allowlisted tables, reads the receipt) are separate steps with separate DB roles.
7. **Privacy by contract.** A scanner flags contacts / seller names in names and values; a contract can only publish columns it lists; flagged data blocks the merge.

## 2. Flow
```
 transport (GitHub release | upload | SFTP later)
   -> drop store (zip + MANIFEST + sha256)                       [fetch]
   -> profile: per table columns, types, null %, key candidates,
      PII flags, join-key detection, classification vs contracts  [profile]   (offline, no DB)
   -> stage: intake_<drop>.<table>, TEXT columns, row-count check,
      receipt per table                                           [stage]     (DB: new schema only)
   -> merge (gated, allowlisted): typed load per contract into ext.<dataset>,
      row_hash, validation, quarantine, area linking              [merge]
   -> publish: published.<dataset> view + intake.dataset_catalog row [publish]
   -> serve: GET /api/v1/datasets, GET /api/v1/datasets/<id>?area=<slug>  [api]
   -> web: getDataset(id, scope) + generic DatasetBlock (chart/table) or a purpose-built block
```

## 3. Contract format (`platform/intake/contracts/<id>.yaml`)
```yaml
id: gujrera_projects            # dataset id (also the ext table and view name)
title: GujRERA registered projects (detail pages)
match:                          # how an incoming table is recognised
  table: '^gujrera_projects'    #   regex on the table name
  require: [prj_reg_id]         #   columns that must exist (score bonus for known extras)
key: [prj_reg_id]
mode: replace                   # replace = full snapshot | upsert = delta by key
columns:                        # cast rules; unknown extra columns are carried as text
  prj_reg_id: bigint
  start_date: date
drop: []                        # privacy: columns never copied past staging
link:                           # how rows attach to Atlas places
  by: reg_no                    #   reg_no | locality_text | district | none
publish:
  view: gujrera_projects
  grain: project
  geo: [district, locality_slug]
  caveats: "Public register data; counts are projects, not units."
```
Classification = score of table-name match + required columns + share of known columns. Below threshold = `unclassified`.

## 4. Smartness (what the profiler detects)
- Column types from ALL values (int / numeric / bool / date / timestamptz / json / text), null %, distinct counts, min/max.
- **Key candidates**: columns unique across all rows. **Join keys**: `reg_no` patterns (`PR/GJ/...`), `prj_reg_id`, locality / city / district text matched against `area` and `*_alias`, listing ids.
- **PII**: names matching `seller|owner|broker|agent|phone|mobile|email|contact|pan|aadhaar`, and values shaped like an e-mail or a 10-digit mobile number.
- **Drift**: a table seen before (same contract) with columns added or removed is reported against the last receipt.

## 5. Serving (how the frontend gets it)
- `intake.dataset_catalog(id, title, grain, geo_keys, fields jsonb, as_of, source, caveats, view)`: written at publish time from the contract.
- API (phase 3): `GET /api/v1/datasets` lists the catalog; `GET /api/v1/datasets/{id}?state=&city=&area=&limit=` reads ONLY the catalogued view, as `atlas_public`, with field metadata, `as_of`, caveats, and a coverage line.
- Web: one typed helper `getDataset(id, scope)` and a generic `DatasetBlock` (table / bar / line by the field types in the catalog) so a new dataset can show on a page without bespoke code; purpose-built blocks (like Developers) read the same views.
- A page asks for the datasets that exist for its geography; no data = no block (never an empty box).

## 6. Phases
1. **Now (this change):** control schema `intake` (migration), profiler + classifier + contracts for the v6 datasets, staging loader with receipts, CLI, tests; stage v6 and the city-listings v2 drop into isolated staging schemas on production (new schemas only) and report tables / rows / classification.
2. **After Nash reviews the receipts:** typed merge + publish for the first datasets (GujRERA projects, Jantri, listings), area linking, quarantine, snapshot + rollback script.
3. **Then:** the dataset API + `DatasetBlock`, role split (intake vs merge), SFTP transport, scheduled intake from MacPc's drops, Telegram-free alerts via receipts.

## 7. Rollback
Staging only: `DROP SCHEMA intake_<drop> CASCADE` (nothing depends on it). After a merge: redeploy the previous release, restore the pre-merge snapshot if needed, drop `ext.*` objects explicitly after `pg_depend` review.
