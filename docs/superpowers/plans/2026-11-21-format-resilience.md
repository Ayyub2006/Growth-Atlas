# Format-Resilience Layer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** The engine never breaks on a data-format surprise: every body is sniffed, decoded, parsed leniently, normalised into typed fields with provenance and confidence, and anything unusable lands in a quarantine table with a reason, never as an exception and never as silent loss.

**Architecture:** Three layers over the existing engine. RAW (immutable redacted snapshots, exists). STAGING (`record.fields` JSONB: whatever the adapter extracted, always saved). CORE (`listing_observation`: typed columns, each value carrying raw text, parse method and confidence; unknown fields kept in `extra`). A parse failure, a validation failure or a structural drift never throws out of the run: it writes a `quarantine` row (replayable when the parser version changes) and the crawl continues.

**Tech Stack (decisions from docs/tools/03_format_resilience_libs.md):** charset-normalizer (+ ftfy only on mojibake markers, stdlib NFC), puremagic-style sniffing (own thin layer, pure python), orjson then json5 then json-repair (every repair logged, never on money fields without validation), python-calamine (xls/xlsx), stdlib csv + own dialect fallback, dateparser (DMY, language whitelist, strict), rapidfuzz (locality matching), pydantic v2 (already), in-house Indian price/area/BHK normalisers. Avoid: aksharamukha (AGPL), unidecode (GPL), dlt (telemetry on by default), Scrapling fetchers, any LLM extraction in the crawl path.

**Spec:** `docs/tools/03_format_resilience_libs.md`, `docs/Gujarat_Realty_Atlas_Blueprint.txt` (sections 6, 7, 8), `docs/superpowers/plans/2026-11-20-collection-engine.md` (+ revision 1), `docs/DECISIONS.md`.

## Global Constraints

- Nothing in this layer may raise out of `Runner._handle_ok`: every public function returns a result object (`ok` flag, value, notes, error code). Unexpected exceptions are caught at the single boundary and become quarantine rows.
- No network access in this layer. No new fetch paths. Gate/robots/limiter/breaker are untouched.
- Contacts stay redacted: quarantine excerpts and issue details pass `redact_contacts` before storage; `raw_excerpt` max 500 chars; tests scan every new table.
- Never drop data: unknown fields go to `extra`; unparseable values keep `raw` and set the typed field null with `issues`.
- Bounded resources: decompress ratio cap 50x and 20 MB decoded; zip max 200 members; JSON depth cap 100; CSV max 200k rows; XLSX max 100 sheets/200k rows.
- Money rule: a price repaired by json-repair or parsed with confidence below 0.8 is stored with `price_confidence` and flagged `needs_review`; it is never silently "fixed".
- Units: sq yd (vaar) = 9 sq ft, sq m = 10.7639 sq ft, acre = 43560 sq ft, guntha = 1089 sq ft (Gujarat/Maharashtra convention), bigha is NOT converted by default (district-dependent): configured per source in YAML `units: {bigha_sqft: N}`; without it the area stays raw with `area_sqft` null and issue `bigha_unconfigured`.
- Files under 400 lines, functions under 50 lines; frozen dataclasses; tests first; `make check` green before every commit; commit only via `make check && git commit`.

## Review Focus

- Mojibake that decodes cleanly but wrongly (UTF-8 read as windows-1252): detected by marker and repaired, original bytes untouched (Task F1).
- A server that lies: `Content-Type: text/html` on a PDF, a gzip body with no `Content-Encoding`, an HTML error page served with 200 as JSON (F1/F2).
- JSON-LD/`__NEXT_DATA__` present but malformed or enormous: bounded and skipped, not fatal (F2).
- Price strings: "₹ 85 Lakh", "85 L", "1.2 Cr", "₹1,25,00,000", "85-90 Lac", "Price on request", "₹ 6,500/sq ft", Gujarati digits and words, "₹ 1.5Cr onwards": each parsed or null with raw kept (F3).
- Area strings with mixed kinds: "1200 sq ft (carpet) 1500 sq ft (super built-up)": both kept, kind labelled (F3).
- A structurally changed page (class renamed, wrapper added): fill-rate drop and skeleton change raise a drift warning and divert to quarantine instead of writing nulls (F4).
- Replay: a parser version bump reprocesses quarantined rows idempotently (F4).
- Schema evolution across Mac and VPS: a bundle written by a newer engine is importable by an older reader (unknown keys preserved) (F5).

