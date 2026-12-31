# Console parity: old admin + portal -> console (Nash 2026-12-07: "rebuild, retire the older one, do not lose features")

Rule: nothing is retired until every row below is `done` AND browser-QA'd signed in. New pages keep every old capability and add to it (links, filters, audit).
Pattern for every admin write: SQL function `members.admin_*` (SECURITY DEFINER, `members._admin(hash)` step-up check, `members._admin_log` row) -> route in the API (same-origin, rate limit, JSON) -> page under `web/app/account/(console)/admin/...`.

## Old admin (`/admin/*`) -> console `/account/admin/*`
| Old route | Console target | Slice | Status |
|---|---|---|---|
| GET /admin/ (home stats) | /account/admin | - | done |
| GET/POST /admin/login, session, whoami, logout | members sign-in + step-up | - | done |
| sources/{id}/mapping GET+POST | /account/admin/mapping | - | done |
| GET /ledger | /account/admin/ledger | A | built |
| GET /sources | /account/admin/sources | A | built |
| GET /expansion | /account/admin/expansion | A | built |
| GET /coverage | /account/admin/coverage | A | built |
| GET /performance | /account/admin/performance | A | built |
| GET /review | /account/admin/review | A | built |
| GET /imports/{id} (report), groups/{g}.csv | /account/admin/imports/[id] | A | built |
| POST /review/resolve | review page action | B | built |
| POST /sources/{id}/enabled (+ suppress_for_source) | sources page action | B | built |
| POST /refresh | sources page action | B | built |
| GET /imports/new, POST /imports | /account/admin/imports/new | B | built |
| POST /imports/{id}/commit, /rollback | import report actions | B | built |
| POST /contacts/{id}/reveal | review/import action | B | built |
| Pilot: bookings, funnels, launch gate (read) | /account/admin/pilot | - | done |
| Pilot: approvals, bookings writes, creatives review, advertisers | /account/admin/pilot/* | B | built |

## Old portal (`/advertiser/*`) -> console `/account/ads/*`
| Old route | Console target | Slice | Status |
|---|---|---|---|
| leads list + update | /account/ads | - | done |
| creatives list | /account/ads | - | done |
| GET /, /funnel | /account/ads/funnel | C | built |
| leads.csv | /account/ads/leads.csv | C | built |
| login/logout/setup | members sign-in; invited setup | C | built; decision: invite-only members, the setup TOTP QR screen is not ported |
| creatives new/edit/preview/save/submit + builder.js + upload | /account/ads/creatives/* | C | built |

## Retirement gate (all must hold)
1. Every row `done`, each with a test that fails when the access check is removed.
2. Signed-in browser QA of every console page at 1280 and 390.
3. Backup current; rollback revision recorded; canary after.
4. Then `deploy/retire-old-services/` step 5; per-admin DB roles revoked only after a week of `members.admin_write_log`.

## QA log (signed-in, growthatlas.in, release dcafe7c, 2026-12-08)
- Desktop (1375 px), admin: ledger, sources, review, expansion, coverage, performance, new import, account overview all render and read data (200). A listing-site name (`square_yards`) leaked in ledger/sources/expansion; fixed (separated spellings now masked) and re-checked clean on all six read routes.
- Writes exercised: public refresh (200, audit row written), source switch on/off (works; the public refresh it triggers takes about a minute, so the page should show progress). `gujrera_detail` restored to its original off state.
- Contact reveal has no screen (API only), as in the old admin.
- Import upload exercised live (release 8a72e6f): refusals correct (wrong extension, HTML, empty, wrong content type, bad source, future date: 415/400); a 1-row QA file staged for Source A (batch a2b91a95, left staged, never committed), report page, ledger row (operator member:2) and audit row all correct, no listing-site name in any reply.
- Two bugs found and fixed by this QA: (1) upload and mapping rejected the Source labels the page shows (a space failed the id check); (2) the mapping reply and the write log showed the real source id. Both now covered by tests.
- Admin step-up expires after 30 minutes; the console shows the code prompt again (expected).
- Commit and rollback exercised live on the QA batch: commit 200 (1 entity), repeat commit 409, rollback 200 (0 entities left, ledger `rolled_back`), repeat rollback 409, three audit rows.
- Review resolve live: bad action 422, assign without city 400, assign to a missing locality 400, reject 200 (repeat 200, idempotent), two audit rows; the QA reject row was then deleted. Assign success path left to unit tests (it suppresses a real locality and refreshes public pages).
- Pilot and contact routes live, refusals only: bad email 400, bad kind 422, unknown creative 409 (approve, reject, verify), empty booking 422, unknown contact 404. No advertiser, creative, booking or contact was created.
- 390 px (media rules rewritten to a 390 px width in the signed-in tab): Sources and Locality review fit with no page overflow; the nav becomes a scrolling bar, tables scroll in their own region. P2: small tap targets (7 controls under 36 px on Sources, about 200 on Locality review, the per-row buttons). Other pages not re-measured at 390.
- qa-browser probe (headless, signed out) at 375 and 1440 on /, /gujarat, /gujarat/ahmedabad, /account, /account/admin/sources, /account/ads/creatives: all 200, no console errors, no failed requests, one uncaught page error on Ahmedabad at 375 that did not reproduce on a rerun.
- Still open: advertiser pages (needs an invited advertiser sign-in), and not exercised on live data: assign success, pilot approve/book/onboard success, contact reveal success (unit tests only; avoids creating real advertisers or emailing anyone).
- (older line) Not yet exercised live: review resolve, pilot writes (unit tests with mutation checks cover them), and every advertiser page (needs an invited advertiser sign-in).
- 390 px: could not render in this Chrome (window will not shrink, framing is blocked by design). Verified by code only: the sidebar becomes a scrolling bar under 900 px and every table sits in a scroll region.
- Slow first paint (6-16 s) seen in this Chrome on public pages too (extension and CPU), so not attributed to the console.
- Retirement gate is NOT met: advertiser QA, remaining writes and a mobile check are open.
