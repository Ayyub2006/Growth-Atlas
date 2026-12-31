# Format-resilience libraries for the Gujarat real-estate collection/import pipeline

Researched 2026-11-20. READ-ONLY survey: no installs, no third-party code run.
Stars / last push / owner type from GitHub GraphQL on 2026-11-20 (verified). Licences: "NOASSERTION" in the API
means non-standard licence file; those I label from knowledge as "(known)" and flag UNVERIFIED where not re-read.
Scores: Fit (for THIS pipeline) and Trust (maintenance + licence + footprint + no phone-home), 1-5.

## 0. Headline findings

- dlt DOES phone home by default: `dlthub_telemetry: bool = True`, endpoint `https://telemetry.scalevector.ai`
  (source: `dlt/common/configuration/specs/runtime_configuration.py`, `dlt/common/runtime/anon_tracker.py`, v1.32.0).
  Fire-and-forget in a background thread with 1s timeouts. Disable with env `RUNTIME__DLTHUB_TELEMETRY=false`
  or `[runtime] dlthub_telemetry=false` in `.dlt/config.toml`. Also has an optional Sentry module (off unless configured).
  Policy: if used, set the env flag in the deployment and add a test asserting no egress to that host.
- GPL / AGPL flags: **aksharamukha = AGPL-3.0**, **unidecode = GPL-2.0+** (verified from repo/README). Avoid both in a
  service we may expose or ship; use `indic-transliteration` (MIT) or `charset`-level handling instead.
  libpostal is MIT but the data model is ~2 GB and the python binding needs a C build (not worth it for Gujarat).
- Scrapling (BSD-3, very active, v0.5.1 on 2026-11-04) has "adaptive element tracking" that relocates selectors after
  a layout change. Core deps are light (lxml, cssselect, orjson, tld, w3lib); the fetcher extras pull playwright,
  curl_cffi, browserforge (heavy, anti-bot oriented). Use only the parser core. Pre-1.0 API: pin the version.
  Its star count (104k) is unusually high for its age; treat popularity as unverified signal, judge on code.
- Nothing found with closed binaries among the recommended ones. Abandoned/slow: ftfy (last release 2024-10, but
  feature-complete), indic_nlp_library (2024-06), filetype.py (2025-05), usaddress (US-only, useless here).

## 1. Encoding / mojibake / Unicode / Indic text

| Lib | URL | Stars | Last push | Licence | Maint. | Key capability here | Footprint | Red flags | Fit | Trust |
|---|---|---|---|---|---|---|---|---|---|---|
| charset-normalizer | github.com/jawah/charset_normalizer | 811 | 2026-11-02 | MIT | org | Detect encoding of bytes (windows-1252 vs utf-8 vs utf-16); default backend of `requests` | pure py + optional mypyc wheels, no deps | none | 5 | 5 |
| chardet 6+/7 | github.com/chardet/chardet | 2688 | 2026-11-20 | 0BSD (7.x; was LGPL in <=5, UNVERIFIED which version flipped) | org | Older standard detector; rewrite released 7.7.0 2026-10 | small | licence changed across majors; slower on some inputs | 3 | 3 |
| ftfy | github.com/rspeer/python-ftfy | 4068 | 2024-10-30 | Apache-2.0 (known; API says NOASSERTION) | single maintainer | Repairs mojibake in already-decoded str (`fix_text`) incl. double-encoded UTF-8 | tiny (wcwidth) | slow release cadence; stable | 5 | 4 |
| unicodedata (stdlib) | stdlib | - | - | PSF | CPython | NFC/NFKC normalisation; fold Gujarati/Devanagari combining forms consistently | 0 | NFKC would alter some Indic ligatures: use NFC only | 5 | 5 |
| indic-transliteration | github.com/indic-transliteration/indic_transliteration_py | 215 | 2026-11-17 | MIT | org | Gujarati <-> Devanagari <-> ITRANS/IAST/ISO; locality-name romanisation for matching | small | scheme quirks, test with our names | 4 | 4 |
| aksharamukha-python | github.com/virtualvinodh/aksharamukha-python | 65 | 2026-08-30 | **AGPL-3.0** | single user | Broadest script coverage | heavy-ish | **AGPL** | 2 | 2 |
| IndicNLP library (AI4Bharat/Kunchukuttan) | github.com/anoopkunchukuttan/indic_nlp_library | 653 | 2024-06-07 | MIT | academic | Normalisation, tokenisation, script conversion | needs resources dir | stale | 2 | 3 |
| Unidecode | github.com/avian2/unidecode | 611 | 2026-01-05 | **GPL-2.0+** | single | Lossy ASCII folding | tiny | **GPL**; and Indic output is poor | 1 | 2 |
| text-unidecode / anyascii | (alt, UNVERIFIED) | - | - | Artistic / ISC | - | Permissive ASCII-fold replacement for Unidecode | tiny | not checked | 3 | 3 |

