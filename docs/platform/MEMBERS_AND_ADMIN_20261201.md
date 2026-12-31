# Members and Admin (2026-12-01)

Sign up and sign in on growthatlas.in with an email and a password; an admin role with an authenticator-code step-up and a console. Google sign-in is provisioned, not wired.

## What exists
- Pages (noindex): `/register`, `/login`, `/account` (profile, change password, sign out), `/account/admin` (admin console: authenticator step-up, members, activity). Links: header "Account" (desktop), footer "Account".
- API `/api/v1/auth/*`: `register`, `login`, `logout`, `me`, `password`, `admin/totp/begin`, `admin/totp/verify`, `admin/users`, `admin/users/{id}/role`, `admin/users/{id}/status`, `admin/audit`. Code: `platform/src/atlas_platform/members/`; database: `migrations/0062_members.sql` (schema `members`).
- Switch: `MEMBERS_REGISTRATION=closed` in the API environment refuses new sign-ups (sign-in keeps working). Default open.

## Security model
- Passwords: argon2id made in the API (64 MiB, t=3); the database never sees one. Policy: 10 to 128 characters, no short common list, not containing the address's local part. A wrong address and a wrong password get the same answer and the same cost; 5 failures per address or 30 per IP in 15 minutes lock it (429, one guess at a time per address, so parallel guessing cannot slip under the limit).
- Address: pgcrypto ciphertext + keyed HMAC (`ATLAS_PII_KEY`), never in a log, error or response except to its owner.
- Sessions: 256-bit random token in an HttpOnly, Secure, SameSite=Lax `__Host-ga_session` cookie; only the SHA-256 is stored; a member's lasts 30 days, an admin's 8 hours. Every state-changing call must be JSON and, when a browser names an Origin, it must be this site.
- Database: `atlas_public` has no table access, only EXECUTE on `SECURITY DEFINER` functions with a pinned `search_path`. Admin functions re-check inside the database that the session is live, the member is an active admin and an authenticator code was entered in the last 30 minutes.
- Authenticator (RFC 6238, computed in the database; the secret never leaves it after enrolment; a code works once; 5 wrong codes block 15 minutes). Enrolment works only inside a 2-hour window the SERVER opens (when an admin role is granted), only until the first code is confirmed, and only the session that started it may restart it. A stolen password alone cannot attach an attacker's authenticator.
- Nobody changes their own role or disables themself; the last active admin cannot be demoted or disabled; a role change signs that member out everywhere; every change is in `members.audit`.

## Making the first admin
1. Register at `/register` with your own address.
2. On the server operator's shell: `platform/scripts/member_set_role.sh you@example.com admin` (reads the key on the server, sends it on stdin; no web route does this).
3. Sign in at `/login`, open `/account/admin`, set up the authenticator within 2 hours (type the setup key into the app), enter the 6-digit code.
4. From then on the console lists members and lets you make another member an admin (they have 2 hours from your click to set up their own authenticator), disable or enable a member, and read recent activity.
To re-open setup (window lapsed): run the script again with `admin` (it resets the authenticator and signs that member out).

## Google sign-in (later)
`members.identity (provider, subject, member_id)` exists and is empty. Wiring it means: an OAuth client from Nash, a `/auth/google` start and callback route that verifies the ID token, and linking an existing member by verified email. A Google-only member has `pw_hash NULL` (password login says wrong password for them; `/account` hides the password form).

## Known limits (stated, not hidden)
- No email is sent: no address verification, no password reset, no "new sign-in" notice. A forgotten password is reset by the server owner for now. Registration answers "already registered" for a known address (user enumeration, accepted until verification exists; rate limited to 8 sign-ups per hour per IP).
- Lockout can be triggered against a victim's address by 5 wrong guesses (15 minutes); accepted.
- Postgres statement logging must stay off for the API role (`log_min_error_statement`, `log_parameter_max_length`): bind parameters hold the address, the argon2 hash and the setup key. Checked on 2026-12-01: `log_statement=none`, `log_parameter_max_length_on_error=0`, `log_min_error_statement=error` (statement text only, no bind values), no `pg_stat_statements`. Not enforced by code: re-check after any database configuration change.
- Per-IP limits trust the proxy headers the compose file already pins to the edge.

## Console, Admin portal and Advertiser portal (2026-12-01, evening)
- **Console** `/account`: one sign-in; the sidebar follows the role (member, advertiser, admin). Admin dashboard (live numbers), members and roles, data and imports, advertisers, activity. Admin pages need a fresh authenticator code (30 minutes).
- **Roles**: `member`, `advertiser`, `admin`. An admin gives a role under Members; a role change signs that person out.
- **Admin portal** (imports, locality review, ledger, sources, expansion, coverage, performance, pilot ads): on the public host at `/admin/` ONLY for a signed-in admin with a fresh authenticator code: Caddy asks the API (`/api/v1/auth/gate/admin`, forward_auth); 401 or 403 otherwise. The portal then asks for its own login (password + authenticator, own database role): create it once on the server with
  `ssh -t <server> "docker exec -it realty-atlas-admin-1 atlas-platform admin-create <name>"` (prompts for a password, prints the authenticator URI once).
- **Advertiser portal** `/advertiser/`: service `portal` (port 8002, role `atlas_portal_app`, key `ATLAS_PORTAL_KEY` in `platform/.env`). Its own invite-link sign-in: an admin onboards an advertiser at `/admin/pilot/advertisers`, which returns a one-time link; the advertiser sets a password there. Nothing is booked, charged or shown on the site without an admin approval (`/admin/pilot/creatives`).
- **Edge**: `/opt/growthatlas-edge/Caddyfile` (from `deploy/edge/Caddyfile.data-public`) no longer refuses `/admin`; the pre-change file is `Caddyfile.pre-admin-gate-20261201`. The stack Caddy (`deploy/Caddyfile`) gates `/admin/*` and proxies `/advertiser/*`. Neither Caddy has an admin API (`admin off`): a config change needs a container restart (the edge: `docker restart growthatlas-edge`, about 3 seconds).
- The `portal` container must be on the `edge` network with the alias `portal` (compose now says so; until the next release recreates it, it was attached by hand with `docker network connect --alias portal`).
- Local QA stack: `platform/scripts/qa_stack.py` (scratch database, both portals, test logins). Never on the server.
