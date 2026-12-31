# Console QA and enterprise-readiness gaps (2026-12-10)

Scope: Growth Atlas admin console `/account/admin/*` and advertiser module `/account/ads/*`, branch `platform/redesign`, built from the working tree (web `next build`, API on uvicorn). Report only: no source file was edited, nothing committed, production never touched (only public `curl` of `/advertiser/setup`, `/advertiser/login`, `/admin/login`).

## 1. What ran, what did not

Ran (local stack: throwaway Postgres database on the existing `atlas-unit-pg` container, one API process, one `next start`, one tiny local reverse proxy that stood in for Caddy, headless Chromium via Playwright, all on localhost; all of it torn down afterwards):

- 76 migrations applied, sources and three gazetteers seeded, 4 test members (admin with TOTP enrolled through the real UI, 2 advertisers bound to 2 broker advertisers, 1 plain member), 4 creatives, placements, 60 ad events, 2 leads.
- Sign-in through the real UI for all four roles. Admin TOTP enrolment and step-up through the real UI.
- Page sweep, every console page, 1280 and 390 wide, light and dark: 16 admin pages + 6 advertiser pages x 2 widths x 2 themes (92 page loads). Console errors, failed requests, HTTP statuses, horizontal overflow, tap targets, unlabeled controls, tables, listing-site names.
- Writes on local data: source switch, public refresh, mapping save, import upload (6 refusal cases + success) / commit / rollback (API and UI), review resolve (assign success, reject, repeat, refusals), contact reveal (refusals only; no contact data exists locally), advertiser onboarding, creative verify / approve / reject, bookings (success, conflict, refusals), advertiser lead update, leads.csv, creative builder save / edit / submit (UI and API), funnel date refusals.
- Refusals: unauthenticated 401, wrong role 403 (member and advertiser against admin routes, admin and member against advertiser routes), cross-origin 403, cross-advertiser 404 (leads, creatives, submit, edit), text/plain body 422, rate limit 429, login lockout 429, TOTP replay refused.
- Timing on throttled 4G with 4x CPU slowdown.

Not done / BLOCKED / NOT CHECKED:

- NOT CHECKED: contact reveal success (no contact rows locally), project-kind advertisers and the QR decode path (broker advertisers only), real image upload for creatives (builder run text-only), email delivery of the invite (no mail transport locally).
- NOT CHECKED: Safari / Firefox, screen reader pass (only role/label/focus probes), production behavior behind Caddy and Cloudflare (a local stand-in proxy was used).
- NOT CHECKED: the old `/admin` and `/advertiser` services side by side (not started; parity judged from their templates and routes in `platform/src/atlas_platform/admin` and `portal`).
- Locality assign "attaches" 0 listings locally because no listings are published here; the audited write and refresh path ran (200).
- No BLOCKED item prevented the sweep itself.

## 2. Findings (ranked)

Evidence quotes are real local responses. Effort: S under half a day, M 1 to 3 days, L more.

