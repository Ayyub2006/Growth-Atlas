# Realty Atlas Plan 3: Pilot Ads, Leads, Advertiser CRM, Visitor Alerts

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use `- [ ]`.

**Goal:** Meet the public-launch gate (Plan 2):
- real Sponsored placements from 5–10 hand-onboarded pilot advertisers;
- OTP-verified leads with advertiser-named consent, delivered by email plus a CRM;
- viewable-impression and funnel measurement;
- free visitor accounts with minimal weekly teaser alerts.
Self-serve booking and payments come AFTER the pilot (spec §12a).

**Architecture:** Python (FastAPI) services in `platform/src/atlas_platform/{ads,leads,accounts}/`. Public endpoints sit on the API service; advertiser and admin screens use the admin service's auth pattern (separate advertiser role). The web renders ads server-side in the 5 reserved slots. There are no third-party ad scripts.

**Tech:** FastAPI, psycopg pool, argon2, pyotp (advertiser 2FA optional), an SMS OTP provider (choice open; Indian DLT registration is required), an email provider (choice open), Jinja admin/advertiser templates, Next.js slot components.

**Spec:** §11, §11a, §12, §12a, §13, §16b.6, §16c and DATA_CONTRACT.md. The Budget-lens and coverage rules are unchanged.

## Global Constraints
- **Consent (DPDP 2023):** the lead form names the advertiser, has an unticked consent box and a notice link, and records consent text + version + time. Every lead can be withdrawn or erased (30-day deadline), with a non-PII receipt (same pattern as the vault).
- **Lead PII:** visitor name/phone/email are stored ONLY in a `leads` schema with the vault's protections (pgcrypto, per-reader audited function, no public grant). Advertisers see only their own leads.
- **Advertiser compliance:** project ads require the project's RERA number and QR, checked against our GujRERA import (`gujrera` entity reg_no). Broker ads require a RERA agent number. Unverifiable means the ad is not served.
- **Viewability:** an impression counts when 50% of the tile is visible for at least 1 s (IntersectionObserver beacon). Bot user agents and duplicate beacons (same session, slot, ad, minute) are dropped.
- **No sold estimate before data:** "New page: estimate unavailable" until 4 weeks of measured viewable impressions (§12a).
- **The ad never shifts layout:** slots stay reserved; served HTML stays inside the size; no CLS regression. The PageSpeed gates from Plan 2 still apply with ads present.
- **Messaging:** OTP by SMS (DLT template) and lead delivery by email. Nothing is sent from crawled contacts.
- **Same Lead Engine hours rule** (no deploys 14:00–23:00 UTC); private preview until the launch gate passes.

## Review Focus
1. **Lead form submitted without OTP verification** → rejected; nothing is delivered to the advertiser.
2. **Advertiser A tries to read advertiser B's lead** → 403 and an audit entry.
3. **A project ad whose RERA number is not in our GujRERA data** → the ad is refused at approval and never served.
4. **The impression beacon fired 10 times in a minute by one session** → counted once.
5. **The ad server is down** → slots render the house placeholder; page LCP and CLS are unaffected.

---

### Task 1: Ads data model
Migrations: `advertiser`, `advertiser_user`, `ad` (slot type, creative fields, RERA/agent number, verification status), `placement` (page, slot, date range), `ad_event` (impression/open/form_start/lead; partitioned by month), and `ad_approval_log`.
**Tests:** a placement never overlaps the same page and slot; an ad cannot go live without approval and verification; `ad_event` rejects unknown event types.

### Task 2: Serving
`GET /api/v1/pages/{path}/ads`: the 5 slots for that page, from approved placements whose dates include today, with rotation by share of time. Empty slots return the house placeholder. Served from a 60 s cache.
**Tests:** an expired placement is not served; two advertisers on one slot rotate; the response is cacheable; ad-server failure gives placeholders (web test asserts no layout shift).

### Task 3: Measurement beacons
`POST /api/v1/ads/events` with viewability rules, dedupe and bot filtering; a daily rollup table per page × slot × ad.
**Tests:** 10 beacons from one session in a minute count once; a bot user agent is dropped; the funnel rollup matches the raw events.

### Task 4: Leads with OTP and consent
- `POST /api/v1/leads/otp` (rate-limited per phone and IP; DLT template).
- `POST /api/v1/leads` (requires a verified OTP token and the consent payload).
- Storage in the `leads` schema (encrypted), then email delivery to the advertiser with a retry queue and an outbox table.
**Tests:**
- no OTP → 400;
- an OTP replay → 400;
- consent missing → 400;
- a delivered lead has an outbox row in state `sent`;
- a failed email retries with backoff and alerts after N attempts;
- erasure removes the ciphertext and keeps a receipt.