---

## Plan revision 1 (Fable PLAN-gate, 2026-11-21): authoritative where it conflicts with the tasks below

**Re-sequenced tasks:** F0 boundary hardening and sandbox (new, first) -> F1 sniff/decode/containers/tabular canonicalisation -> F2 lenient JSON and own embedded-data extraction -> F3a numbers/price/area/BHK -> F3b dates/locality/gazetteer -> F4 CORE projection, drift, fallback selectors, replay -> F5 export and docs.

1. **Two exception boundaries, both total.** `snapshots.write` (extraction/decoding) and `runner._handle_ok`. Extraction failure (pdfplumber, zip, gzip, calamine, anything) becomes `ExtractFailed`; the fetcher turns it into kind `extract_failed` (never a crash). `UnsupportedContent` stays kind `other`. In `_handle_ok`, parse, store and discover each have their own `try`; each failure writes a `quarantine` row; an item whose quarantine write also failed is released with retry, never completed.
2. **Snapshot truth.** Snapshots are the redacted TEXT of the body, by design (you cannot redact what you cannot read). Decode is conservative (ftfy only on mojibake markers and only if it reduces them); a `snapshot.decode` jsonb column records `{charset, confidence, repairs, sniffed_kind, replacement_count}` (migration 0010). XLSX/XLS/CSV/zip are canonicalised to NDJSON text at snapshot write, like PDF, so tabular parsing is part of F1. Replay recovers from parser/normaliser changes, NOT from decode changes (those need a re-fetch); documented in FORMAT_RESILIENCE.md.
3. **Process sandbox, not threads.** `formats/sandbox.py`: a fresh spawn process per call, hard timeout 30 s, worker killed on timeout, memory rlimit on Linux. Used for pdfplumber, calamine and json-repair on inputs > 256 KB. Normalisers stay in-process with hard input caps (date <= 64 chars, price/area/BHK <= 256 chars), one pre-built DateDataParser, and an adversarial timing test (< 10 ms on 256-char hostile strings).
4. **Privacy of new tables.** Strip pydantic `input`/`ctx` from error details; run `redact_fields` (structure-aware) on `detail`, `issues`, `extra`, `raw`; redact THEN truncate; drop PII keys (`telephone`, `email`, `phone`, `mobile`, `whatsapp`, `agent`, `seller`, `contact`, `owner`) at projection with issue `pii_key_dropped`.
5. **Correctness bugs.** `Decimal` is not JSON-serialisable: Jsonb dumps with `default=str`; NUL (`\u0000`) is stripped from every string before Jsonb. `parse_date(text, base: datetime)` with relative dates resolved against `observed_at`, a `granularity` of day/month/quarter, and no invented day.
6. **JSON tiers.** linear bracket-depth pre-scan (> 100 refused) -> orjson -> stdlib json with `parse_constant` -> json-repair. json5 is cut. Repair tier: no-invention check (every scalar must occur in the input), all numeric fields get confidence <= 0.5 and `needs_review`.
7. **extruct cut.** Own bounded extraction: `ld+json` (+ `@graph`), `__NEXT_DATA__`, `window.__NUXT__`/`__INITIAL_STATE__`, `og:` meta. No microdata.
8. **Drift v1.** No skeleton hash. Fill-rate per RUN per source, judged only with n >= 10 cards and >= 5 prior observations; `block` only on title/link/price; drift never withholds the staging `record`, only CORE projection; replay bypasses drift. Fallback selector lists plus winning-index recording stay. Ship field maps for at least one source so tests exercise more than `title`.
9. **CORE shape.** Typed columns (`price_inr`, `price_low`, `price_high`, `price_basis`, `price_per_sqft`, `area_sqft`, `area_kind`, `areas jsonb`, `bhk`, `bhk_kind`, `listed_date`, `listed_granularity`, `locality_key`, `locality_score`, `title`) + `raw`, `meta` (`{field: {method, confidence, notes}}`), `extra`, `issues`, `needs_review`, `usable`, `parser_version int`, `record_id UNIQUE`, upsert only if the new parser version is higher. Never a range midpoint in `price_inr`. `usable` depends on record kind. Quarantine: `status open|fixed|ignored`, `attempts`, `first_seen`, `last_seen`, unique on (url fingerprint, snapshot sha, ordinal, stage). No migration of existing `record` rows (test data only); backfill is a CLI projection over `record`.
10. **Price/area rules.** "Price on request"/"Call for price" is ok with basis `on_request` and a null value. A unitless bare number is never a total (issue `unit_missing`) unless the source sets `price_unit_default`. Per-unit rates (`/sq ft`, `psf`, `/sq yd` divided by 9, `/sq m`). Plausibility: total in [1 lakh, 500 crore], per sq ft in [200, 200000], else confidence 0.3 and review. `[REDACTED:phone]` in a price slot becomes issue `redacted_value`. Unit lexicon includes var/vaar/gaj/`ચોરસ વાર`, sq mtr, m2. Confidence is a ladder (1.0 / 0.9 / 0.6 / 0.3).
11. **Locality.** Hand-curated `config/gazetteer/ahmedabad.yaml` (~80 localities, English/Gujarati/Hindi aliases), normalised (NFC, casefold, punctuation stripped) before rapidfuzz; null below threshold. No indic-transliteration in v1.
12. **Adapters see content type and sniffed kind** (stored on the snapshot), so a 200 HTML error page for a JSON adapter quarantines as `sniff_mismatch`. F5 is trimmed to `format_version` plus exporting `listing_observation` and a quarantine summary.
13. **Blind spots covered:** NUL before Jsonb; csv field-size limits and sniffing on the first 64 KB; zip central-directory sizes are untrusted (count streamed bytes) and XLSX gets the zip pre-check before calamine; calamine typed cells stringified (ISO dates, integral floats as ints); orjson big-int fallback logged; one container level only; dependencies cut to charset-normalizer, ftfy (>= 6), orjson, python-calamine, json-repair, dateparser, rapidfuzz.

