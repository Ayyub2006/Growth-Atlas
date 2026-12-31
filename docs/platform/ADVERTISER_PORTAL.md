# Advertiser portal and pilot admin tools (Plan 3 Tasks 5 and 6)

## What exists
- `/advertiser/*` (service `atlas_platform.portal.app:app_factory`): sign in (password, optional TOTP), my placements, creative builder with live previews in all five slot sizes and a policy checklist, funnel per placement and creative, lead CRM shell with CSV export.
- `/admin/pilot/*` (in the admin service): onboard an advertiser, review and approve or reject creatives, book guaranteed weeks (10-minute atomic holds), all funnels, launch-gate checklist (checks 1 to 3 of `deploy/launch_check.sh`, same queries).

## Security model (migration 0037)
- The portal connects as a member of `atlas_portal`. That role can read no table; it can only EXECUTE `portal.*` functions.
- `portal.authenticate(email, password, totp, ip)` is the only way to get a session. It verifies the bcrypt hash and the RFC 6238 code inside the database, enforces the lockout (5 failures in 15 minutes per ip or per email) and returns a random token generated in the database. No function returns a user id or creates a session from one.
- Every data function takes the session token and derives the advertiser from it. There is no advertiser argument to forge.
- TOTP seeds are encrypted with `atlas.portal_key` (a session setting set by the service from `ATLAS_PORTAL_KEY`; never stored). The service fails closed without it.
- Passwords are set by the invitee through a one-time link (7 days); an admin never knows them. Only hashes are stored.
- Cookie `atlas_advertiser_session`: HttpOnly, Secure, SameSite=Strict, path `/advertiser`, 8 hours. Every POST needs a CSRF token (header or form); the pre-login forms use a double-submit cookie.

## Environment (service not yet in docker-compose or Caddy: deploy wiring is pending Nash's go-ahead and a Motus-style quiet window)
- `ADVERTISER_DATABASE_URL`: a LOGIN role `IN ROLE atlas_portal` (create it by hand; its password lives only in `.env`).
- `ATLAS_PORTAL_KEY`: at least 16 random characters, `.env` only. Losing it invalidates enrolled TOTP seeds.
- `ATLAS_AD_ASSET_DIR`: the same ad-assets volume the admin service writes.
- Run behind the proxy with `--proxy-headers --forwarded-allow-ips=<caddy ip>` exactly like the admin service; without it every visitor shares the proxy's address and five failures lock everyone out.

## Known limits
- Rate limits on preview and write endpoints are per process (see `ponytail:` in `portal/app.py`).
- The lead CRM holds no visitor PII; rows arrive from Task 4 (blocked on the SMS provider). Until then the screen shows an empty state.
- `forecast_per_day` is a page-level aggregate shown only after 28 days of measured viewable impressions.