### Task 5: Advertiser portal (pilot)
Login (password, optional TOTP); "my placements" with the funnel (viewable impressions → opens → form starts → verified leads); the lead CRM (status new/contacted/site visit/won/lost, notes, follow-up, CSV export); a weekly performance email.
**Tests:** tenant isolation (A cannot see B); the CSV contains only own leads; status changes are audited.

### Task 6: Admin pilot tools
Onboard an advertiser (manual, for the pilot), approve ads after the RERA/agent check, create placements, view all funnels, see the launch-gate checklist status.
**Tests:** approval blocked without verification; the launch-gate checklist reads live data (pilot advertisers ≥ 5 with ≥ 1 approved live ad, ≥ 1 verified lead delivered, measurement active).

### Task 7: Visitor accounts and alerts
Email magic-link login (no password); up to 3 saved areas; one weekly teaser email per area with headlines only and no numbers (§10). Unsubscribe in one click; double opt-in.
**Tests:** a 4th saved area is refused; an email contains no price numbers; unsubscribe works without login.

### Task 8: Launch gate wiring
`deploy/launch_check.sh` reads Task 6's checklist plus GEO_SOURCES.md (no "UNKNOWN") plus the Lighthouse gate (`latest.json` complete + pass). `PUBLIC_LAUNCH=true` is allowed only when all pass AND Nash approves the domain.

## Open for Nash (blocks Tasks 4 and 7 sending, not building)
1. **SMS OTP provider** (needs Indian DLT entity + template registration; the selling entity question is still open).
2. **Email provider** and the sending domain.
3. **Pilot advertisers:** who are the first 5–10 (builders or brokers you know)?
4. **Domain name** (from Plan 2).

---

## Ad engine v1: AdSense-grade capabilities, first-party (Nash 2026-11-25)
Nash: "Ad engine with advanced features like Google AdSense flexibility and strength, with best practices frontend and backend." This is a first-party, direct-sold engine: no third-party ad scripts and no cross-site tracking (speed, privacy, the CSP stays `'self'`).

| Capability | Behaviour | Task |
|---|---|---|
| **Responsive creatives** | One creative renders in any slot (strip, feature, band, card) through slot-specific layouts; text and image+text formats; per-slot previews in the Ads Manager | A1 |
| **Contextual targeting** | Page hierarchy (state, city, locality, project page), property type of the page section, device class (mobile/desktop), day-part. No personal targeting | A2 |
| **Delivery engine** | Priority tiers (sponsorship > standard > house); weighted rotation by share of voice; **frequency cap** per session per ad (default 6 per day); **even pacing** across the booking's flight; impression caps per booking | A2 |
| **Competitive separation** | An advertiser can't appear twice on one page view; optional category exclusion (for example two competing builders in adjacent slots) | A2 |
| **Brand safety and policy** | Creative policy checks (length, banned claims such as "guaranteed returns", RERA/agent number required for project or broker ads), manual approval, kill switch per ad, advertiser and placement, with an audit log | A3 |
| **Pricing models (schema-ready)** | Flat per week (pilot), CPM, CPC and CPL fields in the booking model; only flat is enabled for the pilot; others behind a flag after pilot evidence (§12a) | A4 |
| **Optimisation** | Creative A/B within a booking, then CTR- or lead-weighted rotation, which activates only once each arm has at least 1,000 viewable impressions (no premature optimisation) | A5 |
| **Measurement** | Viewability at 50% for 1 s via server-signed tokens; invalid-traffic filtering (bots, token replay, burst rate, data-centre UA list); funnel (viewable impression → open → form start → verified lead); daily rollups; CSV export | done + A6 |
| **Reporting** | Advertiser dashboard: per placement and per creative, viewable impressions, CTR, leads, cost per lead (flat ÷ leads), pacing vs plan; admin sees all | A6 |
| **Frontend best practice** | Server-rendered slots (no client fetch for the first paint); reserved sizes (CLS 0); `rel="sponsored noopener"`; visible "Sponsored" label; keyboard-operable cards; no autoplay or motion; lazy images; respects `prefers-reduced-motion` and Save-Data (text format preferred) | A7 |
| **Ops** | Partition maintenance and daily rollup on a scheduled job inside the Compose project (no host cron); alert on rollup failure | A8 |

**Tests per task (minimum):**
- the frequency cap holds across 10 page views;
- the same advertiser never appears twice on one view;
- pacing: half the flight gives roughly half the impressions (±15%);
- a "guaranteed returns" creative is rejected;
- the A/B weighting stays equal until each arm has ≥ 1,000;
- Save-Data selects the text format;
- CLS stays 0 with ads present (Lighthouse gate).

