# Realty Atlas Plan 1: Data Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A tested, server-side data platform on ucrscraper that imports files and engine bundles through the duplicate guard, keeps a source ledger, stores contacts in a locked vault, and computes the blended locality figures and display tiers.

**Architecture:** A Python package `atlas_platform` (same stack as the Mac atlas-engine) lives in `platform/` of the existing private repo `automationsbyelite/PropertyAtlas`. It runs in Docker on ucrscraper as Compose project `realty-atlas` with its own PostGIS. Everything is driven by a CLI (`atlas-platform …`); the admin web UI, the public site and Ads Manager are Plans 2–4 and read from this database.

**Tech Stack:** Python 3.12, uv, psycopg 3, PostgreSQL 16 + PostGIS 3.4 (image `postgis/postgis:16-3.4`), pytest, ruff, Docker Compose.

**Spec:** `docs/superpowers/specs/2026-11-24-realty-atlas-platform-design.md` (the copy in the server repo `/root/realty-atlas`; Task 0 copies it into PropertyAtlas `docs/platform/`). Sections used: §7, §15a, §15b, §16a–g.

**Later plans (not this one):** Plan 2 public site (Next.js, SEO, maps), Plan 3 Ads Manager + leads + CRM, Plan 4 engine contact vault on the Mac (run by the Mac session).

## Global Constraints
- Host: `ssh ucrscraper` (vmi3710203). Code lives in `/opt/realty-atlas` (a clone of PropertyAtlas, branch `platform/plan1`). Never touch `/opt/ucr-lead-engine` or its containers, network or credentials.
- Compose project name `realty-atlas`. Memory limits: db `1g`, jobs `768m`. Postgres binds **127.0.0.1:5440** only. No published public ports in this plan.
- No deploys or restarts between **14:00–23:00 UTC** (Lead Engine agent hours).
- Secrets come only from `/opt/realty-atlas/platform/.env` (never committed). `.env.example` is committed.
- One green-light command: `make check` in `platform/` (ruff + full pytest against a disposable test DB).
- Measure types are an enum and never mixed: `asking_price`, `registered_txn_index`, `lender_valuation_index`, `statutory_rate`, `supply`, `rent`, `context`.
- No invented numbers. Thin data yields a range, "coming soon" or "Tracking this area", never a fabricated value.
- Contacts are written only to schema `pii`. Role `atlas_public` must be unable to read `pii` (enforced by grants and tested).
- Every import attempt, success or failure, writes an `import_ledger` row.
- Commits end with the attribution lines in the session's system reminder.

## Review Focus
1. **The same file re-imported with a later as-of date** must re-observe (update `last_seen`), never insert duplicates. Test in Task 3.
2. **A price in lakh or crore text with commas, or an area in sq.yd, sq.m or acre** must normalise exactly (for example "₹ 1.21 Cr" → 12,100,000; 100 sq.yd → 900 sqft). Test in Task 2.
3. **A GujRERA row whose min cost is above its max** keeps the raw values, gets swapped normalised values and `bounds_swapped=true`, and never enters the asking-price blend. Test in Task 5.
4. **Three families with one wild outlier** (4,000 / 4,200 / 30,000) must yield a range of ₹4,000–4,200 with a flag, never ₹9,280. Test in Task 7.
5. **An unknown locality name** goes to the review queue; the row is kept, never silently dropped. Test in Task 6.

---

### Task 0: Repo, container and database on ucrscraper

**Files:**
- Create: `platform/pyproject.toml`, `platform/Makefile`, `platform/Dockerfile`, `platform/docker-compose.yml`, `platform/.env.example`, `platform/src/atlas_platform/__init__.py`, `platform/src/atlas_platform/db.py`, `platform/tests/conftest.py`, `platform/tests/test_smoke.py`
- Copy: the spec and this plan into `docs/platform/`

**Interfaces:**
- Produces:
  - `atlas_platform.db.connect(dsn: str | None = None) -> psycopg.Connection`, which reads `DATABASE_URL` when no DSN is given;
  - pytest fixture `db` (a transaction rolled back after each test, on database `atlas_test`).