| # | Sev | Page / area | Evidence | Suggested fix | Effort |
|---|---|---|---|---|---|
| 1 | P0 | Admin pilot manage `/account/admin/pilot/manage`: creative review | The console has no queue. The form asks for "Creative number" and buttons Mark agent verified / Approve / Reject. The old admin (`admin/templates/pilot_creatives.html`) listed each submitted creative with headline, advertiser, CTA link, RERA number, verification state, policy violations and an inline reason box. The `/account/admin/ads` page shows only counts (`2 draft / 3 approved / 1 submitted`). An admin approves a number typed from memory without seeing the creative. Also the retirement-gate row says "done/built" for creatives review. | Add `GET /admin/pilot/creatives` (queue: submitted first) and a review list with headline, body, image, CTA, RERA, verification and policy flags, per-row verify / approve / reject; keep the typed-number form as a fallback. | M |
| 2 | P0 | Advertiser onboarding: invite link | `POST /admin/pilot/advertisers` returns `invite_url: "/advertiser/setup?token=..."`. The Next app has no `/advertiser` route (local `/advertiser/setup` 404; on production it is served by the old portal service, `curl` of `/advertiser/setup?token=x` is 404 for an invalid token). That link creates an old-portal login, but console advertisers are members bound with the server-only `members.cli_bind_advertiser` (`console_portal.py` docstring: "invite-only ... run on the server"). So the console's "Create and invite" cannot produce a console-capable advertiser, and dies when the old portal is retired. In my run the advertiser had to be bound with SQL. | Replace the link with a console invite: token, `/register?invite=` or `/account/accept-invite`, and bind the member to the advertiser inside a `members.admin_*` function (audited). Until then, do not retire `deploy/retire-old-services` step 5. | M |
| 3 | P1 | Admin pilot bookings | No way to cancel, shorten or release a booking or placement. I created a booking dated 2020-01-06 and it is still listed under Bookings with no control to remove it. Also `POST /admin/pilot/bookings` accepted `start: 2020-01-06` (200, placement 5): past dates are not refused. Page and approved-state checks do work (400 for unknown page, unapproved ad, non-Monday start; 409 conflict). | Refuse start dates before today (IST) in `booking.book`; add `admin_cancel_booking` (audited, reason) and a Cancel button; allow pause/resume of an ad (the only state moves exposed today are submit, approve, reject). | M |
| 4 | P1 | Advertiser dashboards | Funnel is a table of Eligible / Served / Viewable / Opens / Click rate / Form starts / Verified leads for a date range per creative and page. No time series, no per-day trend, no CTR chart, no spend, pacing, remaining days, or comparison to the previous period, no A/B view (the DB has `ads.ab`, tests `test_ads_ab.py`), no CSV of the funnel. "Page forecast per day" says "after 28 days". | Add daily series chart, previous-period delta, per-placement breakdown, funnel CSV; surface A/B results if A/B is live. | M to L |
| 5 | P1 | Advertiser leads | `/account/ads` lead rows show Received, Creative, status, notes, follow-up date only. No name/contact/phone, no search or filter by status or creative, no pagination (API returns newest 500), no bulk status change. leads.csv has `lead_id,received_at,creative,page,status,notes,follow_up`, `page` was empty for my seed lead and there is no contact column. Formula injection is handled (`'=HYPERLINK(...)` is prefixed). | Decide the contact-sharing rule (consent), then add contact fields to rows and CSV; add filter, search, pagination and bulk update. | M |
| 6 | P1 | Admin write errors when the authenticator check lapses | After the 30-minute step-up expires with a page open, clicking Refresh returns 403 and the page shows "That did not work. Check what you entered." (alert role present). The user is not told to confirm a code again; it only appears after a reload ("Enter your authenticator code"). | Map 403 `step_up_required` to "Your authenticator check expired. Reload and enter your code." or open the StepUp panel in place; keep the form data. | S |
| 7 | P2 | Console tables: no search, sort, paging, export | Search or filter exists only on Members (by name or email), Ledger (source), Review (name). None of Sources, Coverage, Expansion, Performance, Activity, Pilot tables, My ads, Creatives has sort/filter. Ledger is "newest 200", Activity is "the last 18 account events" (hard caps, no next page). CSV only for import report groups and leads. | Shared table kit with sort, filter, pagination and CSV export; audit log page with date and actor filter. | M |
| 8 | P2 | Mobile 390: navigation | The sidebar becomes a 2146 px wide scrolling strip of 21 links (measured: Overview at x=16, Dashboard x=370, Activity x=2082) with no group labels, no scroll affordance and no active-page cue visible. The 390 page shows only "Overview My ads Creatives Funnel" and the admin pages are off-screen. No horizontal page overflow anywhere (checked all pages: `scrollWidth <= 390`). | Collapse into a menu button / drawer with the same groups as desktop. | S to M |
| 9 | P2 | Tap targets (WCAG 2.5.8 / ~44 px) | Controls under 36 px: Sources "edit" links 23 px wide (3 on 390), Members role selects 19 px high and "Disable" 32 px, "Sign out" 32 px, consent-banner links 24 px, header "India" 30 px, footer links 19 px. About 12 to 20 per page. Nav links are 44 px (good). | Raise min-height to 40 px on table-row controls and selects; keep 24 px as the hard floor. | S |
| 10 | P2 | Consent banner on the console | The public cookie/consent banner (Accept / Reject / Manage) is shown fixed over every console page, overlaps content (screenshots `shots/admin__account_admin_1280_light.png`, `..._sources_390_light.png`) and `POST /api/v1/t` analytics beacons fire from console pages. | Hide the banner and the page-view beacon on `/account/*`. | S |
| 11 | P2 | Imports: commit has no confirmation, no dry-run summary gate | UI commit runs immediately (no `confirm`), while rollback and source off do prompt (`DIALOG: Roll this import back?`). A committed batch publishes and refreshes public pages synchronously. Source id on the import and mapping forms is a free-text box ("Source id"), not a list of sources with a saved mapping. | Confirm on commit showing row counts; replace the id text input with a select of mapped sources. | S |
| 12 | P2 | Sources with no mapping | In the Sources table `Mapping` shows "none" without a link for 5 of 8 sources, and the Mapping page needs a typed source id and "one line per field" text. A new source cannot be mapped by clicking. | Link "none" to the mapping page prefilled with the source; add a column picker from an uploaded sample header. | S |
| 13 | P2 | Stale copy on My ads | "Creating and editing a creative ... is still in the Advertiser tools." and a button "Open the creative builder" that links to `/account/ads/creatives` (which exists in the console). The builder itself works (save, edit, preview, submit all 200; locked after submit). | Update copy and CTA (`MyAds.tsx` line 67 and 69). | S |
| 14 | P2 | Review queue after rollback | After rolling back batch 84884b7c the unmatched name from that batch (`Zzqx Unknownville`) stayed in `/admin/review` until resolved. | Delete the review rows that came only from a rolled-back batch, or mark them. | S |
| 15 | P3 | Error wording | "This batch cannot be commited now" and "rollbacked now" (`console_admin_write.py` `_batch_action`). 429 shared across all writes: after a burst of 12 resolves, unrelated writes (onboard, verify, approve) got 429 for about a minute; a validation failure also consumes the allowance. | Fix verbs ("committed", "rolled back"); per-route or per-action limits, count only accepted writes. | S |
| 16 | P3 | CSRF / origin | A request with a valid cookie and no `Origin` header is accepted (`admin POST no origin` 200). Browsers always send Origin on cross-site POSTs and JSON content type is enforced (text/plain 422), so exploitability is low. | Require Origin or `Sec-Fetch-Site: same-origin` on writes; keep non-browser use via the CLI. | S |
| 17 | P3 | Admin pilot pages | `/admin/pilot` bookings and funnel tables have no advertiser link-through; "Reason (to reject)" is optional in the form but the server refuses empty (409 "a reason is required"); the form should mark it required. Members table lists advertisers with two badges ("Member", "Advertiser"). | Required attribute, one role badge, link advertiser name to a detail page. | S |
| 18 | P3 | Listing-site names | No portal name (magicbricks, squareyards, 99acres, housing.com, nobroker, commonfloor, makaan, proptiger) in any rendered console page (92 loads) or in 14 admin API responses (all clean; sources show "Source A / Source B"). One internal source id with no portal name is visible: `gujrera_detail` (a regulator register, not a listing site) on Sources and Expansion. Informational; confirm that is acceptable to Nash. | None unless policy says registry ids are also masked. | S |
| 19 | P3 | Admin dashboard data | Dashboard says "No datasets are published yet" and Coverage 0.0% everywhere: expected on an empty local database, not a defect. | n/a | n/a |