---

### Task F1: Sniff, decode, containers

**Files:** Create `src/atlas_engine/formats/{__init__,sniff,decode,containers}.py`, `tests/formats/test_sniff.py`, `test_decode.py`, `test_containers.py`; modify `snapshots.py` to use `decode_text` and sniffing (the declared type is a hint, not the truth).

**Interfaces:**
- Produces: `sniff(body: bytes, declared: str | None, url: str) -> Sniffed(kind: Literal["html","json","ndjson","xml","rss","sitemap","csv","xlsx","xls","pdf","gzip","zip","text","binary"], confidence: float, notes: tuple[str, ...])`.
- `decode_text(body: bytes, declared_charset: str | None) -> Decoded(text: str, charset: str, confidence: float, repairs: tuple[str, ...])` never raises; applies BOM, declared charset, charset-normalizer, ftfy only when mojibake markers (`Ã`, `à¤`, `à«`, `â€`) appear, NFC, strips NUL and C0 controls except `\t\n\r`.
- `unwrap(body: bytes, kind: str, *, max_bytes=20_000_000, max_ratio=50) -> Unwrapped(parts: tuple[Part, ...], notes)` where `Part(name: str, body: bytes)`; handles gzip and zip with bomb guards.

- [ ] Tests: `test_sniff_pdf_served_as_html`, `test_sniff_json_without_content_type`, `test_sniff_error_page_served_as_json_is_html`, `test_sniff_sitemap_and_rss_and_atom`, `test_sniff_csv_vs_text`, `test_sniff_xlsx_and_legacy_xls_by_magic`, `test_decode_windows_1252_declared`, `test_decode_undeclared_utf16_with_bom`, `test_decode_mojibake_gujarati_is_repaired` (UTF-8 Gujarati read as cp1252, assert repaired text equals original and `repairs` names ftfy), `test_decode_never_raises_on_random_bytes` (property: 200 random byte strings), `test_decode_strips_nul_and_controls`, `test_unwrap_gzip_without_content_encoding`, `test_unwrap_gzip_bomb_is_refused`, `test_unwrap_zip_member_cap_and_zip_slip_names_are_neutralised`.
- [ ] Implement; wire `snapshots._prepare` to sniff first (a PDF declared as HTML is still extracted as PDF; a gzip body is unwrapped before decoding). Add deps `charset-normalizer`, `ftfy`.
- [ ] `make check`, commit.