- [ ] **Step 1:** On ucrscraper, `git clone` PropertyAtlas into `/opt/realty-atlas` and check out a new branch `platform/plan1`. Copy the spec and this plan into `docs/platform/`.
- [ ] **Step 2:** Write `docker-compose.yml`:
  - service `db`: `postgis/postgis:16-3.4`, `mem_limit: 1g`, port `127.0.0.1:5440:5432`, volume `realty_atlas_pg`;
  - service `jobs`: built from the Dockerfile (python:3.12-slim + uv), `mem_limit: 768m`, `network_mode` limited to the project's default network.
- [ ] **Step 3: Write the failing test** `test_smoke.py::test_postgis_available`, which asserts that `SELECT PostGIS_Version()` returns a string starting with "3.4".
- [ ] **Step 4:** Run `docker compose -p realty-atlas run --rm jobs make test`. Expected: FAIL with no connection or no extension.
- [ ] **Step 5:** Implement `db.connect`, the conftest that creates `atlas_test` with `CREATE EXTENSION postgis`, and the `Makefile` targets `check` (`ruff check` + `pytest -q`) and `test`.
- [ ] **Step 6:** Run `make check` in the jobs container. Expected: PASS, 1 test.
- [ ] **Step 7:** Commit "chore(platform): scaffold atlas_platform on ucrscraper".

### Task 1: Schema and locked contact vault

**Files:**
- Create: `platform/migrations/0001_core.sql`, `platform/migrations/0002_pii_vault.sql`, `platform/src/atlas_platform/migrate.py`, `platform/tests/test_schema.py`

**Interfaces:**
- Produces these tables:
  - `source_registry(id text pk, origin_family text, measure_type measure_type, routes jsonb, licence_note text, enabled bool default true)`
  - `import_ledger(batch_id uuid pk, source_id, route text, file_sha256 text, as_of date, rows_in int, inserted int, versioned int, skipped int, held int, quarantined int, linked int, outcome text, reason text, operator text, created_at timestamptz)`
  - `staging_row(batch_id, row_no, raw jsonb, norm jsonb, verdict text)`
  - `entity(id bigserial, source_id, source_key text, unique(source_id, source_key), first_seen date, last_seen date)`
  - `observation(entity_id, batch_id, as_of date, fields jsonb, unique(entity_id, as_of, fields_hash))`
  - `series_point(source_id, measure_type, area_id bigint NOT NULL REFERENCES area, source_label text, period text, base text, value numeric, unique(source_id, area_id, period, base))`. A CHECK, through trigger `series_area_level_ok`, rejects a series point whose area level is not allowed for that source: RBI and NHB allow `country` and `city` only.
  - `area(id bigserial, level area_level, name text, parent_id bigint REFERENCES area, state_code text, geom geometry(Geometry,4326), UNIQUE(level, parent_id, name))`, where `area_level` is the enum `country`, `state`, `district`, `city`, `locality` (Codex 2026-11-24: an explicit hierarchy).
  - `area_alias(alias text, area_id, source_id)` and `locality_review(raw_name, city_area_id, source_id, first_seen)`; localities are `area` rows with level `locality`.
  - `pii.contact(id, entity_id, source_id, kind text, value_enc bytea, first_seen, last_seen)`, `pii.access_log(who, at, reason, contact_id)`
  - `published` schema (empty in this plan)
- Produces `migrate.apply(conn) -> list[str]` (the applied file names).

