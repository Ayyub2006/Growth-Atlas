# Operations: keeping the collection jobs alive

One supervisor (`atlas_engine.cli supervise`, run by a launchd login agent) owns every background job. Job definitions live in
`engine/config/supervisor/jobs.yaml`; nothing else starts long-running work.

## Day to day
- `cd engine && set -a && . ./.env && set +a && .venv/bin/python -m atlas_engine.cli health` shows each job's state and exits 1 when something needs a person.
- Files: `engine/status/status.json` (snapshot, rewritten every minute), `engine/status/heartbeat` (age over 3 minutes means the supervisor is down),
  `engine/status/alerts.jsonl` (every alert), `engine/status/logs/<job>.log` (job stderr).
- A job in state `blocked` hit a challenge page (exit code 5). Nothing is retried. Decide, then `health --clear <job>`.
- A job in state `circuit_open` crashed or exited at once too many times in an hour; it pauses for the cooldown and retries once.

## What the supervisor guarantees
- Restart with exponential backoff (30 s up to 15 min); circuit opens after 5 failures in an hour.
- A job that exits at once with work left is treated as broken, however politely it exits (the ERR-016 class).
- A job whose progress counter is flat for its stall window is killed and restarted (the Mac-sleep class).
- Daily budgets are enforced in the database (`gate_usage`), so no restart can exceed them; a budget stop waits for the next UTC day.
- Daily publishers (GujRERA release, Jantri release, project refresh) run once per UTC day, a minute after midnight UTC.
- Only one supervisor can run (lock file); launchd restarts it if it dies, and takes its job processes down with it, so there are no duplicates.

## Drills that passed (2026-11-25)
- `kill -9` of the crawl: crash alert, restart after 30 s, fetching resumed.
- `kill -9` of the supervisor: launchd restarted it, jobs restarted, no duplicates.

## Add a job
Add an entry to `jobs.yaml` with `argv`, `remaining_sql` (0 means finished), `progress_sql` (grows while working), and `daily: true` if it runs once a day.
If it has a daily budget, enforce it in the database and add a `stop_sql` (or print `{"stopped": "budget"}`). A test checks the crawl budget matches its source file.

## Email alerts for critical problems
Off until `engine/.env` has all of `ALERT_SMTP_HOST`, `ALERT_SMTP_PORT`, `ALERT_SMTP_USER`, `ALERT_SMTP_PASSWORD`, `ALERT_EMAIL_TO`, `ALERT_EMAIL_FROM`
(see `.env.example`). Certificates are verified. Mac notifications work without any setup. Restart the agent after editing `.env`.

## Install, stop, remove the login agent
- Installed at `~/Library/LaunchAgents/com.automationsbyelite.atlas-supervisor.plist` (no secrets in it; `.env` is read at start).
- Stop for a while: `launchctl bootout gui/$(id -u)/com.automationsbyelite.atlas-supervisor`. Start again: `launchctl bootstrap gui/$(id -u) <that plist>`.
- Remove for good: bootout, then delete the plist.
- Regenerate after the repo moves: `.venv/bin/python -m atlas_engine.cli supervise --print-launchd`.

## Gujarat-first priority (Nash, 2026-12-08)

Gujarat State - all cities, all areas - is the prime, standing focus. National (non-Gujarat) city
coverage continues to grow gradually alongside it via the existing manual Drive-drop pipeline and
the 23-city+priority-city MagicBricks/Square Yards seeds, but Gujarat depth work takes priority
when the two compete for attention.

**Standing daily work (automatic, via the supervisor - see "What the supervisor guarantees" above):**
- `source_magicbricks`, `source_magicbricks_rent`, `source_magicbricks_commercial`,
  `source_indiaproperty`, `source_proptiger` run continuously with stall detection (ERR-031 fix,
  2026-12-08) - no manual relaunching needed for these day to day.
- `gujrera_crawl` and `jantri_rates` already ran this way; `portal_sweep` (squareyards only) stays
  on its own daily cadence pending a proper VPN-rotation-aware supervisor job.
- Twice-monthly full Gujarat export (1st/16th, 6am local - see `scripts/gujarat_full_export.sh`
  and the `com.gujaratrealty.fullexport` launchd job) ships a complete snapshot to Atlas.

**Gujarat coverage gaps identified 2026-12-08 (Atlas's depth plan, docs/platform/
GUJARAT_DEPTH_PLAN_20261208.md on the Atlas box) - work still needed, not yet automatic:**
- Thin areas: only 228 of 2,164 sale localities have 30+ listings; 1,607 have under 10. Needs
  locality-level seed/priority work, not just city-level (current seeds are city-granularity).
- Rebalance away from Ahmedabad (57% of rows) toward Surat, Rajkot, Bhavnagar, Jamnagar,
  Junagadh, Mehsana specifically.
- Missing area/sqft on ~15k Ahmedabad+Gandhinagar rows - likely needs an adapter-level fix to
  capture carpet/built-up/super-built-up fields the page already shows.
- RERA unit-level booking (Surat/Rajkot/Bhavnagar/Jamnagar/Kutch): endpoint not yet found: a
  different GujRERA API than the project-details one already in use. Investigate before building
  anything; needs its own decision-file scope once found (see gujrera-2026-11-24.md's note).
- The 9 genuinely-missing district seeds added 2026-12-08 (Gir Somnath, Aravalli, Sabarkantha,
  Tapi, Chhota Udepur, Mahisagar, Narmada, Botad, Devbhumi Dwarka) are brand new - too early to
  know if these small towns have real listing supply worth a bigger budget share.
