# CI/CD performance standard (adopted 2026-12-03)

Adapted from the "GitHub Actions build and deployment optimization" plan Nash supplied. Atlas deploys from a release runner on the VPS (`/root/atlas-release/release.sh`), not from GitHub Actions, so each practice is mapped to where it lives here. Targets are targets until measured; the measured baseline is below.

## Measured baseline (`deploy/release-kpis.sh`, 100 receipts to 2026-12-03)
- Deploy (start to deployed): median 276 s, p95 441 s (min 153 s, max 521 s).
- Live smoke suite after deploy: median 186 s, p95 1,468 s (the long tail is full runs).
- Outcomes: deployed 74, gate_failed 29, rolled_back 2, no END 5.
- Platform image after this change (local, measured): cold build 24.9 s; rebuild after a source edit 2.3 s.

## Practice by practice
| Practice | Atlas status |
|---|---|
| Dependency caching | web: `npm ci --prefer-offline` with a BuildKit cache mount; platform: `uv` cache mount (new). CI: `setup-node` and `setup-uv` caches (new). |
| Docker layer caching and layer order | web already multi-stage with the lockfile copied first. platform fixed: dependencies install before `src/` is copied, so a source edit no longer reinstalls them (new, measured above). |
| `.dockerignore` | web had one; platform now has one (new). |
| Parallel independent jobs | `.github/workflows/ci.yml`: web (types, lint, unit) and platform (ruff, pytest with Postgres) run in parallel after change detection (new). |
| Shallow checkout | `fetch-depth: 1`, `persist-credentials: false` (new). |
| Path filtering, docs-only skip | CI: `paths-ignore` for docs and markdown, plus a job-level change detector that fails safe to "run everything". Release: `release.sh` exits with "nothing to build or deploy" when only `docs/` or `*.md` changed since the LIVE revision (new; `FORCE_DOCS=1` overrides). `deploy/sync.sh` already deploys web-only when only `web/` or `docs/` changed. |
| Concurrency | CI cancels superseded PR runs; production deploys are serialized by the release lock and never cancelled mid-flight. |
| Build once, deploy the same artifact | `release.sh` deploys a committed SHA from `git archive`; the web image is built on the host from that exact tree. A registry image (GHCR) is NOT adopted: the host builds, and the build is the slow part (see remaining bottlenecks). |
| Affected-service-only deploys | `sync.sh` scope web/full already exists. |
| Health check and rollback | canary after deploy; rollback target is the live revision (existing). |
| Least privilege, pinned actions | `permissions: contents: read`; actions pinned to commit SHAs resolved with `gh api` (checkout v4.2.2, setup-node v4.1.0, setup-uv v5.1.0). Re-resolve on upgrade. |
| Quality gate that cannot be skipped | `ci-status` always runs and fails on any failed, cancelled or timed-out job; a skipped job (nothing changed there) passes. |
| KPIs | `deploy/release-kpis.sh` prints deploy and suite medians, p95 and outcome counts from the receipts. |

## Findings from applying it (real gaps, fixed)
- The release smoke suite runs only Playwright: **unit tests never ran in the release path**. A guard test (`settle-guard`) was red on the committed tree and nobody saw it. CI now runs them; the failing component was wrapped as the guard requires.
- `ruff check` had 13 errors in the platform; fixed. `ruff format --check` flags 30 older files; advisory in CI until a mechanical reformat.
- Four `no-explicit-any` lint errors in web tests; fixed.
- `grep -q -v` misbehaves under `ugrep` (the shell's grep): use `grep -v … | head -1` for "is there any other line" checks.

## Not adopted, and why
- GHCR image publishing: the VPS runner builds from the committed tree and the GitHub repo is private; a registry round-trip adds a push and pull for little gain at this build size. Revisit if builds move off the VPS.
- Trivy scans in CI: needs the image built in CI first; the platform image is built on the host. Revisit with the registry step.
- Reusable workflows repo (`devops-standards`): worthwhile at 3+ repositories; this standard is the template to lift.
- Turborepo/Nx remote caches: single Next.js app; no benefit yet.

## Remaining bottlenecks (measured)
- Deploy median 276 s is dominated by the web image build on the VPS; next lever is the Next.js build cache (already mounted) and skipping `next build` for data-only changes.
- Full live suite is ~24 min; the smoke pair is ~2 min.
