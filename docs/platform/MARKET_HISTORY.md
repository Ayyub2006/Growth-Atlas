# Market price history (migration 0050) — operating truth, 2026-11-26

- `market_card_history` holds one row per card per card date, with the card's own `date_basis` (today all `acquired_only`:
  dated by OUR collection, so any chart says "asking prices as collected on <date>"). Baseline seeded 2026-11-26 by one
  `atlas-platform build-market`: 652 rows (293 dated 25 Nov, 359 dated 26 Nov, by each source's collection date).
- **Cohort (decided 2026-11-26):** each point is the KNOWN LISTING POOL as collected through its date: every listing ever seen
  (latest observation per identity), not only that day's crawl. A listing missing from a later drop still counts
  (`test_a_later_point_is_the_known_pool_through_its_date_not_that_days_crawl`). Label points "known listings as collected
  through <date>"; make no price-momentum claim from them. Queued: a fresh-cohort series (only listings seen in each drop)
  as the basis for any change or trend wording.
- **It does not grow on its own.** Rows are added only when `build-market` runs on data with a later collection date.
  There is no automated listing collection on the VPS: listing drops come from the MacPc engine as `data-drop-YYYY-MM-DD`
  bundles (one `drop_day` per source so far). The recurring path is: drop arrives -> `ingest.load_drop` -> `stage` ->
  `atlas-platform build-market` (writes cards and history) -> `publish`. Owner and cadence: not yet set; until a scheduled
  collection exists, a price line gets a new point only per delivered drop.
- `deploy/deploy.sh` runs migrate, seed and publish, not `build-market`; a deploy alone adds no history point.
- Display by number of collection dates per card (useful early, never overclaimed):
  - 1 date: a labelled snapshot ("as collected on <date>, n listings").
  - 2 comparable dates: an "early change" (both dates and sample sizes; no smoothed line, no trend claim) -- only from the
    fresh-cohort series once it exists; from the known-pool series show both snapshots side by side, not a change.
  - 3 or more: a simple point-to-point line, still labelled as asking-listing observations. No fixed waiting period.
