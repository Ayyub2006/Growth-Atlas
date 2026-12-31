# Realty Atlas Plan 2: Public Site + Admin Portal Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (Nash: inline, token-light). Steps use checkbox (`- [ ]`) syntax.

**Goal:** Serve the prototype's screens from the live ucrscraper database as an SEO-ready public site, plus an authenticated admin portal for imports, locality review and the ledger. It runs honestly at today's 0% coverage.

**Architecture:**
- **API:** a read-only Python **FastAPI** service (`platform/src/atlas_platform/api/`) that reads only the `published` schema.
- **Site:** **Next.js** (App Router, server-rendered) in `web/`, rebuilt from the prototype's components.
- **Admin:** a separate FastAPI admin service (`platform/src/atlas_platform/admin/`) with password + TOTP login. Each admin connects to Postgres as their OWN login role, so `pii.read_contact` logs the real actor (Plan 1 vault rule).
- **Routing:** everything sits behind **Caddy** in the `realty-atlas` Compose project.

**Tech Stack:** FastAPI + uvicorn, psycopg 3, pyotp, argon2-cffi; Next.js 15 + TypeScript + MapLibre GL; Caddy 2; Playwright for end-to-end tests.

**Spec:** `docs/platform/2026-11-24-realty-atlas-platform-design.md` (§9, §9a, §11a/b, §13, §14/14a, §15b, §16c, §16e, §16f) and `prototype/UI_REQUIREMENTS.md`.

**Out of scope (Plan 3):** ads serving, Ads Manager, leads/OTP, visitor accounts, alerts, shortlist. Ad slots render as reserved, labelled house placeholders ("Advertise here") so the layout and speed are tested now.

## Global Constraints
- Host ucrscraper, `/opt/realty-atlas`; never touch `/opt/ucr-lead-engine`. RAM budget: db 1g, api 256m, admin 256m, web 512m, caddy 64m (total ≤ 2.1 GB).
- No public ports until Nash names the domain (open question). Until then Caddy binds `127.0.0.1:8088` and review goes over an SSH tunnel.
- The public API reads **only** the `published` schema as role `atlas_public` (Plan 1 grants). A test proves it cannot read `public.*` raw tables or `pii.*`.
- Every displayed number comes from Plan 1 outputs:
  - prices only from `blend_area()` tiers, so at 0% coverage every locality shows **"Tracking this area"**;
  - indices with base, period and `provisional`;
  - GujRERA counts labelled "list a future declared completion date".
  - No sample or prototype numbers ship.
- Provenance: sources stay unnamed publicly (decision 3), but every number has an as-of date, a measure label and a unit. Licence attribution appears on the Data credits page: OSM is always visible on maps, and GODL credits are added if used.
- **Freshness:** "Updated" uses `report.freshest_observed()`. `acquired_only` data never powers it.
- **SEO:**
  - server-rendered HTML with real numbers;
  - `noindex,follow` until the §16a gate passes per page (at 0% coverage every locality page is noindex);
  - JSON-LD (Place, BreadcrumbList, Dataset) and a truthful `lastmod`;
  - no FAQPage, `llms.txt` or Google ping (§14a).
- Accessibility (§11a): keyboard, Esc, a text alternative for maps, and no colour-only meaning. Tile URL is config, with a failed-tile fallback.
- No deploys or restarts 14:00–23:00 UTC (Lead Engine agent hours).
- One green-light command per package: `make check` in `platform/` (ruff + pytest) and `npm run check` in `web/` (tsc + eslint + vitest + Playwright).

## Review Focus
1. **0% coverage:** every price surface shows "Tracking this area", never a blank, a 0 or a sample. Tested in Tasks 3 and 6.
2. **A locality page for a name not in the gazetteer** (for example `/gujarat/ahmedabad/nowhere`) returns 404, never a fabricated page. Task 6.
3. **The provisional RBI quarter** keeps its marker in the API JSON, the SSR HTML and the chart (short tick + caption). Tasks 3 and 6.
4. **An admin session cannot read a contact without a reason**, and the access log names that admin's DB role. Task 8.
5. **Tiles blocked:** the map shows "Map unavailable" and the locality list still works. Task 6 (Playwright with tiles blocked).

---

### Task 1: Published views (the only API surface)
**Files:** `platform/migrations/0009_published_views.sql`, `platform/tests/test_published.py`
**Produces** these views in `published`:
- `published.city_index(city, state, measure, base, period, provisional, value, yoy_pct, as_of)`;
- `published.locality_card(city, slug, name, tier, low, high, figure, families_used, projects_future_completion, rera_as_of, price_as_of, date_basis)`, materialised and refreshed by a job;
- `published.district_pipeline(state, district, projects_total, future_completion)`;
- `published.project_public(entity_id, name, ptype, district, taluka, start_date, completion_date, cost_low, cost_high, bounds_swapped, price_quality)`.
None of them has a contact field.