- [ ] **Step 1: Write failing tests:**
  - `test_tables_exist`: every table above is present.
  - `test_public_role_cannot_read_pii`: as role `atlas_public`, `SELECT 1 FROM pii.contact` raises `InsufficientPrivilege`.
  - `test_pii_value_is_encrypted`: after inserting through `pii.put_contact()`, `value_enc` does not contain the plaintext bytes.
  - Codex review 2026-11-24, implementing spec §16c.2 in full. The vault is not complete without these:
    - `test_read_is_audited`: `pii.read_contact(contact_id, reason)` returns the plaintext and writes exactly one `pii.access_log` row with `who` = `session_user`, `at` and `reason`. Calling it with an empty `reason` raises an error and writes nothing.
    - `test_actor_cannot_be_spoofed` (Codex 2026-11-24): there is NO `who` parameter, and the actor comes from the authenticated DB login (`session_user`). Each admin has their own login role, a member of `atlas_admin`; the web admin (Plan 2) connects as the signed-in admin's role. Calling as `admin_alice` logs `admin_alice`, and setting `application_name` or any GUC to another name does not change the logged actor.
    - `test_direct_select_denied`: roles other than `atlas_admin` cannot `SELECT` from `pii.contact`. `atlas_admin` reads ONLY through `pii.read_contact`, a SECURITY DEFINER function; a direct table SELECT is revoked even for `atlas_admin`.
    - `test_purpose_and_retention_recorded`: every contact row carries `purpose` (enum: `dedupe`, `seller_identity`, `ad_outreach`) and `retain_until` = `last_seen` + 180 days, NOT NULL.
    - `test_retention_purge`: `pii.purge_expired(today)` deletes rows past `retain_until` and writes a non-PII receipt to `pii.erasure_receipt(contact_id, entity_id, reason='retention', at)`.
    - `test_erasure_request_deadline`: `pii.request_erasure(entity_id, requested_by)` creates `pii.erasure_request(id, entity_id, requested_at, due_by = requested_at + 30 days, done_at)`. `pii.process_erasures(now)` removes every matching contact's ciphertext, sets `done_at`, and writes a receipt that holds no contact value. After processing, no ciphertext remains for that entity and the receipt exists.
    - `test_overdue_erasure_alert`: `pii.overdue_erasures(now)` returns any request past `due_by` with `done_at` NULL.
  - Produces: `pii.read_contact(contact_id bigint, reason text) returns text`, `pii.request_erasure`, `pii.process_erasures`, `pii.purge_expired`, `pii.overdue_erasures`.
- [ ] **Step 2:** Run `pytest tests/test_schema.py -v`. Expected: FAIL.
- [ ] **Step 3:** Write the migrations.
  - pgcrypto `pgp_sym_encrypt`, keyed by `ATLAS_PII_KEY` from `.env`, passed as a session setting and never logged.
  - Function `pii.put_contact(entity_id, source_id, kind, value)`.
  - Revoke all on schema `pii` from PUBLIC and `atlas_public`; grant `published` to `atlas_public`.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit "feat(platform): core schema + encrypted admin-only contact vault".

### Task 2: Normalisers

**Files:**
- Create: `platform/src/atlas_platform/normalise.py`, `platform/tests/test_normalise.py`, `platform/tests/fixtures/drive_sample_head.csv` (the first 200 rows of the Drive sample, with no contact columns)

**Interfaces:**
- Produces:
  - `parse_price_inr(text: str) -> Decimal | None`
  - `area_to_sqft(value: Decimal, unit: str) -> Decimal`, with units `sqft`, `sqyd`, `sqm`, `acre` and factors 1 / 9 / 10.7639 / 43560
  - `parse_date(text: str) -> date | None` (accepts `dd/mm/yyyy` and ISO)
  - `normalise_name(text: str) -> str`

- [ ] **Step 1: Write failing tests:**
  - `parse_price_inr("₹ 1.21 Cr") == 12100000`; `parse_price_inr("₹ 75 L") == 7500000`; `parse_price_inr("45,00,000") == 4500000`; `parse_price_inr("Price on request") is None`
  - `area_to_sqft(100, "Sq.Yd.") == 900`; `area_to_sqft(1, "Acre") == 43560`; `area_to_sqft(10, "Sq.Mt.") == Decimal("107.639")`
  - `parse_date("28/04/2023") == date(2023, 4, 28)`
  - `normalise_name("  Sabar Kantha ") == "sabarkantha"`
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement with `Decimal` only (no floats). Unit aliases are case- and punctuation-insensitive.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit.

### Task 3: Import pipeline with the duplicate guard

**Files:**
- Create: `platform/src/atlas_platform/importer.py`, `platform/src/atlas_platform/guard.py`, `platform/tests/test_guard.py`

