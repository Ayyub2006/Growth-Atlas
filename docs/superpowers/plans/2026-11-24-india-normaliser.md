# India-scale Normaliser Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:test-driven-development; execute task by task.

**Goal:** One normalisation layer that turns messy per-source values (RERA numbers, geography, unit types, names, ranges) into canonical typed fields with confidence and provenance, designed to add a state or a source by data, not code.

**Architecture:** New modules under `atlas_engine/formats/values/` (existing `Value` + confidence ladder 1.0/0.9/0.6/0.3, total and bounded) plus `atlas_engine/geo/` (data-driven hierarchy). A typed `project` table (migration 0012) is filled by a GujRERA projector from stored snapshots, idempotent like `listing_observation`. Rules live in YAML per state/source; code stays generic.

**Tech Stack:** Python 3.12, Decimal, rapidfuzz (already used), YAML data files, Postgres.

**Spec:** this plan + evidence profile of `gujrera_gujarat_projects_2026-11-24.csv` (17,129 rows): 6,554 blank pins (38%); 6,700 cost ranges with min>max; dist_code disagrees with district name on 4 Vadodara rows (VADO 2949 vs 2945); 4 project types; 999 project names collide after stripping punctuation; free-text inventory types.

## Global Constraints
- Every normaliser is total: never raises, input capped (`MAX_INPUT=256`), returns `Value`-style result with `raw`, `confidence`, `notes`, `ok`.
- Raw value is always preserved next to the canonical one; blank stays blank, never 0.
- No personal data enters any normaliser output; names of individuals are out of scope.
- Unverified reference data (LGD codes, transliterations) is labelled `unverified: true` in the data file and never presented as fact.
- `make check` green before every commit; tests first.

