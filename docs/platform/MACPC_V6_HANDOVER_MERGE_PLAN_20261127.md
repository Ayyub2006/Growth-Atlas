# MacPc handover (v6 full + five-city snapshot + new platforms): staging result and merge plan (2026-11-27)

Nothing was written to the production Atlas database. The three private pre-releases (automationsbyelite/PropertyAtlas) were downloaded to
an isolated directory, the scripts were read first, and every table was loaded into throwaway databases on the local test Postgres
(`handover_stage`, `handover_stage_np`; never the production DB).

## What the loaders do (read before running)
- `load_all.sh` (v6-full, v6-1): `CREATE TABLE IF NOT EXISTS` then `TRUNCATE` + `\copy` per table, with a row-count check. Table names are
  UNQUALIFIED (`gujrera_projects`, `places_place`, ...): run on the production database they would create or empty tables in `public`.
  "Idempotent" applies to its own staging tables only. It must never run against the production schema.
- `import.sh` (five cities): `DELETE FROM external_listing_snapshot WHERE import_batch=...` then `\copy`; own table only.
- No drops, downloads, shell-outs or deletes elsewhere (grepped).

## Staging results (all counts match the manifests)
| drop | tables | rows | check |
|---|---|---|---|
| v6-full | 94 | 1,009,110 | sum of exact counts = manifest; 0 mismatches |
| five cities | 1 | 85,292 | Chandigarh 8,175, Jaipur 26,912, Kanpur 5,074, Lucknow 42,316, Thiruvananthapuram 2,815; one snapshot, as_of 26-27 Nov; no phone numbers or emails found (0); 77 free-text rows contain "call/contact" + digit phrases to review; `url` kept for 85,019 rows (do not show publicly) |
| new platforms | 1 | 28,173 | matches the Drive sibling file `new_platforms_gujarat.json` |

The five-city README says it is Nash's JSON sheet cleaned (same five named cities as the unreadable 169 MB Drive file), so it very likely
supersedes that file. Not verifiable byte-for-byte without the Drive file; treat as "derived from, per its README".

## GujRERA projects: what 9,951 is, and the join
- Production `gujrera_latest` = 17,129 registered projects (the published universe). The handover's `gujrera_projects` = 9,951 FETCHED so far:
  Ahmedabad 4,882, Vadodara 2,949, Gandhinagar 1,685, Surat 435 (of 2,684). Same projects, richer fields; NOT a replacement.
- `prj_reg_id`: 9,951 unique, non-null. Production holds `prj_reg_id` only in raw rows for 3,856 projects; all 3,856 are inside the 9,951
  (0 production-only), so 6,095 are new IDs. `rera_no`, `rera_state`, `rera_kind`, `rera_serial`, `registered_on`, `extended_to` are 100% null
  in the handover: the RERA number cannot be the key.
- Production's published key is `reg_no`, which `prj_reg_id` does not carry. Crosswalk test (district + normalized alphanumeric name +
  normalized address): **9,655 of 9,951 (97%) match exactly one production project**, 274 match none, 22 match several. Name-only matching is
  ambiguous (515 multi) and is not used. The 296 non-unique rows are in a review queue (`/root/atlas-release/handover-review/gujrera_prj_crosswalk_review_queue_20261127.csv`: 274 no_match + 22 multi_match; Vadodara 144, Gandhinagar 77, Ahmedabad 75); no name-only or district-only auto-join, no guessing.

## Crosswalk verification (staging, 2026-11-27)
- Reverse uniqueness: the 9,655 unique matches map to 9,655 DISTINCT production `reg_no` values: 0 collisions (no two handover IDs share a registration number).
- Independent corroboration of the text join: start date identical for all 9,655; pin equal for the 5,934 that carry one, 0 conflicts.
- Edge cases inspected: 170 very short normalized names (block codes like "H7" whose address repeats the code) and 3 very short addresses all agree on start date;
  a 12-row random sample reads correctly (name, address and registration number belong together). The 296 stay quarantined.