**Interfaces:**
- Consumes: Task 1 tables, Task 2 normalisers.
- Produces:
  - `stage(conn, path: Path, source_id: str, mapping: Mapping, as_of: date | None, operator: str) -> GuardReport`
  - `commit(conn, batch_id: UUID) -> GuardReport`
  - `rollback(conn, batch_id: UUID) -> None`
  - `GuardReport` dataclass with fields `rows_in, exact_dupes, already_present, versioned, held, quarantined, linked, to_insert, reobserved, blocked_reason: str | None`
- `Mapping` = `dict[str, str]` (our field → file column), saved per source in `source_registry.routes['mapping']`.

- [ ] **Step 1: Write failing tests** (one per §16e rule):
  - `test_same_file_blocked_but_reobserved`: the same file staged twice with as-of 2026-11-24, then 2026-12-01. The second gives `blocked_reason="same_file"`, inserted 0, `reobserved == entity count`, and every entity's `last_seen` = 2026-12-01.
  - `test_in_file_exact_dupes_collapsed`: two identical rows give `exact_dupes == 1`.
  - `test_unchanged_entity_is_idempotent`: same ID, same fields gives `already_present == 1`, versioned 0.
  - `test_price_drop_creates_version`: ID X at ₹80 L on 2026-11-01, then ₹75 L on 2026-11-20. Two observations exist, `entity` count is 1, and `price_history(X)` returns [8000000, 7500000].
  - `test_contradiction_held`: the same as-of date with a different price gives `held == 1`, and nothing is written for that row.
  - `test_artefact_cluster_quarantined`: the 111-row Jahangirpura fixture (same title, price and coordinates; 111 different areas) gives `quarantined == 111`.
  - `test_cross_source_link`: a Square Yards row and a Magicbricks row with the same type and BHK, area within 3%, price within 3% and the same locality are `linked == 1`; supply counts 1 and two price observations are kept.
  - `test_missing_entity_is_unknown`: an entity absent from a later batch keeps `last_seen` unchanged and is never marked sold.
  - `test_every_attempt_ledgered`: a failed import (missing mapped column) still writes an `import_ledger` row with outcome `failed`.
