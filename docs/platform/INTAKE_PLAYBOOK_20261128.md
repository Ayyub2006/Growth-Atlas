# Intake playbook: import, relabel, merge, verify (2026-11-28)

Repeatable for every MacPc drop. Approximate data keeps flowing: a warning never blocks, only a failed gate (wrong shape, privacy flag, row mismatch) does.
Run from `/root/wt-release/platform` with `PYTHONPATH=src .venv/bin/python scripts/atlas_intake.py ...` (production by default; `--local-container atlas-unit-pg --user <u> --db <d>` rehearses on a throwaway DB).

| # | Step | Command | Pass looks like | Rollback |
|---|---|---|---|---|
| 1 | Profile (offline) | `profile <drop-dir>` | 0 unclassified, 0 privacy flags (or each flag reviewed); last line shows shape-validated vs family-routed | nothing written |
| 2 | Init control schema (idempotent) | `init` | "ready (idempotent)" | none needed |
| 3 | Stage | `stage <drop-dir> --drop-id <id> --schema intake_<id> [--replace]` | `ok N, problems 0, skipped 0`; exit 0 | `DROP SCHEMA "intake_<id>" CASCADE` (recorded schema only) |
| 4 | Relabel (labels only, no reload) | `relabel <drop-dir> --drop-id <id>` | fails closed if the file hash or row count differs from the receipt | rerun |
| 5 | Review | `report` | receipts all ok; family-routed tables stay staged until their shape and geography are reviewed | n/a |
| 6 | Merge (publish) | `merge --drop-id <id>` | gated on the recorded drop and receipt (shape, no uncleared privacy flag, rows match); one transaction; prints the summary-row count and writes it on the receipt | delete the drop's rows from `ext_macpc.*` (the published view then falls back to the newest other capture) |
| 7 | Verify | `GET /api/v1/datasets`, `/datasets/city-listings` (freshness line, 83,122-style usable counts), one city page; then `report --write docs/platform/intake-receipts` | newest capture date and usable share as expected | n/a |

## Rules
- Production writes: staging and merge are additive and reversible; a merge is rerunnable (idempotent per drop). Do it, then verify; do not hold approximate data for precision.
- A replay of an older drop never changes what is public: the published view follows the newest capture date.
- Freshness: the dataset page states the newest capture date and its age and says so when it is over 14 days old; `report` flags `STALE` the same way. A stale dataset is still shown, labelled.
- Releases: code ships only through `/root/atlas-release/oneshot-fast*.sh` (preflight refuses a rollback that is not the live revision). Data merges need no release.
- Dated receipts: every `report --write` lands in `docs/platform/intake-receipts/intake-report-YYYYMMDDTHHMMSSZ.txt (UTC, never overwritten)`; commit it with the change. Release receipts are in `/root/atlas-release/receipts/`.

## First drop (city listings v2, 2026-11-28)
Staged 87,280 rows (1/1 ok, shape-validated) -> relabelled -> merged: 829 summary rows (source x capture date x type x bedrooms, n >= 5); 83,122 of 87,280 listings usable (95.2%); live at `/datasets/city-listings` and `/api/v1/datasets/city_listing_summary`. See `intake-receipts/`.

## Backlog (throughput, 2026-11-29): table-scoped relabel
`relabel` re-profiles the WHOLE drop and makes one ssh/psql round trip per receipt, so a one-table contract correction (units receipt, 2026-11-29) takes 8+ minutes for 94 receipts. DONE 2026-11-29: `relabel <dir> --drop-id <id> --only <table,...>` (profiles just those files). Original plan: `relabel --only <table,...>` that profiles only those files, reads the matching receipts and writes the updates in ONE DB session, and still requires file sha256 + row count to match the receipt for every receipt it changes (fail closed, no weaker check). Not a bypass of the integrity check; a smaller blast radius.

## Jantri (2026-11-29)
Contract `jantri` now matches `^jantri_rates` by SHAPE (required columns) so the receipt can reach `match_basis = shape`; `jantri_catalogue` is its own contract. After migration 0059 is live: `relabel <v6 drop dir> --drop-id v6_full_20261127 --only jantri_rates_gujarat`, then `merge --drop-id v6_full_20261127 --dataset jantri`. Rollback: `DELETE FROM ext_macpc.jantri_village_rate WHERE drop_id = 'v6_full_20261127'` (the published view and the web panel then disappear). Unknown on purpose: the export labels its rate columns j1 / j2 without a unit; MacPc should confirm (statutory convention is rupees per sq m) before any comparison with asking prices.

## Jantri: merged and unit confirmed (2026-11-30)
`relabel --only jantri_rates_gujarat` then `merge --drop-id v6_full_20261127 --dataset jantri`: 325 village summary rows, live on the Ahmedabad page (panel `d-jantri`). Source file `jantri_rates_gujarat_2026-11-27.csv`, sha256 e00e821d..., 1,822 rows, hash re-checked before the relabel; drop kept at `/root/atlas-data/v6-handover-20261130/` (from the GitHub release `data-drop-2026-11-27-v6-full`, 33 MB zip, downloaded with Nash's yes).
MacPc's answer (GARVI calculator page, 2026-11-25/26): unit is rupees per sq m (the page's area field is "Area(Sq. Mt.)"); j2 = base land rate for the survey number (constant across property types, INFERRED from about 15 rows), j1 = rate for the selected property type (equals j2 for Open Plot and Tenement/Bungalow, differs for Flat / Shop / Office), c1 = construction rate (0 for pure-land types). No effective-from date on the page: shown as "observed" (the query date). Nine land types (cmbLandtype 51-59). All rows village-level; 4 districts (Ahmedabad 289 villages, Gandhinagar 8, Kheda 27, Bhavnagar 37). The panel now says rupees per sq m and still never compares with asking prices (per sq ft).

## Imports accumulate (Nash, 2026-11-30; migration 0060)
Published views no longer read "the newest drop". Per grain key the newest DELIVERY of that key is shown: city listings = city x source x transaction x capture date (summary slices and coverage come from the same owning drop); Gujarat listings = source x city x transaction x segment x type x capture date; Jantri = village x land type (a delta drop adds or updates only the villages it carries). A new capture date, city or village is added; a re-delivery of the same key replaces only that key; replaying an older drop adds its history and never overrides a newer delivery of the same key. Drop order = `intake.drop.received_at`, then drop id. The GujRERA pipeline stays newest-recount-per-district on purpose (counts of projects: two recounts must not be added). The city-listings merge takes either staged table `listings_other_cities` or `listings_second_cities` (one per drop).