### Task F2: Lenient structured parsing

**Files:** Create `formats/{jsonlike,tabular,embedded}.py`, tests under `tests/formats/`; fixtures in `tests/fixtures/formats/`.

**Interfaces:**
- `parse_json(text: str) -> Parsed(value: Any | None, method: Literal["orjson","json5","repair","ndjson","none"], notes, error: str | None)`; depth cap 100; `repair` method sets `notes=("repaired",)`.
- `parse_tabular(body: bytes, kind: str) -> Table(rows: list[dict[str,str|None]], dialect: str, truncated: bool, sheet: str | None)`; csv via sniffed dialect with fallback to comma/semicolon/tab by consistency score; xlsx/xls via python-calamine; header row detection (first row with >=50 percent non-empty strings); duplicate headers suffixed.
- `extract_embedded(html: str) -> list[Embedded(kind: Literal["json-ld","next-data","nuxt-data","microdata","opengraph"], value: Any)]` bounded 2 MB per script.

- [ ] Tests: `test_json5_comments_and_trailing_commas`, `test_truncated_json_is_repaired_and_flagged`, `test_ndjson_lines_with_a_bad_line_keeps_the_rest`, `test_deep_nesting_is_refused_not_a_recursion_error`, `test_nan_and_infinity_are_nulls`, `test_csv_semicolon_and_tab_dialects`, `test_csv_with_title_rows_above_header`, `test_xlsx_two_sheets_and_merged_header`, `test_legacy_xls_reads`, `test_duplicate_headers_are_suffixed`, `test_next_data_and_json_ld_extracted`, `test_malformed_json_ld_is_skipped_not_fatal`, `test_enormous_script_tag_is_ignored`.
- [ ] Implement. Deps: `orjson`, `json5`, `json-repair`, `python-calamine`, `extruct` (or own bounded extraction if extruct drags heavy deps; decide at implementation, record in docs).
- [ ] `make check`, commit.

### Task F3: Value normalisers (in-house)

**Files:** Create `formats/values/{numbers,price,area,bhk,dates,locality}.py`, `tests/formats/values/*`.

**Interfaces:** each returns `Value(raw: str, value: Decimal | str | date | None, unit: str | None, confidence: float, notes: tuple[str,...], ok: bool)` and never raises.
- `digits_to_ascii(text)` (Gujarati U+0AE6-0AEF, Devanagari U+0966-096F, fullwidth); `parse_number(text)` handles Indian grouping `1,25,00,000`, `1.25.000`? (reject), decimals, words `lakh/lac/lakhs/L`, `crore/cr/Cr`, `thousand/k`, Gujarati words `લાખ`, `કરોડ`, Hindi `लाख`, `करोड़`.
- `parse_price(text) -> Price(total_inr | None, per_sqft_inr | None, low | high range, basis: "total"|"per_sqft"|"on_request"|"unknown", ...)`.
- `parse_area(text) -> list[Area(value, unit, sqft | None, kind: "carpet"|"built_up"|"super_built_up"|"plot"|"unknown")]` per mention.
- `parse_bhk(text) -> Bhk(rooms: Decimal | None, kind: "bhk"|"rk"|"studio"|"plot"|"unknown")`.
- `parse_date(text) -> date | None` DMY-first via dateparser, languages `en`, `gu`, `hi`, strict; `parse_locality(text, gazetteer) -> LocalityMatch(key | None, score, alias_hit)` via rapidfuzz with threshold 90 and never merging on score alone below 95 when two candidates are within 3 points.