**Tests:**
- As `atlas_public`, every view is readable, and `SELECT 1 FROM public.entity` and `SELECT 1 FROM pii.contact` both fail.
- `locality_card` for Bopal has tier `coming_soon` and NULL low/high/figure today.
- `city_index` for RBI Ahmedabad's latest period has `provisional = true`.

### Task 2: Refresh job
**Files:** `platform/src/atlas_platform/publish.py`, `tests/test_publish.py`, CLI `atlas-platform publish`.
**Produces** `publish(conn) -> PublishReport(cards, changed_pages: list[str])`. It recomputes `locality_card` from `blend_area()` and `coverage()`, and records the page paths whose numbers changed, which drive the sitemap `lastmod` and IndexNow.

**Tests:**
- Running twice gives `changed_pages == []` the second time.
- Changing one Bopal observation changes only `/gujarat/ahmedabad/bopal`.
- `acquired_only` data does not set the page's "updated" date.

### Task 3: Public read API (FastAPI)
**Files:** `platform/src/atlas_platform/api/{app,routes,schemas}.py`, `tests/test_api.py`.
**Endpoints** (shapes from UI_REQUIREMENTS.md, read-only):
- `GET /api/v1/india/cities?measure=`, `/india/summary`, `/india/coverage`;
- `/states/gujarat/districts`, `/states/gujarat/cities`;
- `/cities/ahmedabad/localities?sort=&q=`, `/localities/{slug}`;
- `/projects/{id}`, `/compare?areas=` (max 3), `/search?q=`, `/budget-lens?budget_inr=&type=&areas=`.

**Rules:**
- Each number object is `{value|low,high|null, tier, unit, measure, as_of, provisional?}`.
- The Budget lens uses only `range`/`figure` tiers. At today's coverage it returns `{"status": "tracking"}` for every area.

**Tests:**
- Bopal returns tier `coming_soon` with low/high null.
- `/localities/nowhere` returns 404.
- `/compare` with 4 areas returns 422.
- The Budget lens never returns a size when the tier is `coming_soon`.
- The RBI latest point carries `provisional: true`.
- An auction-reserve row never affects any response (fixture).

### Task 4: Admin auth and per-admin DB roles
**Files:** `platform/src/atlas_platform/admin/{auth,app}.py`, `migrations/0010_admin_users.sql`, `tests/test_admin_auth.py`, CLI `atlas-platform admin-create <name>`.

**Design:**
- `admin_user(name, pw_hash argon2, totp_secret_enc, db_role, active)`.
- Login = password + TOTP, issuing a session cookie (HttpOnly, Secure, SameSite=Strict, 8 h).
- Each request opens a pooled connection **as that admin's DB login role**. The role's password lives in `.env` as `ADMIN_DB_PW_<NAME>` and is never logged.
- `admin-create` creates the DB role (member of `atlas_admin`), prints the TOTP provisioning URI once, and never prints the password.

**Tests:**
- A wrong password, or a TOTP more than ±1 step off, gives 401.
- Logging in as alice then calling `pii.read_contact` logs `admin_alice`.
- An empty reason returns 400.
- There is a rate limit of 5 failed logins per 15 min per IP and per user.
- CSRF: a POST without the header token returns 403.

### Task 5: Admin portal screens
**Files:** `platform/src/atlas_platform/admin/routes.py`, server-rendered Jinja templates in `admin/templates/` (no SPA), `tests/test_admin_routes.py`.

**Screens:**
- import upload → mapping (saved per source) → guard report (§16e groups, CSV download per group) → Commit / Rollback;
- `locality_review` queue (assign to locality / new alias / reject);
- import ledger (stage, hash, outcome, date_basis);
- source registry (on/off switch);
- the expansion view (§16g);
- coverage report.

The upload limit shown is **20 MB / 60k rows** (measured).

**Tests:**
- Uploading the Drive fixture shows the same counts as the CLI.
- An oversize file shows the ledgered rejection.
- Rollback is one click.
- Assigning a review alias then re-matching attaches the entities.
- The source switch off removes that source from `blend_inputs` AND immediately runs or queues `publish()`. The screen shows "Public pages refresh: pending/done at HH:MM". Test: after switch-off + refresh, the public API no longer reflects that source (Codex 2026-11-25).

### Task 6: Next.js public site from the prototype
**Files:** `web/` (`app/[[...path]]` route segments for India / state / city / locality / project, `components/` ported from `prototype/*.js`, `lib/api.ts`), `web/tests/e2e/*.spec.ts`.

**Rules:**
- Server-render every level page from the API.
- Visual order and copy rules from §11a/b and the prototype fixes: short provisional tick, "list a future declared completion date", no locality double count, stacked project cards ≤ 600px, jump nav.
- Five reserved house-ad slots with fixed sizes.
- MapLibre with `NEXT_PUBLIC_TILE_URL` and the "Map unavailable" fallback.

