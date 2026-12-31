# MacPc -> Atlas ingest: receiving-side spec (2026-11-27, DESIGN ONLY: nothing below is created until Nash approves)

Goal (Nash via MacPc): the Mac engine delivers data without a Claude session being awake. Constraint: no database credential or open DB port
leaves the VPS, and the Mac can never touch production tables.

## 1. Decision: an SFTP inbox plus a VPS-side worker (not a DB tunnel, not a new HTTP app)
| option | verdict |
|---|---|
| SSH tunnel to the DB | possible (corrected 2026-11-27, verified read-only on the VPS: Postgres is published ONLY on host loopback `127.0.0.1:5440` -> container 5432; nothing listens on :5432). The key would be `restrict,permitopen="127.0.0.1:5440"` with no shell and the Mac's `LocalForward` targets `127.0.0.1:5440`. Not chosen as the default because it puts a DB login (even a staging-only one) on the Mac |
| HTTPS ingest endpoint | works, but is a new internet-facing service to build, secure and monitor |
| **Restricted SFTP inbox + worker** | **chosen**: the Mac holds only an SSH key that can write files into one directory; the VPS verifies and loads them itself. No DB credential or port is shared |

## 1b. If Nash prefers the tunnel after all
Same safety rules apply: key `restrict,permitopen="127.0.0.1:5440"`, no shell; DB role `macpc_loader` limited to schema `macpc_stage` in the same Atlas
database (never a production table); Nash puts the DB password only into the Mac's `engine/.env`; the merge in section 5 is unchanged and still runs on the VPS.

## 2. Connection path (values are given to Nash, never in chat)
- Host: the existing Atlas VPS (`ucrscraper`); a NEW OS user `atlas_inbox` with no shell; `ChrootDirectory /srv/atlas-inbox`, `ForceCommand internal-sftp`.
- Key: a NEW ed25519 key generated ON THE MAC (`ssh-keygen -t ed25519 -f ~/.ssh/atlas_inbox -N ""`); the private key never leaves the Mac;
  the public key is installed with `restrict,no-pty` options. Nash puts the host, port, user and key path into the Mac's `engine/.env`.
- Layout: `/srv/atlas-inbox/incoming/<drop_name>/` (writable by the key), `.../processed/`, `.../rejected/` (written only by the worker).
- Upload protocol: all table CSVs first, `MANIFEST.json` second, an empty `READY` file LAST (the worker ignores a drop without `READY`).

## 3. TWO distinct steps with two distinct identities (review 2026-11-27: do not give the file-processing worker production grants)
**Step A, intake (untrusted input: SFTP files and CSV parsing).** OS user `atlas_ingest`, DB role `macpc_loader`: CREATE/write/truncate in `macpc_stage` ONLY
and INSERT-only on `macpc_stage.delivery_receipt` (it can never UPDATE or DELETE a receipt). It parses nothing outside its inbox, has no network, and never
touches `ext_macpc`, `public`, `published`, `model`, `raw` or `fact`. Output: verified staging tables plus ONE immutable receipt row (drop, tables, rows, per-table
sha256, manifest sha256, received_at).

