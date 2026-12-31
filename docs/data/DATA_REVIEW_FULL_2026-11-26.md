# Full data review: Mac drop `data-drop-2026-11-26` (QA worker, 2026-11-26)

Pulled with `gh release download data-drop-2026-11-26` to /root/atlas-data/drop-2026-11-26 (outside the repo). **All 19 files verified**: sha256, byte size and row count equal MANIFEST.json (0 mismatches). No contacts file exists (the Mac drops contact, seller and broker fields at parse time; raw HTML snapshots were not uploaded). Per-column profile: `docs/data/PROFILE_2026-11-26_listings.md`.

## 1. What is in it
| Group | Files (latest / observations) | Grain | Collected (UTC) |
|---|---|---|---|
| MagicBricks sale | 15,104 / 18,683 | listing; observation per sighting | 11-25 21:02 to 23:58 |
| MagicBricks rent | 13,091 / 13,499 (12,533 priced, monthly rupees) | same | 11-25 23:19 to 11-26 00:47 |
| MagicBricks commercial | 4,260 / 4,468 (sale) | same | 11-26 00:47 to 01:08 |
| SquareYards sale | 5,495 / 17,137 (43% priced; project cards and resale) | same | 11-25 21:34 to 22:54 |
| PropTiger projects | 174 / 186 (starting prices, no area) | project | 11-25 21:05 |
| IndiaProperty sale | 150 / 156 | same | 11-26 01:24 to 01:29 |
| GujRERA projects | 3,856 (of 17,129 registered) plus units 5,069 | project; unit type | 11-24 to 11-25 |
| Jantri | rates 1,822 (436 villages, 4 districts of 22,565 villages); catalogue 22,949 nodes | village x type x land type x survey | 11-25 to 11-26 |
| Context | AUDA 14, Adani 35, DeshGujarat 11 | item | 11-25 |

## 2. Findings that change the design (each measured on the files)
1. **Area basis is NOT resolved for most listings.** The manifest says MagicBricks basis lives in `raw._selector_index.area`; that key is absent on all 15,104 rows, and `areas[].kind` is "unknown". Basis counts (latest): MagicBricks sale unknown 10,210 and blank 4,894; rent unknown 7,476 and blank 5,615; commercial unknown 3,969; SquareYards unknown 5,490 of 5,495. Only IndiaProperty has real labels (carpet 92, built_up 41, plot 17) and GujRERA units are carpet (unit inferred as sqm). So the `unknown` bucket (0040) stays the main bucket for listings; `area_kind` only helps ~150 rows. The Mac should be asked whether the original card text carries a carpet/super label that the parser dropped.
2. **Locality is not resolved either.** `locality_key` and `locality_score` are 100% empty on every listings file. MagicBricks raw carries no locality field, but the title does ("3 BHK Flat for Sale in Geeta Nagar, Rajkot": 14,918 of 15,104 titles have "in <place>"); SquareYards, PropTiger and IndiaProperty carry a `locality` in raw. The importer must extract locality from title/raw and resolve it. Only Ahmedabad has a gazetteer today (79 localities); Surat, Vadodara, Rajkot, Gandhinagar and about 25 smaller cities need data-driven locality dictionaries with a review queue.
3. **City is derived from the URL** (rightmost Gujarat city in the URL); two fields (city, locality) therefore have different provenance and confidence. Keep both raw and derived.
4. **Rent is flagged wrongly by the sale rules.** On rent, `issues` carries `implausible_total` on 10,697 of 13,091 rows and `needs_review` is true on 10,835: a total-price plausibility check was applied to MONTHLY rent. Do not trust `needs_review` or `issues` for rent; apply listing-type-aware rules (rent in rupees per month; Rs per sqft per month is typically 10 to 100).
5. **Real outliers exist**: MagicBricks sale price max 113.7 billion rupees; commercial max 1.5 trillion; derived price per sqft above 1,000,000 on 10 sale and 2 commercial rows; area max 93 million sqft; areas of 1 sqft. These are tier X (quarantined, kept).
6. **Observations carry history within a day only** (up to 17 to 25 observations per listing, `observed_at` 11-25 to 11-26). It is real re-sighting data but not a growth trend; trend needs repeated collections over weeks. Keep every observation.
7. **GujRERA latitude and longitude are 100% empty** (0 of 3,856), although the manifest says they are joined from the 11-24 CSV export. Project maps need geocoding or a corrected export. District is `GJ-AHMEDABAD` for all 3,856 (Ahmedabad only so far); 17,129 Gujarat projects are already in the database from the 11-24 drop, so this file ENRICHES them (status, start and completion dates, costs, land area, units, extensions) by `prj_reg_id`/`rera_no`, not a new source.
8. **Jantri is sparse and unit-inferred**: 801 of 1,822 rows are `no_data`; `j1/j2/c1` blank on 44 to 57%; village names carry town-planning-scheme suffixes. Context only, never in blends.
9. **Duplicates and overlap**: within each latest file `listing_key` is unique (no dup keys). The 11-25 cleaned file (see DATA_REVIEW_CLEANED) already overlaps the imported drive_magicbricks and drive_squareyards 5,777 and 3,307 rows by content; the new latest files are a fresh collection (MagicBricks 15,104 vs 5,777 imported), so overlap with the DB must be measured by content key, not id, on a copy of the live DB.
10. **PII**: no personal columns in any file; contacts vault stays unused for this drop. `url` and `title` are lineage only (not for public display).