Pipeline pattern: bytes -> charset-normalizer (with BOM + HTTP header + `<meta charset>` as priors, fall back to
utf-8 with `errors="replace"` and flag `encoding_confidence`) -> ftfy `fix_text` only when mojibake markers
(`Ã`, `à¤`, `à«`) detected -> `unicodedata.normalize("NFC")` -> store original bytes (raw layer) untouched.
Gujarati digits U+0AE6-0AEF and Devanagari U+0966-096F: convert with `str.translate` (build ourselves, 20 lines).

## 2. Content sniffing, odd containers, lenient parsing

| Lib | URL | Stars | Last push | Licence | Key capability | Footprint | Red flags | Fit | Trust |
|---|---|---|---|---|---|---|---|---|---|
| puremagic | github.com/cdgriffith/puremagic | 248 | 2026-11-16 | MIT | Magic-byte sniffing, pure python, no libmagic | none | small project | 5 | 4 |
| python-magic | github.com/ahupp/python-magic | 2923 | 2026-10-14 | MIT-like (known) | libmagic binding, most accurate | needs system libmagic | native dep | 4 | 4 |
| filetype | github.com/h2non/filetype.py | 778 | 2025-05-02 | MIT | zero-dep sniff | none | slow cadence | 3 | 3 |
| json-repair | github.com/mangiucugna/json_repair | 5136 | 2026-11-12 | MIT | Fixes truncated/quoted-wrong/trailing-comma JSON, incl. LLM output; returns repaired obj | pure py | can silently "invent" structure: log every repair, never use on money fields without validation | 4 | 4 |
| pyjson5 (Kijewski) | github.com/Kijewski/pyjson5 | 181 | 2026-08-04 | Apache-2.0 | Fast JSON5 (comments, trailing commas, single quotes) in Cython | compiled wheel | small | 4 | 3 |
| json5 (dpranke) | github.com/dpranke/pyjson5 | 286 | 2026-11-14 | Apache-2.0 (known) | Pure-python JSON5, reference-style | none | slow | 4 | 4 |
| demjson3 | PyPI only; no live GitHub repo found | - | - | LGPL-3 (known, UNVERIFIED) | very lenient | - | effectively abandoned | 1 | 1 |
| orjson | github.com/ijl/orjson | 8290 | 2026-10-07 | Apache-2.0/MIT | Fast strict parse/dump | Rust wheel | strict only (no NaN, no comments) | 5 | 5 |
| simplejson | github.com/simplejson/simplejson | 1711 | 2026-11-11 | MIT/AFL | tolerant of some quirks (NaN) | none | - | 3 | 4 |
| python-calamine | github.com/dimastbk/python-calamine | 514 | 2026-11-16 | MIT | Very fast XLS/XLSX/XLSB/ODS reader (Rust); handles legacy .xls which openpyxl cannot | Rust wheel | read-only, values only | 5 | 4 |
| openpyxl | foss.heptapod.net/openpyxl (hosted on Heptapod, not queried) | - | - | MIT | XLSX read/write with styles/merged cells | pure py (+et_xmlfile) | slow on big files; no .xls | 4 | 4 |
| csv.Sniffer (stdlib) + clevercsv | clevercsv (UNVERIFIED not queried) | - | - | MIT | Dialect detection; clevercsv far better than stdlib on messy files | small | not checked | 4 | 3 |
| csvkit | github.com/wireservice/csvkit | 6419 | 2026-11-09 | MIT | CLI triage of CSVs (`csvstat`, `csvclean`) | many deps | dev tool, not runtime | 2 | 4 |
| extruct | github.com/scrapinghub/extruct | 985 | 2026-10-15 | BSD-3 | JSON-LD, microdata, OpenGraph, RDFa, microformats from HTML in one call | lxml, rdflib, w3lib | rdflib is heavy-ish; wraps broken JSON-LD errors (use `errors='log'`) | 5 | 4 |
| `__NEXT_DATA__` / `window.__INITIAL_STATE__` | build ourselves | - | - | - | `<script id="__NEXT_DATA__">` json.loads; fall back to json5/json-repair | 0 | per-site | 5 | - |

