# Third-party file intake and blend (design, 2026-11-25)

Goal: daily files from third-party sites (the Drive "Atlas Data" files) are not ignored. They enter as a labelled,
repaired, deduplicated layer that can be blended with registry (GujRERA), published-rate and statutory data without
ever being mistaken for observed truth.

## Evidence from the first file (12,312 rows; prototype, not yet built)
- The file looks unusable at first glance (MagicBricks rows have no project, locality or BHK, a junk URL, no dates), but the
  row's own text carries most of it: MagicBricks titles read "4 BHK Flat for Sale in Aristo Anantam, Chharodi, Ahmedabad".
  Parsing the title recovered a locality for 3,638 MagicBricks rows (city-only before) plus project and BHK.
- 523 rows have an area that disagrees with their own area_display and unit; recomputing from display x unit factor
  repaired 416 of 524 (ppsf lands in a sane band).
- After repair, a derived identity and a robust outlier gate, 9,668 of 12,122 unique rows are usable (79%).
- Result that matters: 9 of the 10 key Ahmedabad localities now have TWO asking-price families (MagicBricks and Square Yards)
  with n >= 3 each, where the file as delivered gave one. Example (rupees per sq ft, p25 / median / p75): Bopal MB 5,496 / 8,108 / 9,892
  and SY 4,437 / 6,667 / 8,554; Gota MB 6,667 / 8,833 / 10,179 and SY 5,233 / 5,700 / 6,316. The families disagree by up to about
  50%, which is exactly what a range should show.

## Principles
1. Raw is immutable: every file is stored whole (sha256, arrival time = as-of) and every row kept as received.
2. Repair only from evidence inside the row, and flag it (`area_repaired_from_display`, `locality_from_title`, ...). No guessing.
3. Identity is derived when the source gives none: fingerprint of (source, city, locality, project, floor, bhk, price, area).
   Daily files then give dated versions: first seen, last seen, and "missing today" = UNKNOWN (never "sold").
4. One family per origin (MagicBricks, Square Yards, builder price lists). A file that republishes them is `acquired`, not a new family.
   OpenData-PyPI stays excluded until its provenance is shown.
5. Modelled columns (rental yield, rent, tier, rating, benchmark) go to a `derived` namespace and never enter an observed price.
6. Measure type stays `asking_price`; it is never blended with registry (supply), published rate tables, Jantri or HPI series.

## Pipeline (engine, on the Mac)
0 land file -> 1 parse (existing tabular layer) -> 2 per-source adapter (title parsers) -> 3 normalise (price, area unit repair, BHK,
locality via gazetteer and geo, project name_norm) -> 4 quality gates (junk URL, duplicate, blank or zero price, unit mismatch,
robust ppsf outlier per city and type) -> 5 link listings to GujRERA projects by (district, project name_norm), keeping unlinked rows ->
6 emit a bundle with parser_version, snapshot_sha256 and as-of -> 7 daily health report with drift alerts.
Daily alerts: row count swing over 30%, junk-URL rate, outlier rate, locality-resolution rate, new unmatched localities (feeds the gazetteer review queue).

## Blend (server, per the data contract)
Per locality x property class x family: n, p25 / median / p75 of observed ppsf (price / repaired area) over a rolling 30 days, latest observation per fingerprint.
A family counts only with n >= 5. Display a range (lowest family p25 to highest family p75) with the number of families and n; never average families into one point;
flag when family medians differ by more than 25%. Confidence A: 2+ families, n >= 10 each, newest <= 14 days; B: 2+ families, n >= 5; C: one family; D: none.
Published rate tables and Jantri appear beside the range as context, not inside it.

## Asks to the file producer
Per-listing URL and listing id, scrape date, locality id (or lat/long), area basis, price basis. Until then everything above runs on repairs and flags.

## Build phases
P1 intake adapter (`intake-file PATH`), repairs, fingerprints, typed table, health report. P2 GujRERA linking. P3 bundle contract with the server. P4 daily automation.
The JSON and XLSX in Drive duplicate the CSV; verify equality and ingest one.
