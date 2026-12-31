# Format resilience

The engine must not break because of a data-format surprise, and must not silently lose or corrupt data.
This is how.

## Three layers

| layer | what it holds | table / place |
|---|---|---|
| RAW | the redacted TEXT of every fetched body (not the original bytes: you cannot redact what you cannot read), with a decode report | `snapshots/` files + `snapshot` (`decode` jsonb) |
| STAGING | whatever an adapter extracted, always saved | `record.fields` (jsonb) |
| CORE | typed columns with raw text, per-field confidence and issues; unknown fields kept in `extra` | `listing_observation` |

Anything that cannot move forward goes to `quarantine` with a reason. Nothing is dropped, nothing raises out of a run.

## What happens to a body

1. **Sniff** the real format from the bytes (`formats/sniff.py`). The declared Content-Type is a hint: a PDF served as HTML is still a PDF, a gzip body without a header is still gzip, an HTML error page served as JSON is HTML.
2. **Unwrap** one container level (gzip, single-member zip) with bomb guards (`containers.py`): decoded size cap 20 MB, ratio cap 50x, 200 members, names neutralised.
3. **Extract to text** (`formats/extract.py`): PDF via a sandboxed process, CSV/XLSX canonicalised to NDJSON rows, everything else decoded conservatively (BOM, declared charset, UTF-8, charset-normalizer; mojibake repaired only when it reduces the damage; NFC; control chars stripped).
4. **Redact** contacts (`redact.py`) and store.
5. **Parse** with the source's adapter into `record` rows (always saved).
6. **Project** into typed `listing_observation` rows via the source's `field_map` (`formats/project.py`), using the normalisers below.
7. **Judge drift** at the end of the run (`formats/drift.py`).

## Failure modes and remedies

| surprise | remedy |
|---|---|
| wrong or missing Content-Type | sniffing by bytes; mismatch recorded in `snapshot.decode.sniff_notes` |
| mojibake (UTF-8 read as Latin-1) | ftfy repair only if it lowers the marker count; recorded as `mojibake_repaired` |
| NUL bytes, control characters, invalid UTF-8 | stripped or replaced, counted in the decode report; NUL never reaches Postgres jsonb |
| gzip/zip bombs, nested or multi-file archives | refused with a quarantine reason (`ExtractFailed`) |
| corrupt or hostile PDF/XLSX | parsed in a killable spawned process with a hard timeout; failure = `extract_failed`, run continues |
| CSV with odd delimiter, title rows, ragged rows, giant cells | delimiter scoring, header detection, padding, raised field-size limit, row cap |
| JSON with NaN, bigints, comments, trailing commas, truncation, NDJSON | tiers: strict, tolerant (bigints exact), NDJSON, repair with a no-invention check; depth prescan; repaired numbers never trusted as money |
| data inside the page (JSON-LD, `__NEXT_DATA__`, window state, Open Graph) | bounded own extractor; used as a fallback when card selectors stop matching |
| a site changes its layout | ordered fallback selector lists, winning index recorded, fill-rate drift per run, drifted typed rows withheld (staging kept) |
| prices as lakh/crore/ranges/per sq ft/"on request" | in-house parser; ranges never become a midpoint; a bare small number is never a price |
| areas in sq ft/yd/m, guntha, acre, bigha | converted with fixed factors; **bigha is not converted** unless the source sets `bigha_sqft` |
| dates: relative, partial, many scripts | relative dates resolve against the OBSERVATION time; "Dec 2027" stays month-granular; no invented day |
| locality spelled many ways/scripts | curated gazetteer, exact/contained/fuzzy match; ties are `ambiguous`, never guessed |
| personal data in extracted fields | personal keys dropped with an issue; redaction at every storage boundary |
| a parser bug | quarantined by stage (`parse`/`store`/`project`/`discover`); the item completes or is retried; replayable |
| a newer or older bundle on the other side | `format_version`, unknown manifest keys and row columns preserved by `load_bundle` |

## Source configuration