**Model shape (Codex, after Google Ad Manager's line-item model):**
- campaign → line item (targeting incl. page/geo, exclusions, frequency cap, goal + pacing, rotation, priority, flight) → creative and placement;
- every serve decision logs a **delivery reason code** (served / not_eligible:targeting / capped / paced / excluded / killed / fallback_house);
- overrides are audited.

**Reported separately:** eligible, served, measurable, viewable, open, form start, verified lead.

**Never** show a forecast before 4 weeks of real viewable data.

**Extra tests:**
- the cap boundary (exactly N, then capped);
- rotation fairness (χ² over 10k simulated serves);
- under-delivery flagged when pacing is more than 20% behind;
- house fallback;
- visitor opt-out (a DNT or Sec-GPC header disables cap cookies while serving still works).

## Task 7b: Visitor phone, location and interest signals for ad matching (Nash 2026-11-25)
Nash: collect phone numbers and login geolocation so visitors can be matched to the right ads. **Changes the earlier "no personal targeting" rule (Plan 3 A2) for consenting, signed-in visitors only.** Anonymous visitors stay contextual-only.

**Legal frame (DPDP Act 2023 + CCPA dark-pattern guidelines):** notice before collection; separate, unticked, specific consents; purpose limitation; easy withdrawal; erasure; no bundling of consent with login. "Smart" means *frictionless and useful*, never covert.

1. **Phone (optional):** after email login, a "Get property alerts on WhatsApp/SMS" card with the phone number, OTP-verified (same OTP service as leads, which needs Nash's SMS provider). Consents, each separately:
   - (a) alerts;
   - (b) "Share my interest with relevant advertisers in my saved areas".
   The phone is stored in the encrypted accounts store, as for email.
2. **Location:**
   - **Coarse (default, no prompt):** the city and state derived from the login IP with a local GeoIP database (DB-IP Lite, CC BY 4.0, self-hosted, monthly refresh). Store the city/state only; the raw IP is kept no more than 30 days, for security only.
   - **Precise (opt-in):** a "Show what's near me" button that calls the browser geolocation API only on that click. Store it rounded to locality level (about 1 km), with the visitor able to clear it.
   - Disclosed in the notice and on a "Your data" page.
3. **Interest profile (signed-in, consented):** saved areas, viewed localities and projects, property types and budget-lens ranges used, kept as a decaying score per area and type (90-day half-life). It is visible to the visitor and resettable.
4. **Ad matching:** the A2 delivery engine gets an optional `audience` signal (visitor's areas, types, coarse city), used only when the visitor gave consent (b). Advertisers can target "visitors interested in Bopal flats" but **never receive the identity**. Identity reaches an advertiser only via a lead the visitor submits themselves (Task 4).
5. **Consent ledger:** every consent and withdrawal is versioned and timestamped. Withdrawal stops use within one request cycle. Erasure deletes phone, location and profile, leaving a receipt.
6. **Speed:** no geolocation prompt on page load (the PageSpeed Best Practices audit penalises it, and so does user trust). The GeoIP lookup happens server-side at login only.

**Tests:**
- no phone or precise location is stored without its consent;
- consent (b) off means the audience signal is ignored in delivery;
- withdrawal takes effect on the next request;
- erasure deletes everything and leaves a receipt;
- the geolocation API is never called without a click (Playwright);
- the advertiser reporting API never exposes visitor identifiers.

## Task 7c: Advanced first-party visitor analytics (Nash 2026-11-25)
Nash: an advanced visitor-tracking and data-collection system. It is built **first-party and self-hosted** (no Google Analytics or third-party tags), which keeps PageSpeed and privacy intact and keeps the data ours.

**Collector:**
- a < 1 KB script, loaded after interaction or idle, sending events via `navigator.sendBeacon` to `POST /api/v1/t` (same origin, `no-store`);
- the server enriches each event with device class, browser family, OS, referrer domain, UTM tags, coarse city/state (GeoIP server-side) and bot classification;
- the raw IP is never stored.

**Identity tiers:**
- **Anonymous, no consent given:** aggregate-only counting with a daily-rotating HMAC(salt, IP + UA + site), as Plausible does. It counts unique visitors per DAY only and can't recognise repeat visitors across days. Weekly and monthly repeat-visit tracking needs the consented persistent id (addendum below). Reconciled with the addendum (Codex 2026-11-25).
- **Signed-in + consented (Task 7b):** events link to the account for the interest profile, with withdrawal honoured on the next request.

**Events:**
- page_view, engaged_time (visible-time pings), scroll_depth (25/50/75/100);
- search (query text with phone numbers, emails and street addresses REDACTED before storage; results count), map_open, locality_select, compare_add;
- budget_lens_use (type and budget band, not the exact amount), why_status_open, project_open;
- ad events (already in Plan 3), lead_form_start/submit, save_area, alert_signup;
- outbound clicks, 404s, JS errors (sampled), Web Vitals RUM (LCP/CLS/INP per page).

**Storage:** monthly partitioned `analytics.event` in Postgres, with hourly and daily rollups and 13-month retention for raw events (rollups kept). It moves to ClickHouse only if volume needs it (ceiling noted).

**Admin "Audience" dashboard:**
- traffic by page, area, source and device;
- top searches with zero-result queries (a content-gap signal);
- funnels (visit → area → project → lead);
- cohorts and retention (return visits);
- demand heat by locality (the "Realty Atlas interest index", spec §9);
- real-user Web Vitals per page.

This data also drives ad page tiers (Plan 4), inventory forecasts (after 4 weeks), and the demand signal on locality pages.

**Respect:** DNT/GPC set gives anonymous aggregate counting only, with no linkage. The "Your data" page shows a signed-in user's events and lets them delete them.

**Tests:**
- no raw IP persists;
- the anonymous id changes daily;
- a DNT visitor is never linked to an account;
- the script adds < 1 KB and doesn't affect LCP (Lighthouse gate);
- bot traffic is excluded from rollups;
- the zero-result search report is correct.

### Task 7c addendum: deeper tracking with durable consent, within the law (Nash 2026-11-25)
Nash's instruction:
- track anonymous visitors in depth (IP geolocation, visit frequency per day, week and month) for targeting;
- registered profiles carry phone + email;
- **admin-only** access (advertisers see only opted-in leads);
- consent captured once via a cookie tab and the T&C, with minimal friction, kept for as long as the law allows.

**What the DPDP Act 2023 permits, and therefore what we build:**
- **One compact consent bar on the first visit** (bottom strip, not a modal; it doesn't block reading or hurt LCP or CLS) with **Accept · Reject · Manage** side by side and equal visual weight. The "No" choice is never hidden (CCPA Dark Patterns Guidelines 2023, Codex 2026-11-25). Nothing is pre-ticked.
- **Consent isn't bundled into accepting the T&C:** a separate, specific request, following the DPDP Act §6 standard. Note: MeitY's 13 Nov 2025 notification brings DPDP §§3–17 into force in May 2027, so we adopt this now as policy ahead of enforcement. The T&C and Privacy Notice *describe* the tracking; the bar *collects* consent. Both link to each other.
- **Consent remembered 12 months as a PRODUCT POLICY** (not a statutory maximum), re-asked only then or when the notice materially changes. No nagging, and withdrawal is one click in the footer ("Privacy choices").
- **With consent:**
  - a persistent first-party visitor id (cookie, 13 months);
  - visits per day, week and month;
  - coarse geolocation from the IP (city/state; GeoIP server-side);
  - device and browser, referrer/UTM;
  - areas and projects viewed, searches;
  - an interest profile used for ad matching.
- **Without consent:** cookieless aggregate counting only, with no visitor-level profile.
- **Registered accounts:** email + phone both required at sign-up (phone OTP-verified; it needs the SMS provider). Using them for **marketing or ad matching** is a separate opt-in.
- **Retention (no "forever": DPDP requires erasure once the purpose ends or consent is withdrawn):**
  - raw IP: 30 days, security only;
  - visitor events: 13 months;
  - interest profile: rolling 13 months;
  - accounts: kept until deletion or **3 years of inactivity** (a reminder email before purge);
  - aggregated, non-personal statistics are kept indefinitely.
- **Access:** visitor-level data, phone and email are admin-only through audited reads (vault pattern). Advertisers get aggregates and their own opted-in leads only.
- **Legal docs:** Terms, Privacy Notice and a Cookie list (names, purposes, durations), written plainly and versioned. A grievance officer and contact email are required by DPDP; Nash to name the person.

**Tests:**
- no persistent id or visitor profile before consent;
- the bar never re-shows within 12 months unless the notice version changes;
- withdrawal deletes the cookie and stops linking on the next request;
- retention jobs purge on schedule;
- an advertiser API call can't reach any visitor-level row;
- the consent bar causes no CLS and is keyboard-accessible.

- **Extra tests (Codex):** the bar shows Accept, Reject and Manage with equal prominence (Playwright: same element type and size class); a search query "call 98765 43210 near 12 Shanti Nagar" is stored redacted.