**Tests (Playwright, 320/360/768/1440, light and dark):**
- Bopal SSR HTML contains "Tracking this area" and no "₹" price figure.
- There is no horizontal scroll.
- Tiles blocked → the list is still usable.
- The breadcrumb contains no literal `${`.
- Keyboard: the ad card opens with Enter and closes with Esc.
- The Impeccable detector reports 0 P0/P1.

Run the UI skill chain: ui-ux-pro-max (direction is already set by the prototype; polish only) → unslop polish mode → impeccable.

### Task 7: SEO layer
**Files:** `web/app/sitemap.ts`, `web/app/robots.ts`, `web/lib/seo.ts`, tests.

**Rules:**
- A sitemap per level, `lastmod` from `PublishReport.changed_pages` history.
- **Locality pages are `noindex,follow` while their city's §16b.5 gate fails** (Ahmedabad is at 0%), regardless of how many sections they have (Codex 2026-11-25). Once the city gate passes, a locality is indexable when its headline tier is at least `range`. India, Gujarat and Ahmedabad pages are judged on their own real data (RBI/NHB/GujRERA) and can be indexable now.
- JSON-LD Place, BreadcrumbList and Dataset; an IndexNow ping on change.

**Tests:**
- Bopal has `noindex` even with ≥ 3 real sections (RBI trend, GujRERA counts, projects) while the Ahmedabad gate fails, and turns indexable in a fixture where the gate passes and Bopal is at `range`.
- Bopal has `noindex`.
- The India page is indexable with valid JSON-LD.
- The sitemap excludes noindex pages.
- `lastmod` is unchanged when publish reports no change.

### Task 8: Compose, Caddy, health and canary
**Files:** `platform/docker-compose.yml` (api, admin, web, caddy services with mem limits), `deploy/Caddyfile`, `deploy/canary.sh`.

**Rules:**
- Caddy binds `127.0.0.1:8088` until the domain is decided.
- `/healthz` on each service.
- Security headers (CSP without third-party scripts, HSTS once a domain exists).
- `admin` is reachable only via `/admin` from an allow-listed IP, and also needs login.
- Caddy mirrors the admin service's two body tiers with `request_body { max_size }`: 21 MB for `/admin/imports`, 64 KB for every other POST. The admin app enforces the same tiers by counting streamed bytes (`admin/limits.py`), so Caddy is a second layer, not the only one.
- Uvicorn runs with `--proxy-headers --forwarded-allow-ips=<caddy>` so the login rate limit sees the real client IP, not Caddy's.

**Verification:**
- `deploy/canary.sh` checks all services healthy, the Bopal page 200 with "Tracking this area", and the API JSON shape.
- Then run `Skill('canary')` and `Skill('security-audit')` (guidance) on `admin/` (auth, PII paths) before calling it done.

---
## Public-launch gate (Codex 2026-11-25; spec §16b.5 Phase 2)
Plan 2 delivers a **private preview only** (Caddy on `127.0.0.1:8088`, reviewed over an SSH tunnel). Public routing stays disabled until ALL of these hold, or Nash approves a scope change in writing:
1. Real Sponsored placements from **5–10 hand-onboarded pilot advertisers** (Plan 3), with RERA/agent numbers verified.
2. A lead form with **advertiser-named consent**, OTP verification, and a verified delivery to the advertiser (email + CRM).
3. Viewable-impression and funnel measurement live (§12a).

House placeholders ("Advertise here") never count toward this gate and are never styled or labelled as paid ads.
**Test (Task 8):** with `PUBLIC_LAUNCH=false` (the default), Caddy serves no public hostname and `/` on any non-loopback interface is refused. Flipping it needs all three gate checks to report OK in `deploy/launch_check.sh`.

## Open for Nash (blocks only public exposure, not building)
1. **Domain name** for Realty Atlas (and whether Cloudflare fronts it, which is recommended for India latency).
2. **Admin access:** which IPs or a VPN for `/admin`.

## DONE 2026-11-25 (web, cbbb180..d22a2b4): shareable comparison (Codex 2026-11-25)
- Compare tray state goes into the URL (`?compare=bopal,shela,south-bopal`, validated against known slugs, max 3, invalid ones dropped).
- A "Copy comparison link" action; selections restore on reload.
- Per row: GujRERA source and as-of next to the project count, labelled "projects, not units"; missing prices stay visibly "Tracking".
- Test: the URL round-trips, invalid slugs are dropped, and no-data labels are preserved.

## DONE 2026-11-25 (web, cbbb180): first-screen priority (Codex visual review of qa-shots/final; shots in web/qa-shots/final2)
On 360 and 375 px, the asking-price status (Bopal's "Tracking this area") and the jump links fall below the fold.
- Order: claim, then **price/status row**, then page actions and jump links (inside the first screen), then the two chips.
- The chips become compact: one short source/date line each, with full source detail in a disclosure. The claim must not repeat chip 1.
- The caveat stays readable below the chips.
- Recheck screenshots at 360 and 375 px and run the full Lighthouse gate again (mobile ≥ 95).
- `Hero.tsx` takes an `actions` slot; the locality page passes its jump nav into it.
