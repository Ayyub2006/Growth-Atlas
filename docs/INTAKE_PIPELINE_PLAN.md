# Intake pipeline plan: correct on every import, whatever the format (2026-11-25)

## What the three formats of the first file taught us
- The CSV, the JSON `properties` list and the Excel "Master Properties" sheet are identical: 12,312 ids, zero field differences.
  So no format is "the right one"; the defects are made upstream (junk URLs, city-only localities, unit errors, modelled columns).
- JSON and Excel carry extra tables the CSV drops: city summaries (derived from the flawed rows), 27 dated benchmark rates
  (published rates with a period), locality comparisons, 302 developer-inventory rows (all already in the listings) and HexaHome links.
  A pipeline that only handled the CSV silently threw this away.
- Therefore the fix cannot be a one-off script. It has to be a framework where the format, the table role and the repair rules are
  data, with checks that fail loudly and a loop that turns every new surprise into a permanent rule.

## Design (each layer exists once; sources only add data)
1 Land: store the file whole and immutable (sha256, arrival time). Existing snapshot store.
2 Tables: sniff the format (existing `sniff`), then turn CSV, XLSX (every sheet), JSON (every record list and every keyed section) and
  ZIP of those into named tables of string rows. One extractor, one canonical string form for numbers, dates and blanks, so the same
  export in any format gives the same rows. Unknown sections are reported, never dropped silently.
3 Parity: when one export arrives in several formats, compare tables id by id and field by field; ingest each logical table once, from
  the richest format, and record any disagreement as a finding.
4 Roles: a per-producer profile (YAML) says what each table is (`listing`, `published_rate`, `derived_ignore`, `duplicate_of:listing`,
  `links_ignore`). With no profile, a column-signature detector proposes roles and the file is held for confirmation (never guessed into the blend).
5 Repair: a registry of small, flagged, evidence-only repairs (title parsing, unit recomputation, placeholder removal, junk URL removal,
  zero to NULL, formula protection). Profiles switch rules on and give per-source patterns; code stays generic.
6 Gates and drift: per file, check required columns, parse rates, fill rates against the trailing files, duplicate, junk and outlier rates,
  new or missing columns. A failed gate holds the file (not blended) and writes a producer report; a passed gate proceeds.
7 Learning loop: any value that fails a parse with no repair rule goes to an anomaly queue with examples. Fixing it means adding a rule
  and a golden fixture; the fixture suite then guards that class of defect for every future import.
8 Output: cleaned listings (29 columns), published rates (dated, measure type `context`), issues, and a machine-readable producer report.
9 Identity and time: derived fingerprint, first and last seen across daily files; missing today = UNKNOWN.

## Tasks (test first, one commit each)
T1 `intake_tables.py`: load_tables(bytes, name) for csv, xlsx, json, zip; tests prove the same fixture in the three formats gives identical tables
   (numbers as text, leading zeros, Excel date serials, NaN, nested sections, hostile input).
T2 `compare_tables`: id-keyed parity report (row sets, field differences, extra tables); tests.
T3 Profiles: `config/intake/<producer>.yaml` plus role detection; profile for the Atlas file (properties = listing, Benchmark Rates = published_rate,
   City Summaries = derived_ignore, Primary Developers = duplicate_of:listing, HexaHome Tools = links_ignore).
T4 Move the repair patterns (title regex, placeholders, junk URL, area factors) into the profile; keep the current tests as regression.
T5 Gates and drift: `intake_file` table with per-file counts and fill rates, gate evaluation, `held` status, unknown-column report.
T6 Anomaly queue, producer report generator and the golden-fixture harness (fixtures under tests/fixtures/intake/<producer>/).
T7 Published-rate path: benchmark tables to dated rows through the period parser, measure type `context`.
T8 One command `intake-file PATH` for any format; `intake-compare A B`; drop-folder runner (`inbox/` to `processed/` or `held/`) for the daily files.

## Done means
Dropping the same export as CSV, JSON or XLSX gives the same cleaned output and a parity report; a new defect class appears in the anomaly
queue within one file, becomes a rule plus a fixture, and never reaches the blend again; a producer change in columns is reported on the day it happens.

## Status (2026-11-25)
Done: T1 table loader (CSV, XLSX, JSON, NDJSON, zip), T2 parity checker, T3 producer profile and role assignment, T8 one `intake-file` command for any
format (`--profile atlas_complete`), T7 published-rate path (dated, measure type context). Real proof: the three formats of the first export give
identical cleaned listings; JSON and Excel extras are ingested (27 dated benchmark rates), derived sheets are reported and ignored.
Next: T4 patterns into the profile, T5 gates and drift with `held` status, T6 anomaly queue, producer report and golden fixtures, drop-folder runner.

## Status update (2026-11-25, later)
Done: T5 gates and drift (`intake_gates.py`, table `intake_file`, a file that fails a hold gate is held and never becomes the baseline),
T6 anomaly grouping and the producer report (every defect class with count, examples and what to fix at the source), T8 `intake-file` with
gates and `intake-inbox` (drop a file in `engine/inbox/<producer>/`; it is processed once, then moved to `processed/` or `held/` with
cleaned output, rates, report and producer report), supervised as the `intake_inbox` job (every 5 minutes).
Open: T4 (repair patterns into the profile; only the title regex is hard-coded for MagicBricks and Square Yards), golden-fixture suite per producer,
more producers (each needs a profile YAML only).
