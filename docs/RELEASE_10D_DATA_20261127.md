# Atlas DATA release r10d, 2026-11-27 06:30 UTC: GIFT City corrections (chained on r10c)

> **Unit:** `atlas-rel-r10d.timer`. Wrapper: `/root/atlas-release/data-release.sh`, around the frozen runner `oneshot-r10d.sh` (sha256 `28f20d54…`).

**Target:** this commit. It contains 6b830e0 (r10c), 5e8238b (district notes), b5e4f91 (GIFT-only case-join split), 6415cb6 (source-cited DTA zone plus the review invariant) and the docs.

**Chain:** `ATLAS_REQUIRE_LIVE=6b830e0…`. The release refuses unless r10c is live, r10c's receipt ends `deployed`, and the host has no note. The gate is checked BEFORE any snapshot (refusal tested 00:48 UTC). **Rollback target:** 6b830e0.

## Steps (wrapper)
1. Chain gate.
2. **Snapshot:** a full `pg_dump -Fc` of the atlas DB (about 377 MB; 28 GB free) at `/opt/realty-atlas/backups/pre-data-release-<ts>.dump`. It is verified with `pg_restore --list`. The pre-release GIFT membership (zone plus reg_no) is saved to `receipts/data-release-<ts>.before.txt`.
3. **Frozen runner:** sync; build api, admin and web; migrate (adds 0052); seed (loads `project_zones`); publish; canary; live suite (`ATLAS_MIN_PASS=240`).
4. **Data checks:**
   - host REVISION line 1 equals the target, and line 2 is `clean`;
   - the API container was created after this run started (the API carries no REVISION env);
   - live API buckets: zone-not-stated 11, SEZ-IFSC 7, DTA 3;
   - 21281 (Janaadhar, reg …MAA01206/EX1/180219) is in DTA;
   - 22450 (Landmark, reg …MAA02184/270318) is in no GIFT zone;
   - the before/after membership diff is written to the receipt.

   Any failed check writes a host `REVISION.STATUS` note, which blocks the chain, and exits 5.

## Rollback semantics (host-wide)
- Every release rebuilds platform, api, admin and web, and re-publishes. Redeploying **6b830e0** through the runner therefore recomputes the old placements: that is the primary rollback.
- The snapshot is the fallback: `docker exec -i realty-atlas-db-1 pg_restore -U atlas -d atlas --clean --if-exists < <dump>`. Use it only if a redeploy cannot run, then re-check the buckets.
- A failed canary rolls back automatically to 6b830e0, per the runner.
- A red live suite or a failed data check leaves the target live, with a host note.

## Evidence
- **Platform tests (unit PostgreSQL):** 72 passed. The 2 failures are pre-existing and also fail on HEAD: engine gazetteer drift and `psycopg_pool` missing locally.
- **Read-only production replay:** GIFT City changes only 22450 out and 21281 in; Ahmedabad changes 0 of 4,882.
- **Codex review** (no Fable, per Nash).
- **21281 sources:** GIFTCL B-DMOList.pdf row 7 "Janadhar Mangla (DTA)", and the NIUA case study. The official register page is unverified because it times out.
- **Expected visible change:**
  - GIFT City buckets go from 2/7/12 to 3/7/11.
  - The district notes for Adalaj and Bhat (titles), and for Gandhinagar and Kalol (pages), go live with this target.

## Armed
- Target: `0e9c9912ddb9cad3c4462cb260ebbd61b953d541`
- Rollback and required live: `6b830e09de700dc41c3ab9cb8cd08d9d0ef38c68`
- Unit: `atlas-rel-r10d`, 2026-11-27 06:30:00 UTC
- Wrapper sha256: `41535afe1025`

## Retargeted 2026-11-27 ~01:05 UTC (before it ran)
- **New target:** `82da2590a53cdab20ee978326695ca13a2236a61` (adds the GIFT City zone overview page).
- **Why:** Nash saw no data on `/gujarat/gift-city`, so the page should ship with the GIFT data correction.
- **Unchanged:** the chain gate, snapshot, data checks and rollback (6b830e0).

## r10c SKIPPED (Nash 2026-11-27: stop running full suites on every small step)
- r10d's target 82da259 contains r10c's 6b830e0, so r10d is now chained directly on **r9c**: `ATLAS_REQUIRE_LIVE=c28580a`, rollback c28580a.
- This means one deploy and one full live suite instead of two.
- The r10c timer is disabled; its unit file is kept.
- The r10d snapshot, data checks and gates are unchanged.