Containers: gzip/zip sitemaps are stdlib (`gzip`, `zipfile`); sniff by magic bytes (1f8b, PK03) not by URL extension;
NDJSON = split lines + per-line try/except (bad lines go to quarantine, not abort the file). Cap decompressed size
(zip-bomb guard) and total entries.

## 3. HTML tolerance / selector survival / schema-drift

| Lib | URL | Stars | Last push | Licence | Key capability | Footprint | Red flags | Fit | Trust |
|---|---|---|---|---|---|---|---|---|---|
| lxml | github.com/lxml/lxml | 3076 | 2026-11-19 | BSD-3 | Tolerant HTML parser, XPath; the base of everything | C ext | - | 5 | 5 |
| selectolax | github.com/rushter/selectolax | 1717 | 2026-11-10 | MIT | Very fast CSS-only parsing (Lexbor/Modest) | C ext | no XPath | 4 | 4 |
| parsel | github.com/scrapy/parsel | 1368 | 2026-11-12 | BSD-3 | CSS+XPath+regex, `.get()` returns None not exception; chainable fallbacks | lxml, cssselect | - | 5 | 5 |
| trafilatura | github.com/adbar/trafilatura | 7156 | 2026-11-20 | Apache-2.0 (v1.8+; earlier GPL) | Main-text + metadata extraction, layout-independent; good for news/blog/area-guide pages, not listing grids | several deps | tune precision/recall; not for tabular listing data | 4 | 5 |
| readability-lxml | github.com/buriy/python-readability | 2892 | 2026-08-27 | Apache-2.0 | Article extraction | lxml | older heuristics | 2 | 3 |
| Scrapling | github.com/D4Vinci/Scrapling | 104631 | 2026-11-17 | BSD-3 | Parser with adaptive element tracking: save element fingerprint, relocate after DOM change; also fetchers | core light; extras heavy | pre-1.0 (0.5.1); fast-moving API; stealth/anti-bot features: check site ToS and robots; fingerprint store is SQLite | 4 | 3 |
| AutoScraper | github.com/alirezamika/autoscraper | 8101 | 2026-07-29 | MIT | Learn rules from example values; trivial; fragile on layout change | tiny | heuristic, no drift signal | 2 | 3 |
| Crawl4AI | github.com/unclecode/crawl4ai | 87599 | 2026-11-20 | Apache-2.0 | Browser crawl + LLM/regex extraction strategies, markdown | heavy (playwright) | LLM cost/latency, nondeterminism; verify its own telemetry opt-out (UNVERIFIED) | 3 | 3 |
| ScrapeGraphAI | github.com/ScrapeGraphAI/Scrapegraph-ai | 32872 | 2026-10-06 | MIT | LLM graph scraping | heavy | LLM per page cost; has opt-out telemetry in past versions (UNVERIFIED current) | 2 | 3 |
| mdr / DEPTA / auto-wrapper research | academic, not surveyed | - | - | - | record-region detection | - | UNVERIFIED no maintained lib | 1 | 1 |

Drift design (build ourselves, cheap, deterministic):
1. Per source, store a **selector contract**: ordered list of fallback selectors per field (CSS -> XPath -> JSON-LD/`__NEXT_DATA__` key -> regex).
2. Per page compute a **structural fingerprint** (sorted set of tag+class-token paths for the listing card, hashed; or `simhash` of tag skeleton) and the **field fill-rate** per batch.
3. **Circuit breaker**: if fill-rate for a critical field drops >X% vs trailing median or fingerprint distance spikes, stop the import for that source, keep raw pages, alert; do NOT write partial rows.
4. Optional last resort: LLM extraction into the pydantic schema, only for pages already quarantined, output re-validated and tagged `extractor=llm`.
Scrapling adaptive can be one layer in step 1 for the rare selector that breaks; do not make it the main defence.

## 4. Value normalisation