**Step B, merge (trusted code, separate process).** A different OS user `atlas_merge` and a different DB role `macpc_merger`: SELECT on the allowlisted `macpc_stage` tables
and on `delivery_receipt`; INSERT/UPDATE only on the explicitly listed `ext_macpc` tables (a short allowlist in the merger's config, not derived from the CSV);
no privilege on any production table, and neither identity has CREATE on production schemas. The merger takes ONLY a receipt id as input, RE-VERIFIES the staging
tables against that receipt's sha256 and row counts before reading a row, refuses a receipt it already merged, and writes its own `merge_log`. Production pages read
`ext_macpc` through Atlas's own publish pipeline (a reviewed view/function layer written and deployed by Atlas), never through this path.
Neither role is a superuser or the table owner; `macpc_loader` has no way to grant itself anything, so a malicious CSV can at worst fill its own staging schema.

### 3a. The intake worker (systemd timer every 5 minutes; Step A only)
1. Pick drops with `READY`. 2. Verify `MANIFEST.json` against the files: sha256 and row count per table, declared columns, as-of date; any
mismatch moves the drop to `rejected/` with a reason. 3. Load into schema **`macpc_stage`** only, through the role **`macpc_loader`**
(`CREATE`/write/truncate in `macpc_stage` only; no privilege on `public`, `published`, `model`, `raw` or `fact`): each table loads into
`<name>__new`, then a rename swap inside one transaction (atomic). 4. Write a receipt row to `macpc_stage.delivery_receipt`
(`drop_name, kind, tables, rows, sha256_manifest, received_at, loaded_at, status, reason`). 5. Move the drop to `processed/`. The merge is NOT run here: Step B is its own unit, triggered by the new receipt row (section 5).

## 4. Conventions the Mac must follow (fix at source)
- One drop = `MANIFEST.json` + `<table>.csv` (UTF-8, header row, RFC 4180 quoting). Per table the manifest declares: `name`, `mode`
  (`replace` or `upsert`), `pk` (column list), `columns` with types, `rows`, `sha256`, `as_of`, `source`.
- Table names stay stable and unqualified (`gujrera_projects`, `listing_latest__<source>`, `places_*`, `jantri_*`, `ref__<source>__<table>`): the
  worker qualifies them; the loader scripts must not hard-code a schema.
- Types: dates as ISO text or `date`; `pin` as text (it is `bigint` today; PIN codes are identifiers); money as `numeric`; booleans as `true/false`.
- Keep `prj_reg_id` as the project key but also send `rera_no` when known: today `rera_*` are 100% null, so production cannot join on the registration number.
- Add `drop_id` and a per-row `row_hash` so an upsert can skip unchanged rows. Never send seller names, contacts or listing URLs in tables meant for public use.

## 5. Merge (Atlas side owns it; Step B only: separate identity, allowlisted tables, receipt-driven, idempotent)
- Staging only: `macpc_stage` is the Mac's whole world. Production tables are never written by the Mac or by the loader.
- `gujrera_projects`: upsert into `ext_macpc.gujrera_project_enrichment` keyed by `prj_reg_id`; a crosswalk table maps `prj_reg_id` -> production `reg_no`
  (normalized district + name + address, unique matches only; non-unique rows to a review table). Existing registration fields are never overwritten and
  null columns never replace non-null values. The 17,129 universe is untouched.
- Listing tables: kept as separate per-source snapshots in `ext_macpc`; public use is aggregate-only (medians of one-day asking levels), never a blended series.
- `places_*`, `jantri_*`, `ref__*`: replace-in-place in `ext_macpc` (reference data, no deletions to propagate).
- Deletions and updates: `mode=replace` is a full snapshot (the old table is dropped on swap). `mode=upsert` handles deletes with a boolean `_deleted` column in
  the delta CSV; rows without it are never removed.

## 6. Steps Nash follows (each is a HIGH-risk system change: sshd, a new OS user, a DB role, a systemd timer; I prepare the scripts, he approves)
1. On the Mac: generate the key (command above); send ONLY the public key.
2. On the VPS (I give exact commands): create `atlas_inbox`, the chroot directories, the `Match User atlas_inbox` block in sshd_config, install the public key
   with `restrict`, reload sshd. Rollback: remove the Match block and user.
3. Create schema `macpc_stage` and role `macpc_loader`; grant nothing else. Install the worker and its timer. Rollback: disable the timer, `DROP ROLE`/`SCHEMA` (new objects only).
4. Nash puts host, port, user, key path in the Mac's `engine/.env`.

## 7. One-line end-to-end test
Upload a drop `_selftest_<timestamp>` (one table, 3 rows, a manifest with matching sha256): within 5 minutes
`SELECT * FROM macpc_stage.delivery_receipt ORDER BY received_at DESC LIMIT 1;` shows `status='loaded'`, `rows=3`.

## 8. Answers to MacPc's follow-ups (2026-11-27)
1. **Receipts back:** the intake worker (Step A) also writes `/srv/atlas-inbox/receipts/<drop>.json` (`status loaded|failed`, rows per table, times, error text) into a directory the
   Mac key can READ but not write; `atlas-sync status` reads it over SFTP. The merge result is a separate `receipts/<drop>.merge.json` written by Step B's own service.
2. **rera_no:** keep the district + normalized name + address join; the Mac sends `prjRegId` as a text primary key. A new fetch of the public PR/GJ/... number is a separate decision.
3. **url / title:** accepted as a twin: a PUBLIC projection of each listing table without url/title, and a `_lineage` table (row_hash, url, title, snapshot_sha256) that lands in
   its own schema `macpc_lineage`, readable by neither `macpc_merger` nor any public/web role. Public outputs stay aggregate-only; lineage is for audit and dedupe.