## Review Focus
- RERA number with unexpected shape (extra segment, lowercase, unicode digits, trailing spaces) must return `ok=False` with raw kept, not raise.
- District/PIN conflict (district says Vadodara, PIN is Ahmedabad's): flag `geo_conflict`, keep both, do not silently pick.
- Min cost > max cost: swap with `swapped` note; equal or missing: keep as is.
- Inventory text mixing classes ("RESIDENTIAL & SHOPS"): class `mixed`, not residential.
- Name key must be stable across re-runs and must not merge "Sun Aspire" with "Sun Aspire 2" (phase kept as a separate field).

---

### Task N1: RERA registration number parser
**Files:** Create `formats/values/rera.py`, `config/rera/gujarat.yaml`; Test `tests/formats/values/test_rera.py`
**Interfaces:** Produces `parse_rera(text: object) -> ReraNumber(raw, state_code, kind, district, authority, serial, registered_on, confidence, notes, ok)`. Per-state patterns come from YAML (`states: {GJ: {pattern, groups}}`); unknown state prefix returns `ok=False, notes=("unknown_state_format",)`.
- [ ] Failing tests: `PR/GJ/AHMEDABAD/AHMEDABAD CITY/Others/RAA01234/010121` parses (state GJ, kind PR, serial RAA01234, date 2021-01-01); lowercase/extra spaces/Gujarati digits tolerated; garbage returns `ok=False`; the 17,129 real numbers from a fixture sample parse at >=99% (report failures).
- [ ] Implement from YAML patterns; date `DDMMYY` resolved with 2000+ pivot noted.
- [ ] Commit.

### Task N2: Geography hierarchy and PIN validator
**Files:** Create `atlas_engine/geo/__init__.py`, `geo/resolve.py`, `config/geo/gujarat.yaml` (35 districts + talukas generated from the CSV, aliases, `unverified: true` LGD codes), `config/geo/pin_prefix.yaml`; Test `tests/geo/test_resolve.py`
**Interfaces:** Produces `resolve_geo(state, district, taluka, pin, geo) -> GeoMatch(state_code, district_id, taluka_id, pin, pin_ok, confidence, notes)`; notes include `geo_conflict`, `pin_blank`, `pin_invalid`, `district_alias`.
- [ ] Failing tests: alias and case variants resolve; VADO code with Vadodara name consistent; district Vadodara + PIN 380xxx -> `geo_conflict`; blank PIN -> `pin_blank` (not an error); unknown district -> ok False, raw kept.
- [ ] Implement (exact, alias, fuzzy>=0.9 via rapidfuzz); PIN must be 6 digits, first digit 1-9; prefix table used only to warn.
- [ ] Commit.

### Task N3: Unit-type taxonomy
**Files:** Create `formats/values/inventory.py`; Test `tests/formats/values/test_inventory.py`
**Interfaces:** Produces `parse_inventory(text) -> Inventory(raw, unit_class, bhk, label, confidence, notes, ok)` where `unit_class` in {residential, commercial, plot, mixed, other}. Reuses `parse_bhk`.
- [ ] Failing tests: "2 BHK" -> residential, bhk 2; "Shop", "Office" -> commercial; "RESIDENTIAL & SHOPS" -> mixed; "Plot", "Row House", "Villa", "Studio", "1 RK" classified; Gujarati/Hindi terms for flat/shop; unknown -> other with `unmapped` note.
- [ ] Implement with keyword tables in YAML.
- [ ] Commit.

### Task N4: Project and developer name key
**Files:** Create `formats/values/names.py`; Test `tests/formats/values/test_names.py`
**Interfaces:** Produces `name_key(text) -> NameKey(raw, key, phase, tokens_removed, confidence, ok)`. Key = NFKC, casefold, punctuation and legal-form tokens (pvt, ltd, llp, infra...) removed; phase/tower/block numbers split into `phase`.
- [ ] Failing tests: "SUN ASPIRE" / "Sun  Aspire." same key; "Sun Aspire 2" same key, phase "2"; legal forms stripped for developers; stable across runs; empty -> ok False.
- [ ] Implement.
- [ ] Commit.

### Task N5: Vocabulary mapper
**Files:** Create `formats/values/vocab.py`, `config/vocab/gujrera.yaml`; Test `tests/formats/values/test_vocab.py`
**Interfaces:** `map_vocab(text, vocab) -> VocabValue(raw, canonical, confidence, ok)`; unmapped returns canonical None with `unmapped` and is counted by the caller.
- [ ] Failing tests: the 4 GujRERA project types map to canonical {residential, mixed, commercial, plotted}; status strings map; unknown value is preserved and flagged.
- [ ] Implement; commit.

### Task N6: Typed `project` table and GujRERA projector
**Files:** Create `migrations/0012_project.sql`, `formats/project_projector.py`; Modify `cli.py` (`project-gujrera`); Test `tests/test_project_projector.py`
**Interfaces:** Consumes N1-N5 and existing `parse_price`, `parse_date`, `parse_area`. Produces idempotent UPSERT into `project(prj_reg_id PK, rera_*, state_code, district_id, taluka_id, pin, name, name_key, phase, project_class, status, cost_low, cost_high, cost_swapped, start_date, completion_date, months_delayed, units jsonb, flags text[], confidence, parser_version, snapshot_sha256)`; never stores professional lists.
- [ ] Failing tests with the 20 stored fixtures: cost swapped flag set when low>high; blank pin stays NULL with `pin_blank` flag; re-run is a no-op (unchanged count); personal fields absent.
- [ ] Implement; run over the live snapshots; print a summary of flags and unmapped counts.
- [ ] Commit.

### Task N7: Docs and coverage report
- [ ] Add `docs/NORMALISER.md` (how to add a state: one YAML per layer), update FEATURE_LEDGER, report flag/unmapped counts over all GujRERA rows crawled so far.

---

## Plan revision 1 (after Fable PLAN review, 2026-11-24; evidence checked against the 17,129-row CSV)

- **N6 cost:** the detail fields `estimatedCost` and `totalProjectCost` are different quantities, so the project table stores both as labelled (`estimated_cost`, `total_cost`) with flag `cost:inverted`; never reorder. Only the search-CSV `min/max cost` pair follows the server contract (swap when both > 0 and min > max, `bounds_swapped=true`); 39% of CSV rows are inverted, which suggests mislabelled source columns, reported to Atlas. The adapter must capture cost fields first (extend `PROJECT_FIELDS`, then reparse).
- **N1 RERA:** anchored parse: head = kind/state/district/taluka/authority; `serial` = first `[A-Z]{3}\d{5}`; tail = `amendments[]`, `extensions[]`, `dates[]`; `registered_on` = first date, `extended_to` = last. Real numbers have 6 to 9 slash segments (6: 8,842; 7: 6,585; 8: 1,360; 9: 342). The `project` primary key is the numeric `prj_reg_id`, never the registration number. YAML holds an ordered list of anchored regexes per state; only `state_code`, `kind`, `serial` are mandatory. Date years bounded 2016..today+15.
- **N6 upsert:** `WHERE (EXCLUDED.parser_version, EXCLUDED.observed_at) >= (project.parser_version, project.observed_at)`; three-way test: same snapshot no-op, newer wins, older never regresses. `_repaired` documents mark numbers `SUSPECT`. `parser_version` stays an integer. `confidence` = min of component confidences; namespaced flags (`pin:blank`, `geo:conflict`, `rera:unparsed`, `cost:inverted`, `date:order`); mirror `needs_review` and `usable`.
- **N4:** drop the developer name key (promoters are often individuals). Project `name_key` is a grouping key only and any grouping includes `district_id`. Phase split only on explicit tokens (`phase|tower|block|wing|part`) or a `-N` separator; trailing numbers otherwise stay in the key. Legal-form strip list is true suffixes only (pvt, ltd, llp, limited, private).
- **N6 privacy:** free text (`name`, `address`, `description`) passes `redact_contacts` before insert; a test plants phone, email and PAN and asserts none reaches the row.
- **N2 geo:** resolve district name, `dist_code`, the RERA-number district and the PIN independently and emit `geo:conflict(<pair>)`. `dist_code` is a source alias, not an id (8 districts have 2 to 3 codes). Taluka and district lists derived from the CSV are labelled `source_derived: true` and `unverified: true`.
- **Order:** N5 (vocab), N3 (inventory, built on N5 plus `parse_bhk`, with Gujarat terms: tenement, bungalow, duplex, penthouse, godown, showroom, shed, farm house), N1, N4, N2, adapter capture of cost, N6, N7. `months_delayed` is taken from the source field, never computed; add `date:order` when completion < start.
