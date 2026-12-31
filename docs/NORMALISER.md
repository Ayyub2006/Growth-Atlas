# Normaliser layer

Raw source values become canonical typed fields with confidence and flags. Every normaliser is total (never raises),
bounded (input capped) and keeps the raw value next to the canonical one. Reference data lives in YAML, so a new
state or source is a data change, not a code change.

| Piece | Code | Data | Notes |
|---|---|---|---|
| Money, area, BHK, dates, locality | `formats/values/{price,area,bhk,dates,locality}.py` | `config/gazetteer/*.yaml` | Confidence ladder 1.0 / 0.9 / 0.6 / 0.3 |
| Vocabulary mapper | `values/vocab.py` | `config/vocab/<source>.yaml` | Unmapped labels flagged, never dropped; duplicate aliases rejected |
| Unit-type taxonomy | `values/inventory.py` | keyword table in code (Gujarati and Hindi terms included) | Classes: residential, commercial, plot, mixed, other |
| RERA registration number | `values/rera.py` | `config/rera/states.yaml` | Anchored on the serial; amendments, extensions and dates split out; 17,129 of 17,129 Gujarat numbers parse |
| Project name | `values/names.py` | none | `norm` = lowercase alphanumerics (server contract); `key` = grouping aid only (always group on district and key); `phase` only from explicit tokens |
| Geography | `geo/resolve.py` | `config/geo/<state>.yaml` | Country (IN) > state > district > optional city > taluka; district name, source code and RERA-number district resolved independently; conflicts flagged |
| Places (area hierarchy) | `places/{resolver,store,seed,discover,pipeline}.py`, migration 0026, `scripts/{build_places,resolve_places}.py` | `config/places/{curated,discovered}.yaml`, `config/gazetteer/*.yaml` | State > city > area with spellings; the source's city claim is kept; same name in far cities stays two places; border areas get `listed_under` links. See `docs/PLACES.md` |
| Reporting periods | `values/periods.py` | none | `Q1.2026-27`, `Mar-2025`, `FY2024-25`, dates to ISO start/end plus a `provisional` boolean; bare `Q1 2026` is flagged ambiguous |
| Measure type | `config.py` `measure_type` | `config/sources/*.yaml` | One of the seven contract values per source; never blended |
| Typed project row | `formats/project_gujrera.py`, `project_store.py`, `project_batch.py`, migration 0012 | | Newest snapshot wins; `needs_review` and namespaced flags |

## Adding a state
1. Geography: add `config/geo/<state>.yaml` (districts, aliases, talukas, `pin_prefixes`). Mark anything derived from a source as `source_derived` and anything not checked as `unverified`.
2. RERA numbers: add an entry to `config/rera/states.yaml` (match, serial pattern, field order).
3. Vocabulary: add the source's labels to `config/vocab/<source>.yaml`.
4. Run `project-<source>`; read the flag counts; fix unmapped labels in the YAML, not the code.

## Rules worth remembering
- Source zero becomes NULL with a `*:source_zero` flag, never 0. Blank stays blank.
- Cost fields are never reordered. `cost:inverted` flags total below estimated; the 39% inverted search-CSV min/max pair is GujRERA sorting the two as text ("10957500" < "5368600"); the engine keeps the raw pair and the server applies the numeric swap with a `bounds_swapped` counter.
- Carpet and land areas are stored raw with `area_unit_src = sqm` and the flag `area:unit_inferred` (the unit is not confirmed on the site); the server converts. Each unit carries `area_basis`.
- Missing becomes NULL plus a `<field>:missing` flag; a source zero becomes NULL plus `<field>:source_zero` (price and area normalisers included). Flags are namespaced `field:flag`, as the server contract parses them.
- Free text is contact-redacted before it reaches the table; professional lists never do.
- Fixed in review: cost swap removed, RERA pattern anchored, upsert compares (parser_version, observed_at), developer name key dropped.