| Lib | URL | Stars | Last push | Licence | Key capability | Red flags | Fit | Trust |
|---|---|---|---|---|---|---|---|---|
| price-parser | github.com/scrapinghub/price-parser | 351 | 2026-11-02 | BSD-3 | Pulls amount+currency from messy strings ("Rs. 45,00,000", "₹ 1.2 Cr" amount only) | no lakh/crore multiplier; Indian grouping ok but "Cr/Lac" suffix not applied | 3 | 4 |
| Babel | github.com/python-babel/babel | 1472 | 2026-11-16 | BSD-3 | `parse_decimal` and number formatting for locales incl. `en_IN`, `gu_IN` (lakh grouping 12,34,567) | needs CLDR data (bundled) | 4 | 5 |
| quantulum3 | github.com/nielstron/quantulum3 | 150 | 2026-05-19 | MIT | Extract quantities+units from free text | sq ft/acre ok, bigha/guntha NOT in ontology; slow; classifier model pulls scikit/stemming extras | 2 | 3 |
| pint | github.com/hgrecco/pint | 2829 | 2026-11-15 | BSD-3 (known) | Unit registry: define `bigha`, `guntha`, `sq_yard` once, convert exactly | no parsing of messy text | 4 | 5 |
| dateparser | github.com/scrapinghub/dateparser | 2867 | 2026-11-18 | BSD-3 | Many formats/languages incl. Gujarati/Hindi month names; relative dates ("2 days ago") | slow, regex-heavy; set `DATE_ORDER='DMY'`, `PREFER_DAY_OF_MONTH`, languages whitelist, `STRICT_PARSING` | 5 | 4 |
| python-dateutil | github.com/dateutil/dateutil | 2647 | 2026-11-18 | Apache-2.0/BSD (known) | `parse(dayfirst=True)` | guesses silently on ambiguous | 3 | 5 |
| ciso8601 | github.com/closeio/ciso8601 | 578 | 2026-11-09 | MIT | Fast strict ISO-8601 only | strict: fast path | 3 | 4 |
| rapidfuzz | github.com/rapidfuzz/RapidFuzz | 4214 | 2026-11-09 | MIT | Fuzzy locality/project name matching (token_set_ratio, WRatio); fast C++ | thresholds need tuning on our gazetteer | 5 | 5 |
| usaddress | github.com/datamade/usaddress | 1640 | 2025-08-07 | MIT | US-only CRF | useless for India | 1 | 3 |
| libpostal | github.com/openvenues/libpostal | 4925 | 2026-05-13 | MIT | Multilingual address parsing; Indian coverage weak | ~2 GB model, C build | 2 | 3 |
| pyap / geotext | not queried | - | - | - | US/country-gazetteer | UNVERIFIED, not applicable | 1 | 2 |

Build in-house (no good library exists): see section 8.

## 5. Validation, typed projection, quarantine

| Lib | URL | Stars | Last push | Licence | Role | Footprint | Fit | Trust |
|---|---|---|---|---|---|---|---|---|
| pydantic v2 | github.com/pydantic/pydantic | 29599 | 2026-11-20 | MIT | Row-level typed model, `field_validator(mode="before")` for normalisers, `ValidationError.errors()` gives structured quarantine reason | pydantic-core (Rust) | 5 | 5 |
| msgspec | github.com/msgspec/msgspec | 4228 | 2026-11-20 | BSD-3 | 5-10x faster validate+decode; weaker error messages and no before-validators | C ext | 3 | 4 |
| pandera | github.com/unionai-oss/pandera | 4531 | 2026-11-19 | MIT | DataFrame-level checks (distributions, uniqueness, ranges); `lazy=True` collects all failures | pulls pandas/polars | 3 | 4 |
| jsonschema | github.com/python-jsonschema/jsonschema | 4998 | 2026-11-16 | MIT | Validate raw payload shape vs inferred schema | small | 3 | 5 |
| cerberus | github.com/pyeve/cerberus | 3282 | 2026-10-01 | ISC | Dict schemas | v1.3 era, superseded by pydantic | 1 | 3 |
| great_expectations | github.com/fivetran/great_expectations (moved org, was great-expectations) | 11942 | 2026-11-17 | Apache-2.0 | Data-quality suites + docs | HEAVY; has analytics/usage stats opt-out (UNVERIFIED current default) | 2 | 3 |
| frictionless-py | github.com/frictionlessdata/frictionless-py | 859 | 2026-10-15 | MIT | Tabular resource validation (CSV/XLSX) with error taxonomy | moderate | 2 | 4 |

