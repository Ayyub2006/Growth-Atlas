# One-shot 23:00 UTC Atlas release runner: implementation plan

> Execution: native (inline). Steps use `- [ ]`.

**Goal:** deploy the reviewed Atlas commit once, after 23:00 UTC, even if no chat is open; roll back automatically if the canary fails; leave a receipt.

**Architecture:**
- `deploy/oneshot_release.sh <target> <rollback>` runs on this VPS.
- It checks each commit out fresh and detached under `/root/atlas-release/` and runs that checkout's own `deploy/sync.sh`. The active worktree is never touched.
- It is scheduled once with a transient `systemd-run --on-calendar` timer. Nothing is persisted in /etc.

**Spec:** Codex message of 2026-11-26 (one-shot, lock, canary, full live suite, receipt, rollback to 082fed1 on canary failure, Atlas only, window guard intact).

## Global constraints
- Touch only growthatlas.in on ucrscraper. No trading-engine files, units or timers.
- The 14:00–23:00 UTC refusal stays in `sync.sh`/`deploy.sh`. The runner also refuses inside the window.
- Rollback SHA is 082fed1, the build live now.
- Every outcome writes a receipt to `/root/atlas-release/receipts/release-<UTC>.txt`.

## Review focus
1. **Timer fires inside the window** (clock skew or a manual run). The runner must refuse and write a receipt, with nothing copied. Test: run it now, at 14:xx.
2. **A second copy runs at the same time.** `flock -n` must make it exit 3. Test: hold the lock, then run.
3. **The canary fails.** The runner must deploy 082fed1 from a fresh checkout and write `REVISION.STATUS` saying it rolled back. This is checked by reading the code, because a real failure cannot be forced safely.
4. **The rollback canary also fails.** The receipt must say `state=broken`. Nothing retries forever.
5. **The suite tree differs from the target.** The receipt must carry a WARN line.

### Task 1: runner + refusal and lock tests
**Files:** create `deploy/oneshot_release.sh`; add tests in `deploy/test_oneshot_release.sh`.
- [ ] Write the test: run it in the window and expect exit 2 with a receipt containing `REFUSED`. Then hold the lock and expect exit 3.
- [ ] Run the test. Expected: FAIL (no script).
- [ ] Implement the runner per the architecture.
- [ ] Run the test. Expected: PASS.
- [ ] Commit.

### Task 2: arm the timer
- [ ] Freeze a copy at `/root/atlas-release/oneshot-20261126.sh`.
- [ ] Run `systemd-run --unit=atlas-release-20261126 --on-calendar='2026-11-26 23:05:00 UTC' --timer-property=AccuracySec=1s -p RuntimeMaxSec=5400 -p Environment=HOME=/root <frozen> <target> 082fed1`.
- [ ] Verify with `systemctl list-timers atlas-release-20261126.timer`. Expected: the next run shows 23:05 UTC.
- [ ] Record the unit, the target and the cancel command (`systemctl stop atlas-release-20261126.timer`) in `docs/RELEASE_2300UTC_20261126.md`.
