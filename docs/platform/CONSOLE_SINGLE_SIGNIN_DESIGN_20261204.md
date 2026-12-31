# One sign-in for the console: design (2026-12-04)

Status: design for review. Nothing here is built. It is the security design that the console move of the advertiser and pilot-ads tools was waiting for.

## Today: three separate sign-ins
| Area | Where | Session | Strength |
|---|---|---|---|
| Members and `/account/admin/data` | Next.js console + `/api/v1/members/*` | members session cookie | admin routes need a live admin session; data routes also need a fresh authenticator step-up (checked again in the database) |
| Admin portal (imports, ledger, review, pilot ads) | `admin` service (`/admin/*`) | its own `admin_session` + TOTP | each admin has a personal database role; Caddy `forward_auth` already asks the API for the members-admin answer before `/admin/imports` |
| Advertiser portal | `portal` service (`/advertiser/*`) | its own sessions | advertiser rows isolated by database functions |

## Target
One members session. Roles on the member decide what the console shows: `admin`, `advertiser` (bound to one advertiser id), plain member.

1. **Auth stays in the API.** The Next.js console never decides access. Every console page calls an API route that checks the session, the role and, for admin writes, `mfa_fresh` (30 minutes) in the database, as `/members/admin/*` does now.
2. **Advertiser scope is a database fact.** An `advertiser` member carries `advertiser_id`; API routes pass it to the existing isolation functions (`portal.lead_list(hash)`). A request can never name another advertiser's id.
3. **CSRF and origin.** Keep the members rule: state-changing requests must come from this site's own origin (`ATLAS_PUBLIC_BASE_URL`) with the `SameSite=Strict` cookie. Same cookie scope for console and API (`/`), so `/admin` and `/advertiser` paths stop needing their own cookie path.
4. **Audit replaces per-admin database roles.** The admin portal's personal database roles give an audit trail at the database. When admin actions move to API routes, each write records `actor_member_id`, route, target and time in an append-only audit table (revoke UPDATE/DELETE). The roles are retired only after that table is live and tested.
5. **No new privileges for the web container.** Console pages are server components that fetch through the API with the visitor's cookie forwarded. The web container still has no database access.

## Order of work (each step ships on its own)
1. Add the `advertiser` role and `advertiser_id` to members (migration + tests for isolation: member A never reads advertiser B).
2. Move the read-only pilot views first (bookings, funnels, launch gate) as `/account/admin/pilot/*`. Admin + fresh MFA. No writes yet.
3. Move advertiser lead views, then the creative builder (uploads: size and type checks stay in the API; assets stay write-only by the ads service).
4. Move the writes (bookings, imports) with the audit table.
5. Retire `admin` and `portal` services and their Caddy blocks; keep `forward_auth` until then.

## Risks to test before each step
- A signed-in advertiser requesting another advertiser's id, in every route (positive control: the test must fail when the check is removed).
- An admin without a fresh step-up on a write route.
- Cross-site POST with the session cookie.
- Upload paths: content type, size, and no path from user input.
- Rollback: the old services stay deployable until step 5, so each step can be reverted by a revert commit.

## Not decided here
Whether advertisers sign in with the same member accounts as readers or get invited accounts only (recommendation: invited only, so a reader account can never be upgraded by a form).

## Build status (2026-12-07, branch console-signin-345)
- Step 3 (done in part): advertiser leads list + status/notes/follow-up update and a creatives list, all through `/api/v1/auth/advertiser/*` (`members.advertiser_leads`, `advertiser_lead_update`, `advertiser_creatives`; advertiser id from the session only). NOT moved: creative builder create/edit/preview/submit (image upload and processing in `portal/builder.py`) and the funnel view. The console links to `/advertiser/creatives` for those until they move.
- Step 4 (done in part): table `members.admin_write_log` (append-only: trigger refuses UPDATE/DELETE/TRUNCATE, no grants), `members._admin_log`, and the first audited write `POST /api/v1/auth/admin/sources/{id}/mapping` (admin + `members._admin` fresh step-up, same-origin check, contact-column rule). Migration 0071. NOT moved: import commit/rollback, review resolve, source on/off (needs `suppress_for_source` in the same transaction), refresh, pilot bookings/approvals. The per-admin database roles stay until every write is moved.

## Step 5: retirement runbook (PREPARED, NOT APPLIED; needs Nash's go)
Preconditions (all must hold; today they do NOT): every old-admin write and every portal page has a console route with the audit row (list above), the old services have had no traffic for a week (Caddy access log), and a current backup exists.
Prepared files: `deploy/retire-old-services/Caddyfile.console-only.snippet` (redirects `/admin*` to `/account/admin`, `/advertiser*` to `/account/ads`) and `deploy/retire-old-services/docker-compose.retire.yml` (profiles `retired` on admin and portal).
Deploy steps:
1. Record the live revision (rollback target) and run the canary baseline.
2. In `deploy/Caddyfile` replace the `/admin*` and `/advertiser*` handle blocks with the snippet; remove `admin` from the edge service's `depends_on` in `platform/docker-compose.yml`.
3. Deploy with the compose override above; restart (not reload) the edge so the Caddyfile is re-read; keep both networks `[default, edge]` for api and web.
4. Canary: `/account/admin` and `/account/ads` 200 after sign-in, `/admin/` and `/advertiser/` answer 308, api and web healthy, one audited write succeeds.
Rollback: restore the Caddyfile and compose from the recorded revision, `docker compose up -d admin portal`, restart the edge. Nothing in the database changes in step 5, so rollback has no data step.
Then (separate go): revoke the per-admin database roles only after `members.admin_write_log` has covered a full week of admin work.
