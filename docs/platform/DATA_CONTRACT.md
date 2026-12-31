# Realty Atlas data contract (server platform + Mac atlas-engine)

Binding for every importer, normaliser, API and UI. Nash, 2026-11-25: build robust, scale-ready, with no bottlenecks on small data-type issues.

| Concern | Rule |
|---|---|
| Money | Integral `Decimal` rupees (lakh/crore expanded), stored as `numeric`. Never float. Never `0` for missing |
| Missing vs zero | Missing/unparseable → `NULL` + flag `missing`; a source's literal 0 → `NULL` + flag `source_zero`; the raw value is always kept |
| Area | `Decimal` sqft plus `area_basis` (carpet / built_up / super_built_up / unknown) plus `area_unit_src`. Factors: sqyd 9, sqm 10.7639, acre 43560, hectare 107639. Unknown unit → keep raw, no conversion. An inferred unit carries a flag (for example `sqm_inferred`) |
| Dates | ISO `date`. Periods as `period` text with an explicit grammar (`Q1.2026-27`, `Mar-2025`) and a separate `provisional` boolean, never a suffix stripped in the UI |
| Identity | Each source's stable ID is entity identity; changes become dated versions; a missing listing is UNKNOWN |
| Areas (geo) | Explicit `area` hierarchy (country > state > district > city > locality). Every series point has an FK to the level its source allows. Specific alias wins ("South Bopal" before "Bopal"); ambiguous → review |
| Names | `name_norm` = lowercase alphanumerics; the phase and legal form are kept in separate fields |
| Measures | Enum of 7 types; one source = one measure; never blended across types; each report or base kept separate (no splicing) |
| Confidence | Every derived value carries a confidence and flags; the UI tier comes from these, never from guesses |
| Provenance | Every row: `source_id`, `batch_id`/`snapshot_sha256`, `parser_version`, as-of date |
| Personal data | Only in the `pii` vault (encrypted, audited reads, retention 180 days, erasure within 30 days); never in snapshots, logs, exports or public views |
| Scale | Every import is batched, idempotent and resumable; a state or city is added as data rows plus a source config, never as a schema change; indexes on (source_id, source_key), (area_id, period); no row-by-row network calls in hot paths |
| Validation | Every new source gets a golden-fixture test plus a cross-source overlap check before load (the NHB FY24 lesson) |

## Import size limit (measured 2026-11-25)

`tools/bench_import.py` ran a full GujRERA stage and commit (5.77 MB, 17,129 rows): **peak RSS 123 MB**, about 14.4 MB of RSS per MB of input. The jobs container is capped at 768 MB.

**Supported limit until Task 9 (streaming):** 20 MB or 60,000 rows per file. A larger file is rejected and ledgered before it is read.

The admin import screen must show this limit.

## Price roles (2026-11-25)
Each observation stores a typed `price_role` (`asking` | `auction_reserve`), detected once at write time (migration 0008). **Every asking-price consumer filters on `price_role = asking`:** the blend, the Budget lens, price cards and coverage. Name strings are never used for this. The live DB keeps 146 auction-reserve rows, reported separately by `report.context_price_rows()`.

## Postgres connection budget (2026-11-25)
`max_connections` is 100 on the realty-atlas db container (shared by every service). Every service uses a bounded pool or a fixed number of connections; nothing opens a connection per request.

| Consumer | Limit | Where |
|---|---|---|
| Public API | pool max 10, min 1, wait 2 s | `api/app.py` `POOL_MAX` |
| Admin | pool max 4 | `admin/` (Task 4) |
| Jobs (import, publish, CLI) | at most 4 | one connection per command |
| Reserved (superuser, migrations, backups) | 3 | Postgres `superuser_reserved_connections` |

Budget total is 21 of 100, leaving headroom for a second API replica. A request that cannot get a connection within 2 s returns `503 {"error": "service_unavailable"}`; it is never queued without bound. Test: `tests/test_api.py::test_fifty_concurrent_requests_never_exceed_the_pool_cap`.

## Origin-family independence (Codex 2026-11-25)
Separate site names are not separate families. Each published-rate source carries `independence` = `evidenced` | `unverified` | `dependent:<parent>`.
- `dependent` sources merge into their parent's family.
- **All `unverified` published-rate sources together count as ONE family** until lineage evidence (method, sample, underlying source, non-overlapping listings) shows they are independent.
- Only `evidenced` sources count separately toward the 2/3-family tiers and the 40% gate.

Tests: three identical republished rates with common lineage = 1 family; three evidenced independent inputs = 3 families.

## Published cards, types and bases (2026-11-25)
- A price card is per `(locality, ptype, area_basis)`. `ptype` is `flat | house | plot` mapped in ONE place (`normalise.canonical_ptype`); a generic "Residential" is decided by the listing title and stays unmapped if the title is silent or names both. `area_basis` must be `carpet | built_up | super_built_up`: an `unknown` basis never enters any figure, range or Budget-lens size. Commercial is never mapped.
- A count that cannot be established is NULL with a status (`no_records_in_export`, `no_match_in_export`, `updating`), never 0.
- Declared GujRERA `min`/`max` are `declared_unit_price_min/max` ("promoter-declared unit-price bounds (verify in register)"), with `price_quality` and, when reversed, `bounds_swapped` plus a `quality_note`. They are never asking prices or a total project cost.

## Provenance of dates (2026-11-25)
- `import_ledger.date_basis` has NO default. `source_observed` needs the source's own collection date as `as_of` and an `evidence_note`; `as_of` may not be after `acquired_at` (both IST calendar days; DB CHECK, importer `future_source_date`, admin form message).
- `acquired_only` is the admin form default ("Is the source's collection date known? No"): `as_of` is the day we received the file, and it never produces a published `price_as_of`, "updated" date or trend.

## Fail closed (2026-11-25)
A switch, import commit/rollback or alias assignment marks the affected stored cards `suppressed` in the same transaction; views then show tier `updating` with no numbers until `publish()` succeeds. A failed refresh stays visible in the admin with a Retry button.
