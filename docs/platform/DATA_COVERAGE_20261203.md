# Data coverage ledger (2026-12-03)

Every staged table has a recorded disposition: `platform/src/atlas_platform/intake/coverage.py`, checked against the live receipts by `atlas_intake.py coverage` (exit 1 for any table with none).

| Group | Status | Where it shows or why not | Tables |
|---|---|---|---|
| city listings, newest capture | read | city summaries, coverage, size, locality, facets (merge_city_listings) | 4 pattern(s) |
| portal listings (Gujarat) | read | listing places and per-portal asking detail (merge_gujarat_listings) | 4 pattern(s) |
| GujRERA register | read | project and unit blocks (merge_gujrera_pipeline) | 2 pattern(s) |
| GujRERA promoters | read | Developers and builders block (web/data/promoters.json now; ext_macpc path planned) | 1 pattern(s) |
| Jantri | read | statutory land rates (merge_jantri) | 2 pattern(s) |
| context facts | read | city context group (merge_context) | 18 pattern(s) |
| asking-rate benchmarks | read | Asking rates group on city pages (market_rates) | 4 pattern(s) |
| housing finance and economy | read | India housing finance and economy page (macro) | 26 pattern(s) |
| planned: text and snapshots | planned | NHB Trend and Progress report text (figures to extract); the RBI current-rates snapshot is held back: its six columns are unlabeled and its repo rate (5.50) disagrees with the policy-rate history (5.25 since 2025-12-05), so it needs MacPc's clarification; the RBI HPI release table is empty (0 rows) | 3 pattern(s) |
| planned: market report text | planned | Figures to extract from report text (Knight Frank India report, CREDAI sentiment survey) and chart | 2 pattern(s) |
| not_a_block: no figures | not_a_block | document text with no market figures: a procurement RFP and a web-page boilerplate | 2 pattern(s) |
| planned: Gujarat text documents | planned | Figures to extract from the CAG stamp-duty audit chapter and the Gujarat registration rules text | 2 pattern(s) |
| planned: Ahmedabad metro article | planned | Figures to extract from the Ahmedabad metro article text | 1 pattern(s) |
| not_a_block: geometry reference | not_a_block | district bounding boxes: Atlas ships its own verified boundary files | 1 pattern(s) |
| not_a_block: plumbing | not_a_block | name crosswalk used by the matchers, not a figure to show | 1 pattern(s) |
| context pages (Gujarat) | read | planning notices (context routes) | 1 pattern(s) |

## Held back, and why

- `reference_rbi_current_rates_snapshot_2026_11`: six unlabeled columns, and its repo rate (5.50) disagrees with the RBI policy-rate history (5.25 since 2025-12-05). Needs MacPc to say what each column is.
- `reference_rbi_hpi_press_release_q1_2026_27`: delivered empty (0 rows).
- Estimated rental yield, benchmark rate and institutional tier columns in the provided listing extract: derived by the data provider with an unstated method, so they are not shown; only the listing price per sq ft is used.
- CREDAI developer sentiment survey: narrative text with chart images; answer shares are not extracted yet (the only table still planned). The CAG audit chapter and the Ahmedabad metro article are now parsed into facts; the e-stamping rules are legal text (cited, not charted); the Knight Frank and NHB report texts have their tables read from dedicated tables.
- Sub-registrar map: one district name is garbled in the source (a legacy-font string) and is skipped; the merge reports unmapped names.

## Anonymity

Asking-rate data from public listing portals (including the portal rate tables and the delivered listing extracts) is stored and shown without any site or platform name or URL; `feed` is an internal discriminator and is never published. Tests assert no page or API row names a source site.

## Needs from MacPc

1. Re-send every promoter batch (all districts) as one intake drop, so the Developers block refreshes from the database instead of from CSV files. Today the shipped `web/data/promoters.json` holds 58 batches but only 23 batch files survive on disk (`/root/atlas-drops/promoter_batches`); a rebuild from those 23 now REFUSES to overwrite the shipped file (it would drop coverage in 8+ districts).
2. Say what the six columns of `reference_rbi_current_rates_snapshot_2026_11` are, and confirm the repo rate (it disagrees with the policy-rate history).
3. Re-deliver `reference_rbi_hpi_press_release_q1_2026_27` (0 rows).