```yaml
adapter: html_listing
options:
  item: "div.card"
  fields:
    title: "a.t"
    price: ["span.price", "[itemprop=price]@content", "span.amount"]   # ordered fallbacks
    area: "span.area"
    locality: "span.loc"
    link: "a.t@href"
  embedded_fallback: true          # JSON-LD fallback if no card matches
field_map: {title: title, price: price, area: area, locality: locality, link: link}
gazetteer: ahmedabad               # config/gazetteer/ahmedabad.yaml
price_unit_default: lakh           # only if the site shows bare numbers; stored at confidence 0.6
bigha_sqft: 17424                  # only with a verified local figure
```

Without a `field_map` a source is not projected (staging records only).

## Reading quarantine and drift

```bash
uv run atlas-engine quarantine list                 # open rows by source, stage, error code
uv run atlas-engine quarantine replay <source>      # re-run the CURRENT parser over quarantined snapshots
uv run atlas-engine project <source>                # backfill typed rows from stored records
uv run atlas-engine status                          # quarantine=N drift=M per source
```

Stages: `extract` (could not read the body), `parse`, `store`, `discover`, `project` (record had no usable measurement), `drift` (typed rows withheld after a layout change).

**Replay recovers from parser and normaliser changes. It cannot recover from decode changes:** snapshots already hold decoded text, so a decode fix needs a re-fetch.

Replay details: every URL that served a snapshot's bytes is re-run; rows are marked fixed only AFTER the redo and only if the redo did not re-add them; drift-withheld rows are replayed only with `quarantine replay <source> --include-drift` (do that after fixing the selectors, otherwise the same broken extraction would be put back).

Drift is judged per run and source, only with at least 10 cards and 5 prior comparable runs. A collapse of title, link or price is `block`; any other field is `warn`. A run that fetched pages but extracted zero cards, after enough history, is also `block` (`zero_cards`). Blocked runs never become the baseline, so a persistent break cannot make itself look normal. A block withholds that run's typed rows and queues them for replay; staging records are never withheld. Replay does not judge drift again.

## Confidence and review

Confidence is a ladder (1.0 explicit, 0.9 likely, 0.6 inferred, 0.3 suspect), not a probability. A row is `needs_review` when any issue is a review issue, any confidence is below 0.8, or the document was repaired. Implausible values (total outside 1 lakh to 500 crore, per sq ft outside 200 to 200000) keep their number at 0.3.

## Adding things

- **A normaliser rule:** add the failing table case to `tests/formats/values/`, then the rule. Normalisers are total, bounded (inputs capped at 256 characters) and Decimal-based.
- **A locality alias:** edit `config/gazetteer/ahmedabad.yaml`. Gujarati and Hindi aliases are transliterations and are UNVERIFIED until a local reader reviews them.
- **A source:** YAML plus `robots-check`, `probe`, an access decision, then `run`. See `engine/README.md`.

## Other behaviours worth knowing

- Digits: every Unicode decimal digit script (Gujarati, Devanagari, Arabic-Indic, Persian, Bengali, astral-plane digits) is redacted in contacts and understood by the parsers.
- Relative dates in Hindi and Gujarati resolve against the observation time; ambiguous words (for example Hindi "कल", which can mean yesterday or tomorrow) are reported as `relative_unresolved`, never sent to the wall clock.
- A price with both a total and a per-sq-ft rate keeps both (`rate_also_present`).
- HTML fragments (`<li>`, `<section>`) and BOM-less UTF-16 are recognised; unsupported content types and unreadable bodies are quarantined at stage `extract`. A sandbox timeout is retried with backoff, a corrupt body is failed once.
- Invalid JSON for a JSON adapter is a quarantined `ParseFailed`, never an empty result. A JSON document that needed repair marks its records `_repaired`, which caps projected confidence at 0.5 and forces review. Repair is refused above 256 KB.
- Records that came from the JSON-LD fallback are flagged for review (`embedded_fallback`) and only generic listing types with a measurable field are accepted.
- `config/sources/example_listing.yaml` is a complete, deliberately excluded template (fallback selectors, field map, gazetteer).

## Known limits

Only one container level is unwrapped; multi-file zips and nested archives are refused. Legacy `.xls` is read by the same sandboxed reader but has no test fixture. Gazetteer covers Ahmedabad only. A bare 10-digit integer can be redacted as a phone number (privacy wins).