Passed (checked, no finding):

- Access control: anonymous to `/login`; member and advertiser see "This area is for admins / advertiser area is for advertiser accounts" and no admin nav; admin routes 401/403 for every other role, writes blocked cross-origin; advertiser A could not read, edit or submit advertiser B's creative or lead (404), positive control worked.
- Step-up: required on every admin route, expires after 30 min, code replay refused ("That code is not right, or it was already used."), 5 wrong codes then 429.
- Login brute force: 5 wrong passwords then 429, the correct password also refused during the lockout.
- Session expiry: deleting the session then saving a lead sends the next reload to `/login`; the in-page save shows no message (see finding 6 pattern).
- Input handling: bad import files (wrong extension, HTML, empty) 415 with plain messages; contact columns refused in mappings; 5000-char note 422; `<script>` headline stored and rendered escaped (no alert fired); `javascript:` link refused by the checklist; 500-char headline refused.
- Audit: every admin write produced one row in the Activity "Admin writes" list with actor and route; advertiser lead updates are in the event log.
- Performance (4G, 4x CPU): TTFB 20 to 31 ms, FCP 544 to 584 ms, LCP 544 ms (coverage 2.1 s because of the table), about 117 KB of JS per page, 350 to 465 ms of long tasks; no page over 2 s to load. Fine.
- Accessibility basics: one `h1` and one `main` on all pages, no unlabeled inputs, no nameless buttons or links, tables have `th` with `scope` and sit in a scroll region, skip link first in tab order, focus outline 3 px, theme toggle works (`data-theme`), dark mode renders (screenshot `shots/dark_ledger.png`). Tables have no `caption`.
- No console errors, no failed requests other than the expected 415 on a deliberately bad upload and aborted Next prefetches on navigation.