11. **SquareYards unit bug (Fable, reproduced):** 681 rows (verdict: 1,006 incl. sq-m) have a link slug `sq-yd` while `raw.area` says "sqft" with the same number: a 9x to 10.76x Rs per sqft error. Tier X until the Mac confirms the unit.
12. **MagicBricks has two areas:** slug area vs card area differ by more than 2% on 4,303 of 10,122 sale rows and 4,242 of 7,409 rent rows (p50 slug/card ratio 1.67 sale, 1.53 rent). Stage both; basis unknown until the Mac says which is carpet and which is super.
13. **Identity:** MagicBricks `id=<hex>` is present on 15,104 of 15,104 sale and 13,091 of 13,091 rent rows; SquareYards trailing numeric id on 3,151 of 5,495. `listing_key` is not identity (duplicates). Identity = source native id; content hash fallback only.

## 3. Import redesign (lossless, layered; proposal for the Fable review; no code until it is reviewed)
Principles: nothing is dropped; every delivery is idempotent; derived values never overwrite raw; every number shown traces to a raw row, a file sha256 and a batch.

Layers (new schemas, admin-only; public API roles get no grant):
- **raw** (`raw.file_batch`, `raw.row`): one row per source CSV row, ALL source columns verbatim as jsonb plus `file_sha256`, `file_name`, `row_number`, `batch_id`, `source_manifest` (grain, key, parser version, collected window). Re-delivering a file is a no-op (batch keyed by sha256). Raw `raw`/`meta`/`areas`/`issues` JSON columns kept as-is.
- **stage** (typed, per source family): parsed types, trimmed strings, units made explicit (`price_unit` total | per_month | per_sqft; `area_unit`), a `native_id` (MagicBricks id=<hex>, SquareYards trailing id; the listing identity) and a `content_hash` used ONLY as fallback identity and cross-source hint (never part of identity when it contains price or area), plus `area_card` and `area_slug` staged separately. Staging records every parse note and issue code from the file AND our own checks (`implausible_total` is recomputed per listing_type).
- **fact** (public-facing model, extends today's `entity`/`observation`): `listing` (one per native id (content hash fallback) across files and days) and `listing_observation` (one per sighting, never overwritten: price, area, observed_at, batch) so price history accumulates; `listing_type` (sale | rent), `segment` (residential | commercial), `ptype` incl. commercial types (office, shop, showroom, warehouse, commercial_land), `area_basis` (carpet, built_up, super_built_up, unknown), `price_role` (asking | rent | starting | registered), evidence tier A/B/C/X, locality and city ids with the resolution method and score.
- **geo** (`locality_dictionary` per city built from titles/raw plus gazetteers, `locality_review` queue, never silently guessing; existing Ahmedabad gazetteer reused) and **project** tables (GujRERA project, unit type, extensions) that ENRICH existing project entities.
- **context** (Jantri nodes and rates, AUDA, Adani, DeshGujarat) in their own tables, labelled context-only, never read by the blend.
- **publish**: existing sale residential cards stay on today's path unchanged; new `market_card_calc` (listing_type, segment, ptype, area_basis) per `docs/platform/DATA_MODEL_PLAN_RENT_COMMERCIAL.md`; public views aggregates-only; the raw and stage schemas are admin-only.

Every stage and fact row carries parser_version, rule_version, first_seen, last_seen; each batch writes a coverage record; quarantine rows have reason codes (unit_conflict, city_mismatch, price_outlier, area_outlier, locality_ambiguous). Bounds are per listing type (rent Rs per sqft per month 10 to 100 is a soft signal only). Locality: dictionary keyed on (city, normalised name), exact match, corridors never resolve, admission needs min listings from 2 families or a GujRERA or Jantri village match. Rules: junk or missing URL is a provenance flag only; tiers A/B feed locality ranges, C city summaries, X quarantined and kept; rent never blends with sale; commercial never with residential; ranges use 15 percent widening and the existing no-trim spread rule; every import writes a SOURCE_LEDGER entry, a backup precedes the first commit, and publish plus canary follow.

Transport (done and working): private GitHub prerelease `data-drop-YYYY-MM-DD` on automationsbyelite/PropertyAtlas, `gh release download`, sha256 against MANIFEST.json, files kept under /root/atlas-data (and copied to the server drop folder for the import job). Weekly or daily drops follow the same path; an idempotent `atlas-platform ingest-drop <dir>` command replaces ad hoc scripts.

## 4. Questions for the Mac session (send now)
1. Does the original MagicBricks and SquareYards card text carry a carpet, built-up or super area label that the parser drops? (basis is unknown on about 95% of listings.)
2. Why are GujRERA latitude and longitude empty although the manifest says they are joined? Can the 11-24 export's coordinates, or a geocode, be supplied?
3. Can locality be captured at parse time (title tail, `locality` in raw) as a first-class column for MagicBricks?
4. For commercial, is the price per month or total for sale? (listing_type says commercial_sale; confirm no rent mixed in.)
5. Will collections repeat (daily or weekly) so that observations form a real time series?
6. SquareYards: for the rows whose link slug says `sq-yd` or `sq-m` while raw.area says sqft with the same number, which unit is true (the slug or the label)?
7. MagicBricks: of the two areas (slug and card), which is carpet and which is super built-up? Please add both as columns with a label, not one merged area.

## 5. Mac answers (2026-11-26, relayed by the coordinator) and what they change
- **MagicBricks basis is known** (parser v3): `area_card_basis` is carpet or super_built_up (0 unknown) from the matched selector. The slug area is SUPER BUILT-UP (exact match on 4,466 of 4,466 super cards); carpet cards have a slug/card median ratio of 1.44. Stage `area_card_*` and `area_slug_*`. This supersedes findings 1 and 12: the unknown bucket shrinks sharply and locality price per sqft cards per basis become possible. Carpet and super are NEVER pooled and never converted into each other unless a sourced factor exists.
- **SquareYards unit**: the slug unit is right (681 sq-yd rows, 0 sq-m): when the slug number equals floorSize the slug unit is used; `area_slug_unit` and `area_slug_sqft` are added. This supersedes finding 11: those rows are NOT tier X once v3 supplies `area_slug_sqft` (keep tier X for any row where the unit is still conflicting).
- **Native ids**: `listing_id_native` and `listing_id` are on every file (finding 13 satisfied).
- **Locality** is now a parsed column (filled on 13,562 of 15,104 sale and 12,072 of 13,091 rent rows; commercial uses a title-derived `locality`). The locality dictionary and its exact-match, corridor and admission rules still apply on top of it.
- **Commercial** `price_inr` is a TOTAL sale price; rent exists only in magicbricks_rent.
- **GujRERA latitude and longitude do not exist** and the columns are removed (no project map from this source; geocoding would be a separate, labelled step).
- **Cadence**: daily plus a full Monday re-crawl, append-only (observations become a real weekly series).
- **Delivery**: build against the FULL re-export `data-drop-2026-11-26-v3` (every row carries these fixes); do NOT import the v1 latest files. The v2 delta drop is superseded by v3.