- [ ] **Step 2:** Run `pytest tests/test_guard.py -v`. Expected: all FAIL.
- [ ] **Step 3:** Implement `stage` (staging rows + verdicts), `commit` (one transaction), `rollback` (calls `pii.erase_entity(entity_id, 'rollback')` for every entity the batch first created, BEFORE deleting them, because the FK is RESTRICT; then deletes the batch's observations and those entities, and restores `last_seen` from the remaining observations). Test: rolling back a batch that created an entity with a contact leaves no `pii.contact` row and writes a 'rollback' receipt and `price_history(conn, entity_id) -> list[Decimal]`.
  - Entity key = `source_key` when present, else sha256 of (title, price, area, lat, lon).
  - The artefact-cluster rule fires when ≥ 10 rows share source, title, price and coordinates but differ in area.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Add the CLI `atlas-platform import <file> --source <id> --as-of <date>`, which prints the GuardReport and asks for `--commit` to commit.
- [ ] **Step 6:** Commit "feat(platform): import pipeline with §16e duplicate guard".

### Task 4: Series import (NHB, RBI) and the ledger seed

**Files:**
- Create: `platform/src/atlas_platform/series.py`, `platform/tests/test_series.py`, `platform/seeds/sources.yaml`
- Copy: `data/seed/*.csv` from `/root/realty-atlas` into `platform/seeds/data/`

**Interfaces:**
- Produces:
  - `import_series(conn, path, source_id, measure_type, base: str | None) -> GuardReport`
  - `load_sources(conn, yaml_path) -> int`

- [ ] **Step 1: Write failing tests:**
  - Loading `nhb_residex_assessment_hpi_annexure3_fy25.csv` gives 250 series points (50 cities × 5 quarters), and Ahmedabad Mar-25 = 215.
  - Loading the RBI 18-city file gives 323 points, and All India Q1.2026-27 = 117.49.
  - Re-loading either file gives inserted 0.
  - The same city and period under two bases are both stored, and no splice exists.
  - `measure_type` is `lender_valuation_index` for NHB and `registered_txn_index` for RBI.
  - `test_scopes_distinct` (Codex): RBI "All India" maps to the `country` area India, and "Ahmedabad" to the `city` area Ahmedabad (parent Gujarat). They are different `area_id`s, and `coverage()` never reports the national value as Gujarat- or Ahmedabad-level evidence.
  - `test_index_cannot_attach_to_locality`: inserting an RBI point on a `locality` area raises an error.
  - Unknown city labels (for example "Gautam Buddha Nagar", "Bidhan Nagar (Excluding Rajarhat)") resolve through `area_alias` seeded in `sources.yaml`. Any label without an alias fails the import with the label named; nothing is auto-created.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement. `sources.yaml` lists every source in `/root/realty-atlas/docs/sources/SOURCE_LEDGER.md` with its family, measure type, routes and licence note.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit.

### Task 5: GujRERA project import

**Files:**
- Create: `platform/src/atlas_platform/gujrera.py`, `platform/tests/test_gujrera.py`, `platform/tests/fixtures/gujrera_head.csv` (the first 300 rows of the acquired file)

**Interfaces:**
- Consumes: Task 3 `stage`/`commit`.
- Produces `import_gujrera(conn, path, as_of) -> GuardReport`, stored with:
  - entity key = `entity_id`;
  - measure `supply`;
  - fields = raw and normalised bounds, `bounds_swapped`, start and completion dates, `ptype`, district, taluka.

- [ ] **Step 1: Write failing tests:**
  - For a row with min_cost_raw 10957500 and max_cost_raw 5368600, the normalised min is 5368600, the normalised max is 10957500, `bounds_swapped` is true, and the raw values are unchanged.
  - `blend_inputs(conn)` returns no row from source `gujrera`.
  - The district values "RAJKOT" and "Rajkot" both normalise to `rajkot`.
  - Blank versus zero (Codex audit 2026-11-24; the export wrote `norm=0` for blank raw values because JS `Number('')` is 0). **The normaliser recomputes from the RAW columns and ignores the file's `*_norm` columns.**
    - All 68 rows with blank `min_cost_raw` and `max_cost_raw` import with cost `None` and `price_quality='missing'`, never ₹0.
    - A raw `0` imports as `None` with `price_quality='source_zero'` and keeps the raw "0".
    - Rows flagged `missing` or `source_zero` are excluded from the blend, the Budget lens, the map legend and price-range cards: `priced_projects(conn)` excludes them.
    - A row with valid raw prices has `price_quality='ok'` and appears in `priced_projects`.
    - The report counts `missing == 68` and `source_zero == 257` (325 − 68), asserted on the full file in Task 8.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit.

### Task 6: Locality master and matching

**Files:**
- Create: `platform/src/atlas_platform/locality.py`, `platform/tests/test_locality.py`
- Seed from the Mac engine's `engine/config/gazetteer/ahmedabad.yaml` (read from the same repo).

**Interfaces:**
- Produces:
  - `match_locality(conn, raw: str, city: str) -> int | None`: exact match, then alias, then a normalised-name match. A miss inserts into `locality_review` and returns None.
  - `seed_gazetteer(conn, yaml_path) -> int`

- [ ] **Step 1: Write failing tests:**
  - "South Bopal" and "Bopal" resolve to different IDs.
  - "Prahladnagar" and "Prahlad Nagar" resolve to the same ID.
  - "Nowhere Nagar" returns None and creates one `locality_review` row.
  - An import row with an unmatched locality is still committed, with `locality_id` NULL.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit.

### Task 7: Blend engine (§16f)

**Files:**
- Create: `platform/src/atlas_platform/blend.py`, `platform/tests/test_blend.py`

**Interfaces:**
- Produces:
  - `FamilyInput(family: str, value: Decimal, weight: Decimal)`
  - `BlendResult(tier: Literal['figure','range','coming_soon'], figure: Decimal | None, low: Decimal | None, high: Decimal | None, outliers: list[str], insufficient_consensus: bool, families_used: int)`
  - `blend(inputs: list[FamilyInput]) -> BlendResult`
  - `blend_area(conn, locality_id, measure='asking_price', period=...) -> BlendResult`
- Rules, exact values from §16b.3 and §16f:
  - m = median; s = 1.4826 × MAD, floored at 1.4826 × 0.05 × m;
  - clamp to m ± 3s, cap each family's weight at 0.40 and renormalise;
  - an outlier is a raw value more than 3s from m;
  - agreeing families ≥ 3 → figure; 2 → range (min–max of agreeing); 1 → coming_soon; if the agreeing max/min > 1.25 → downgrade to range;
  - round figures to the nearest ₹50 and range bounds to the nearest ₹100.

- [ ] **Step 1: Write failing tests:**
  - `test_outlier_fixture`: 4000 / 4200 / 30000 at 0.4 / 0.4 / 0.2 gives tier `range`, low 4000, high 4200, `outliers == [family 3]`, `insufficient_consensus` true; figure is not 9280.
  - `test_three_agreeing`: 5000 / 5100 / 5200 equal weights gives tier `figure`, figure 5100.
  - `test_two_families_range`: 5400 / 6200 gives range 5400–6200.
  - `test_single_family`: gives `coming_soon`.
  - `test_spread_downgrade`: 4000 / 4600 / 5200 (max/min 1.3) gives `range`.
  - `test_source_leave_bounded`: dropping one family from a 4-family set moves the figure by no more than that family's capped weight share × its distance from the result.
  - `test_rounding_deterministic`.
  - `test_gujrera_excluded`.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement. Families are reduced to one figure per area first (the median of that family's observations in the period).
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit "feat(platform): robust blend with clamp + disagreement gate".

### Task 8: Load everything acquired and produce the first coverage report (go/no-go input)

**Files:**
- Create: `platform/src/atlas_platform/report.py`, `platform/tests/test_report.py`
- Output: `docs/platform/COVERAGE_<date>.md`

**Interfaces:**
- Produces `coverage(conn, city: str) -> CoverageReport`, with: localities known, localities with ≥ 1 / 2 / 3 asking-price families, tier counts, series cities, and GujRERA projects per district.

- [ ] **Step 1: Write a failing test:** on a fixture DB with 2 families in Bopal and 1 in Shela, `coverage` gives Bopal → range and Shela → coming_soon, with a share of 50% at range-or-better.
- [ ] **Step 2:** Implement, then run the test. Expected: PASS.
- [ ] **Step 3:** On ucrscraper, import:
  - the Drive sample (Square Yards and Magicbricks as two families);
  - the NHB and RBI series;
  - the GujRERA file (`scp` from `/root/realty-atlas/data/acquired/` to `/opt/realty-atlas/platform/data/acquired/`, verifying SHA-256 `b39f13b21a0cace0b871660f9bb34aec891300088a37f27b9d79b0082e9bad6d`).
  Each import goes stage → read the report → commit.
- [ ] **Step 4:** Write `COVERAGE_<date>.md` for Ahmedabad. It must state the §16b.5 gate (≥ 40% of indexed localities at range-or-better) and whether it passed. "Not passed" is an acceptable result; record it and do not change thresholds.
- [ ] **Step 5:** Update `/root/realty-atlas/docs/sources/SOURCE_LEDGER.md` stages to `imported` with the batch IDs, then run `make check` (expected all green) and commit.

---

## Execution notes
- The memory check before parallel work: on ucrscraper `free -g` must show ≥ 3 GB available before running containers alongside the Lead Engine. Otherwise run tasks sequentially.
- The Mac session (atlas-engine) is reachable via SendMessage ("Gujarat RERA endpoint request script"). Plan 4 (its contact vault) is sent to it after this plan's Task 1 defines `pii.put_contact`.

### Task 9 (pre-expansion, before any state beyond Gujarat): streaming imports
(Codex scale check 2026-11-25.) Replace the whole-file reads in `importer`:
- chunked CSV streaming;
- incremental SHA-256;
- staging written to `staging_row` in batches of 5,000;
- cluster grouping and the dedupe checks done in SQL (GROUP BY on the staging table), not in Python lists.

**Test:** a synthetic 2-million-row file imports with peak RSS under 512 MB (the jobs container limit is 768m), AND yields guard counts identical to the same data imported in 4 chunks. Duplicate, revision, held and re-observation semantics are unchanged (the full Task 3 test suite stays green).

**Until then:** the `MAX_IMPORT_BYTES` / `MAX_IMPORT_ROWS` guard (Task 3) blocks oversize files with a ledgered rejection.
