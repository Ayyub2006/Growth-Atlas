# Atlas sync: push complete, verified drops from the Mac to the Atlas main environment

Status: DRAFT for Nash's approval. Nothing below is built yet. Receiving-side spec (Atlas repo): `docs/platform/MACPC_INGEST_SPEC_20261127.md`.

## Why
Data moves today as GitHub pre-releases that a Claude session on the VPS has to download and load by hand. When that session is busy or gone, the data waits. Nash wants to export on the Mac and have it land in the Atlas main database without a session in the loop.

## Goals
1. One command (`atlas-sync push`) sends a complete drop; a schedule can run it after each collection round.
2. A drop is never half-visible: the receiving worker only acts when the READY file arrives last.
3. Every table is verified before it leaves (sha256, row count, types, contact scan) and again on arrival (receipt).
4. Re-running is safe: resumable uploads, idempotent loads, per-table replace or upsert as declared in the manifest.
5. Atlas-side merge stays Atlas's: the Mac never writes production tables.
6. A one-line self-test proves the path end to end.

## Non-goals
Two-way sync. Merge logic on the Mac. Any database credential on the Mac (in the recommended option). Changing Atlas's production schema.

## Anti-goals (failure even if it "works")
Personal data (sellers, brokers, contacts) reaching Atlas. A silent partial load. A credential in chat, in git or in a log. The Mac depending on a Claude session to be awake.

## Decided by the receiving side (Atlas spec)
- Transport A (Atlas's default, recommended): restricted SFTP inbox. A no-shell user may only write files into `/srv/atlas-inbox/incoming/<drop>/`. Key: ed25519, generated on the Mac, only the public key leaves. Upload order: table CSVs, then `MANIFEST.json`, then an empty `READY` file last.
- Worker on the VPS (5-minute timer): checks sha256 and row counts, loads into schema `macpc_stage` as role `macpc_loader` (that schema only), swaps tables atomically, writes `macpc_stage.delivery_receipt`, then runs Atlas's own idempotent merge into `ext_macpc`.
- Transport B (alternative): SSH tunnel to the VPS loopback `127.0.0.1:5440` with a restricted key (`restrict,permitopen="127.0.0.1:5440"`, no shell) and a DB role limited to `macpc_stage`; the password would live in the Mac's `engine/.env`. Nash chooses; Atlas's default avoids any DB login on the Mac.

## Mac side: what gets built
1. **Manifest v3 per table** (Atlas asks): `mode` (replace | upsert), `pk`, column types, `rows`, `sha256`, `as_of`, `source`; plus `drop_id`.
2. **Stable, unqualified table names** (already true) and no hard-coded schema.
3. **Type pins:** ids as text, dates ISO-8601, money numeric.
4. **`drop_id` and `row_hash` columns** in every table (hash over the row's data columns, stable ordering).
5. **Upserts delete only via a boolean `_deleted` column.**
6. **Public-use tables carry no seller, contact or URL columns.** Today listing tables carry `url` and `title` "for lineage only". Proposal (my call, to confirm): each listing table is shipped twice, a public projection without `url`/`title`, and a `_lineage` table keyed by `row_hash` holding `url`, `title`, `snapshot_sha256`.
7. **`atlas-sync` commands:** `build` (export + manifest + checks), `push` (upload in the required order, resumable), `selftest` (3-row `_selftest_<ts>` drop), `status` (list local drops and remote receipts), `keygen` (first-run ed25519 key, private key never printed).
8. **Transport interface:** `upload(local, remote)`, `list(remote)`, `read(remote)`; real implementation shells out to OpenSSH `sftp -b` with the pinned host key; a directory-backed fake implements the same interface for tests (no network in tests).
9. **Pre-upload gates (fail closed):** manifest matches files; hardened contact scan on every text column; GujRERA projection current; no table without a pk when mode is upsert.
10. **Config in `engine/.env`:** host, port, user, key path, pinned host-key fingerprint. No secret is ever echoed or logged.
11. **Schedule:** a launchd job (like the supervisor's) runs finalize, build and push once per UTC day after the collection round, and only when something changed since the last receipt.

## Resolved by Atlas (27 Nov 2026, after review of this draft)
- **Receipts back:** the intake step writes `/srv/atlas-inbox/receipts/<drop>.json` (status loaded | failed, rows per table, times, error) into a directory the Mac's key can read but not write; the merge result is a separate `<drop>.merge.json`. `atlas-sync status` reads these over SFTP.
- **Two identities on the VPS:** `macpc_loader` (staging schema only, INSERT-only on the receipt table) parses CSVs; a different role `macpc_merger` with an explicit table allowlist re-verifies the receipt's sha256 and does the merge. The loader never has production grants.
- **`rera_no`:** Atlas keeps its district + normalized name + address join for now; the Mac sends `prjRegId` as a text pk. The public PR/GJ/... number (needs a new fetch of the registered-projects list or certificate PDFs) is a separate decision.
- **URL / title:** the twin is accepted: each listing table ships as a public projection without `url`/`title` plus a `_lineage` table (`row_hash`, `url`, `title`, `snapshot_sha256`) that Atlas lands in its own schema (`macpc_lineage`), readable by neither the merger nor any public role.

## Still needs Nash
1. **Transport:** A (SFTP inbox, recommended, no DB login on the Mac) or B (tunnel to the VPS loopback port 5440 with a restricted key and a DB password in the Mac's `engine/.env`).
2. **Approval to generate the ed25519 key** on this Mac (only the public half leaves).
3. **Go-ahead to build** once 1 and 2 are settled; Atlas will then send the exact server-side commands.

## Left to the builder
Exact manifest JSON layout (keep v2 files readable), sftp batch/retry details, `row_hash` canonicalisation, launchd plist, selftest content.

## Test approach
Tests first, with the fake transport: manifest completeness and types, ordering (READY last, never when a table fails verification), resume after a partial upload, contact-scan refusal, `_deleted` handling, selftest drop, and a golden manifest from a small real drop.