- [ ] Tests (table-driven, expected values exact): at least 25 price strings, 15 area strings (including the bigha rule), 10 BHK strings, 10 dates (`20/11/2026`, `20-Nov-2026`, `November 20, 2026`, Gujarati/Hindi month names), 10 locality cases (Bopal/બોપલ/Bopal-Shela, Sola/Sola Road, SG Highway/S.G. Highway).
- [ ] Property tests: normalisers never raise on random unicode; idempotent on their own output where defined.
- [ ] Implement; add `dateparser`, `rapidfuzz`. Commit.

### Task F4: Canonical projection, quarantine, drift, fallback selectors

**Files:** Create `migrations/0010_core.sql` (`listing_observation`, `quarantine`, `drift_observation`), `formats/{project,quarantine,drift}.py`, modify `adapters/html_listing.py` (fallback selector lists, embedded-data fallback), `runner.py` (single exception boundary → quarantine), `config.py` (`field_map`, `units`), `cli.py` (`quarantine list|replay`, `drift` in `status`), tests.

**Interfaces:**
- `project_listing(record: Record, src: SourceConfig) -> Projection(row: dict, issues: tuple[Issue, ...], usable: bool)`; `usable` only if at least one of price, area, bhk, title parsed. The row always carries `extra` (unknown fields), `raw` copies, per-field confidence, `parser_version`.
- `quarantine(pool).add(source_id, url, snapshot_sha256, stage, error_code, detail, raw_excerpt)` redacts and truncates; `replay(source, parser_version)` re-runs reparse for quarantined snapshots idempotently.
- Drift: `fingerprint_html(html, selectors) -> Fingerprint(skeleton_hash, fill_rates: dict[str,float])`, `fingerprint_json(value) -> str` (sorted key paths hash); `DriftMonitor.observe(source_id, fingerprint) -> list[DriftWarning]` (skeleton change, any field fill-rate drops below 50 percent of its trailing median over the last 10 observations, or below 20 percent absolute). A warning with severity `block` diverts the page's records to quarantine (`stage="drift"`) so partial nulls never reach CORE.
- `html_listing` option `fields: {price: ["span.price", "[itemprop=price]@content"]}`: first selector that yields wins; the winning index is recorded so a shift to fallback #2 is itself a drift signal.

- [ ] Tests: projection keeps unknown fields; one bad field nulls only that field with an issue; unusable record goes to quarantine; parse exception in an adapter creates a quarantine row and the run continues; replay after version bump moves rows out of quarantine exactly once; drift warning on class rename fixture (before/after HTML); fallback selector winning index recorded; `status` shows drift counts; no contact patterns in any new table.
- [ ] Implement; commit.

### Task F5: Forward-compatible import and docs

**Files:** modify `export.py` (manifest `format_version`, include `listing_observation` and `quarantine_summary`), `verify_bundle` tolerant of unknown manifest keys and unknown JSONL columns; `docs/` updates; `engine/README.md` format section.

- [ ] Tests: bundle from engine N with an extra manifest key and extra JSONL columns verifies and loads in a reader that knows fewer columns (simulated by a strict-subset reader fixture); `unknown_fields_roundtrip`.
- [ ] Write `docs/FORMAT_RESILIENCE.md` (layers, failure modes and remedies table, how to add a normaliser, how to read quarantine), update ERROR_LOG/FEATURE_LEDGER, final Fable REVIEW gate, push.