Quarantine design (build):
- Three layers: `raw_*` (bytes/text + url + fetch time + content hash + http meta, immutable), `stg_*` (parsed JSONB, one row per record, per-record hash), `core_*` (typed, validated).
- Table `quarantine(id, source, raw_id, record_index, stage, error_code, error_detail jsonb, payload jsonb, parser_version, first_seen, last_seen, attempts, status[open|fixed|ignored])`.
- Parse stage never raises past the record boundary: each record in try/except -> quarantine row + counter. Batch passes if quarantine-rate < threshold; else breaker trips and nothing is promoted.
- Replay: when parser_version bumps, re-run `status=open` quarantine rows against raw layer; promote and mark fixed. This is what makes format changes recoverable.
- Keep both raw and parsed values for every normalised field (`price_raw`, `price_inr`, `price_norm_version`) so rule fixes can be re-applied.
- Alertable structured logs: per source per run: fetched, parsed, valid, quarantined, fill-rate per field, fingerprint distance.

## 6. Schema evolution and loading into Postgres

| Lib | URL | Stars | Last push | Licence | Capability | Red flags | Fit | Trust |
|---|---|---|---|---|---|---|---|---|
| dlt | github.com/dlt-hub/dlt (v1.32.0, 2026-10-29) | 6114 | 2026-11-20 | Apache-2.0 | Schema inference from JSON, auto-add columns, nested-list -> child tables, **variant columns on type conflict** (`price__v_text`), schema contracts (`evolve`/`freeze`/`discard_row`/`discard_value`), state, incremental, Postgres destination | **Telemetry default ON** (see section 0); child-table explosion for nested JSON, set `max_table_nesting`; pins many deps | 4 | 4 |
| Meltano / Singer | github.com/meltano/meltano | 2683 | 2026-11-20 | MIT | Orchestration of Singer taps/targets | Singer taps vary in quality; heavy for custom scrapers; Meltano has own telemetry (UNVERIFIED, has `send_anonymous_usage_stats`) | 2 | 3 |
| pgloader | github.com/dimitri/pgloader | 6562 | 2026-09-14 | PostgreSQL licence | MySQL/CSV/SQLite -> Postgres with casting rules | Common Lisp binary, not for scraped JSON | 2 | 3 |
| Alembic | github.com/sqlalchemy/alembic | 4481 | 2026-10-30 | MIT | Versioned migrations for the CORE layer (hand-written, reviewed) | - | 5 | 5 |
| sqlalchemy-utils | github.com/kvesteri/sqlalchemy-utils | 1348 | 2026-10-26 | BSD (known) | helpers (ranges, etc.) | optional | 2 | 3 |
| GenSON | github.com/wolverdude/GenSON | 740 | 2026-07-06 | MIT | Infer JSON Schema from samples, mergeable: use to snapshot a source's shape and diff over time | small | 4 | 4 |
| jsonschema-diff style | UNVERIFIED which package; trivial to do ourselves by diffing GenSON outputs (key set, types, required) | - | - | - | schema-drift alert | - | 3 | - |

Recommended shape: land everything as `jsonb` payload + content hash in `stg_*` (never breaks on new keys);
promote to typed `core_*` via hand-written Alembic migrations and pydantic projection. Use Postgres generated
columns (`GENERATED ALWAYS AS (payload->>'price')::numeric STORED` is risky: a cast failure aborts the INSERT, so
use generated columns only on text extractions or wrap in a safe-cast SQL function) and expression indexes.
dlt is attractive for the raw/staging layer (variant columns + contracts), but a plain `INSERT ... ON CONFLICT`
into JSONB with our own quarantine is simpler, has zero telemetry and fewer moving parts. Decision: dlt is optional;
if adopted, telemetry off and `schema_contract={"columns":"evolve","data_type":"freeze"}` + `data_type` mismatches routed to variant columns.

## 7. Other relevant (PDFs, odd documents)

| Lib | URL | Stars | Last push | Licence | Capability | Footprint / flag | Fit | Trust |
|---|---|---|---|---|---|---|---|---|
| pdfplumber | github.com/jsvine/pdfplumber | 10917 | 2026-10-15 | MIT | Text+table extraction from digital PDFs (RERA circulars, rate lists) | pdfminer.six; light | 4 | 5 |
| camelot | github.com/camelot-dev/camelot | 3858 | 2026-11-17 | MIT | Lattice/stream table extraction | opencv/ghostscript deps | 3 | 4 |
| tabula-py | github.com/chezou/tabula-py | 2313 | 2026-11-09 | MIT | Java tabula wrapper | needs JVM | 2 | 4 |
| docling | github.com/docling-project/docling | 70821 | 2026-11-20 | MIT | Layout-aware PDF/DOCX/image -> structured; OCR, tables | HEAVY (torch models, downloads weights at first run); use only for scanned/complex docs | 3 | 4 |
| unstructured | github.com/Unstructured-IO/unstructured | 15770 | 2026-11-19 | Apache-2.0 | Partition many doc types | heavy; hosted-API upsell; has its own telemetry (UNVERIFIED current) | 2 | 3 |
| markitdown | github.com/microsoft/markitdown | 197239 | 2026-11-07 | MIT | Anything -> Markdown | lossy tables | 2 | 4 |