## 3. Missing enterprise features (ranked)

1. Creative review queue with full creative preview (blocker for retirement, finding 1).
2. Console-native advertiser invitation and member binding, with email (finding 2).
3. Booking and placement management: cancel, move, pause, extend; ad pause / resume; advertiser suspend (finding 3).
4. Advertiser reporting: daily series, CTR and viewability charts, per-placement breakdown, previous-period compare, A/B results, date presets, CSV and scheduled email report (finding 4).
5. Billing visibility for advertisers: pricing, invoices, payment status, pacing against a purchased booking, renewals. Nothing in the console shows spend, price or invoices (`/account/ads` has no billing section; the DB has `ads` pricing and renewal code in `test_ads_pricing.py`, `test_ads_renewal.py`).
6. Team members and roles per advertiser: today one member is bound to one advertiser; no second user, no viewer role, no invite from the advertiser side.
7. Lead management: contact fields (consented), search, filter, assignment, bulk status, notes history, webhook or email notification on new lead.
8. Notifications: no in-console or email alert for creative approved / rejected / lead received / booking starting / admin step-up needed; rejection reason is only visible on the creative page.
9. Global audit viewer: date and actor filters, export, pagination (Activity shows the latest 18 events), per-entity history.
10. Table kit: sort, filter, pagination, CSV export on every list (finding 7).
11. Bulk actions in admin: multi-select review resolve, bulk source on/off, bulk approve.
12. Admin team management: invite an admin, revoke, per-admin audit, session list and "sign out everywhere" for self. (Password change exists on the Overview page.)
13. API access and webhooks for advertisers (API keys for leads and reports, lead webhook), and read-only API tokens for ops.
14. Session management: session list, device names, idle timeout shown to the user (admin cookie is 8 h, member 30 days, step-up 30 min, none visible in the UI).
15. Mobile admin navigation and 44 px targets (findings 8, 9).
16. In-product help: field help, empty-state guidance, and an "undo" window for imports (rollback exists; commit confirmation missing, finding 11).
17. Data intake from the console: the Data page says "A browser upload screen for deliveries is the next step" (MacPc drops run from the server CLI only).
18. Rate limits per action and visible "try again in N seconds" (the 429 body has `Retry-After: 60` but the UI wording is generic).

## 4. Suggested order of work

1. Findings 1, 2, 3 (P0/P1 for the retirement gate), with tests that fail when the access check is removed.
2. Finding 6 plus the mobile nav (8) and tap-target (9) fixes, which are all small.
3. Advertiser reporting and lead management (4, 5), then billing visibility and notifications (missing features 5, 8).

Retirement gate status after this QA: advertiser pages and admin writes now exercised signed in on a local stack, 390 px checked for all pages; the gate is still NOT met because of findings 1 and 2.

Artifacts: screenshots under `/tmp/claude-0/-root/150c9c65-5832-48fb-b2b6-3eae3df32d58/scratchpad/consoleqa/shots/` (may be cleared by routine cleanup). Probe scripts, credentials, the local database and the local servers were removed; the only file created in the repo is this report (`web/.next` was rebuilt, it is git-ignored).