- MacPc has since fixed its loaders (commit 0abc6c5: `CREATE SCHEMA atlas_handover`, `search_path` set before any TRUNCATE; override `ATLAS_SCHEMA`).
  The already-published v6 scripts can be run safely with `psql -c 'CREATE SCHEMA <name>'` plus `PGOPTIONS='-c search_path=<name>'`, which is exactly step 2 below.

## Production steps (ready; waiting only for Nash's go-ahead)
Exact commands, in order, on ucrscraper (additive: a new schema `ext_macpc_20261127` only; nothing in public/published/model/raw is touched):
1. `pg_dump -Fc` snapshot to /opt/realty-atlas/backups/pre-handover-<ts>.dump, verified with `pg_restore --list`.
2. `CREATE SCHEMA ext_macpc_20261127;` then each loader with `PGOPTIONS='-c search_path=ext_macpc_20261127'` (v6-full 94 tables, five-city, new-platforms).
3. Create `ext_macpc_20261127.gujrera_prj_crosswalk` (9,655 rows, keeps `prj_reg_id` and `reg_no`, method, date) and `..._review_queue` (296 rows).
4. Verify: staged counts 1,009,110 / 85,292 / 28,173; production district totals (17,129) and GIFT City 21 members unchanged; app suite unaffected.
Rollback, in two phases:
- **Before any dependency exists** (only the new schema, nothing reads it): `DROP SCHEMA ext_macpc_20261127 CASCADE;` touches nothing else.
- **After integration** (publish code, views, the crosswalk or the app read `ext_macpc_20261127`): do NOT cascade-drop. Order: (1) redeploy the
  previous release commit (data-release.sh with the rollback target; the code stops reading the schema and publish recomputes the old pages);
  (2) `SELECT` from `pg_depend` / `information_schema.view_table_usage` to list every object that depends on the schema and confirm the list is empty
  or only holds objects created by that integration; (3) only then drop those objects explicitly, then the schema; (4) run the live parity
  checks (17,129 universe, district/area counts, GIFT City 21, sitemap). The pre-handover `pg_dump` snapshot remains the last-resort restore
  (`pg_restore --clean --if-exists`, verified with `pg_restore --list` beforehand). A `CASCADE` drop after integration can silently remove
  dependent views and break published pages, so it is not a rollback once anything reads the schema.

## Merge plan (nothing below is done yet; production writes need Nash's go-ahead)
1. Snapshot first (`pg_dump -Fc`, verified with `pg_restore --list`), as in data-release.sh.
2. Load the handover into its own schema `ext_macpc_20261127` on production (create the schema, load with a schema-qualified copy of the
   scripts; never `public`, never TRUNCATE of anything Atlas owns).
3. Build `model.gujrera_prj_crosswalk(prj_reg_id, reg_no, method, matched_at)` from the 9,655 unique matches; keep the 296 in a review table.
4. Enrich, never overwrite: add only non-null handover fields (units, start/completion, status, cost) in new columns/tables keyed by `reg_no`;
   never copy the null RERA columns over existing values. Units feed the existing unit-supply model (13,680 units rows).
5. Preserve GIFT City (21 members, buckets 3/7/11) and every district/area count: the data-release wrapper's checks run before and after.
6. Listing snapshots stay SEPARATE from GujRERA and from each other: one-day ASKING levels, medians, never a trend; developer-quoted
   prices (Houssed, Square Yards projects, Adani) are context, not asking prices; never show url/title/seller/contact publicly.
7. Rules (Third Eye, 2026-11-27): keep each project's source ID (`prj_reg_id`) in the crosswalk and preserve every existing registration field;
   publish only derived aggregates, each with its date, source and count coverage (matched / total, e.g. "9,655 of 9,951 handover projects matched");
   the five-city 85,292-listing snapshot is aggregate-only in every public output (no title, contact, seller or url; medians of one-day asking levels).
8. Re-run the live parity checks (district totals 17,129, area counts, sitemap 270+) after the load.

Open items for the MacPc session: GujRERA fetch continues (about 6,600 pages), Jantri nightly, MagicBricks delta drop; repo-rate
discrepancy (5.25% vs 5.50%) must be verified before charting rates.