Scanned Gujarati PDFs need OCR with Gujarati model (Tesseract `guj` or docling OCR): UNVERIFIED quality, test on real 7/12 extracts.

## 8. Recommended stack

| Need | Primary | Fallback | Build ourselves |
|---|---|---|---|
| Encoding | charset-normalizer + stdlib NFC | ftfy for mojibake repair, chardet | Gujarati/Devanagari digit translate table; encoding-confidence logging |
| Indic text matching | indic-transliteration (MIT) | none (avoid AGPL aksharamukha, GPL Unidecode) | Locality gazetteer with Gujarati+English+transliterated aliases |
| Sniffing | puremagic (+ python-magic if libmagic present) | filetype | gzip/zip size-capped opener; NDJSON per-line reader |
| JSON | orjson strict -> json5/pyjson5 -> json-repair (each tier logged) | simplejson | `parse_json_lenient()` returning (obj, repairs[]) |
| Tabular | python-calamine (xls/xlsx), stdlib csv + clevercsv | openpyxl for styles/merged cells | header-row detection and merged-header flattening |
| HTML data blobs | extruct (JSON-LD/OG/microdata), manual `__NEXT_DATA__` | json-repair on blob | per-source blob locators |
| HTML parse | parsel (CSS+XPath, lxml) | selectolax for speed | selector-contract with ordered fallbacks, fill-rate, fingerprint, breaker |
| Layout-change healing | Scrapling adaptive on parser core only, pinned | LLM extraction on quarantined pages only (Crawl4AI/own) | drift monitor (fill-rate, skeleton hash) |
| Article/area-guide text | trafilatura | readability-lxml | - |
| Prices | Babel (`en_IN`) + own lakh/crore/Cr/Lac/L/K/"Price on request" parser; price-parser for amount/currency | price-parser alone | **Indian price normaliser**: "1.25 Cr", "45 Lac", "₹ 45,00,000/-", "50-60 L" ranges, per-sq-ft rates, "Call for price" -> null+reason |
| Areas / units | pint with custom registry | quantulum3 (extraction only) | **Area normaliser**: sq ft, sq yd (vaar in Gujarat = sq yd), sq m, acre, guntha (1089 sq ft), bigha (varies by state/district: Gujarat 0.6-0.7 acre ~ 17,424 sq ft per revenue bigha, store local definition per district, UNVERIFIED), super vs carpet vs built-up tag |
| BHK/rooms | regex + tests | - | `\b(\d+(\.\d+)?)\s*(BHK|RK|bed)` with 1RK/studio/penthouse variants |
| Dates | dateparser (languages en/gu/hi, DMY, STRICT) | dateutil dayfirst, ciso8601 for ISO | RERA date forms, "Possession: Dec 2027" -> quarter granularity |
| Fuzzy match | rapidfuzz | - | thresholds and manual review queue |
| Validation | pydantic v2 (before-validators call our normalisers) | msgspec for hot paths | quarantine table + replay (section 5) |
| Batch QA | pandera (optional, lazy) | plain SQL assertions | fill-rate/drift SQL views |
| Schema evolution | JSONB staging + Alembic for core + GenSON snapshot diff | dlt with telemetry OFF | shape-diff alert |
| PDFs | pdfplumber | camelot; docling for scans | - |

Avoid: aksharamukha (AGPL), Unidecode (GPL), demjson3 (abandoned), usaddress/libpostal (not fit), great_expectations (heavy),
Meltano/Singer (overkill), ScrapeGraphAI (LLM cost per page), tabula-py (JVM).

## 9. Unverified / to check before adoption

- chardet licence by version; clevercsv, anyascii, demjson3 repos not queried.
- Crawl4AI, ScrapeGraphAI, unstructured, Great Expectations, Meltano telemetry defaults: not read; check source for "telemetry/analytics" before use.
- Scrapling adaptive: documented in README (verified); robustness on our target sites not tested. Run a spike on 3 saved pages with a deliberately mutated DOM.
- Bigha/guntha definitions: confirm with a Gujarat revenue source; make it config, not code.
- Star counts for Scrapling, markitdown, docling, crawl4ai are exceptionally high; I report API values as-is.
