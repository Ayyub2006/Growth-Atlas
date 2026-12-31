# Ads public API contract (Plan 3, as shipped in f725d61)

All three endpoints live on the API service under `/api/v1`. None can break a page: every failure
returns house slots or `{"counted": false}` / `{"status": "unavailable"}` with HTTP 200 or 202.

## GET `/pages/{path}/ads`
- Headers: `x-atlas-session` (random per-tab id, 8-64 chars `[A-Za-z0-9_-]`, sessionStorage only; also
  sent under DNT / Sec-GPC), `User-Agent`. Optional `?ptype=` (property type of the page section).
- Response `Cache-Control: no-store`, no ETag. `{"page", "slots": [5 items: strip, feature, band, card1, card2]}`.
- House slot: `{"slot", "kind": "house"}`.
- Sponsored slot: `slot, kind:"sponsored", ad_kind, ad_id, placement_id, advertiser, headline, body, image_url,
  cta_url, rera_project_no, rera_agent_no, rera_qr_asset, creative_format ("text"|"image_text"),
  issued_at, hold_id, view_token`. Images and the QR are same-origin `/ad-assets/<sha256>.<ext>` paths.
- Bots, prefetch (`Purpose` / `Sec-Purpose: prefetch`) and more than 30 requests a minute per IP or
  session get five house slots.

## POST `/ads/events` (202)
Body: `session_id, page, slot, placement_id, issued_at, hold_id, view_token, event, visible_ms, visible_ratio`.
`event` is `impression` (needs `visible_ms >= 1000` and `visible_ratio >= 0.5`), `open` or `form_start`;
`lead_submitted` is rejected (422). Response `{"counted": bool}`. An impression counts only if its hold is
unexpired and unconsumed; `open` needs a counted impression, `form_start` needs a counted open; each counts
once per view.

## POST `/ads/hold/renew`
Call as a slot nears the viewport (about 300 px). Body: `page, slot, placement_id, issued_at, hold_id, view_token`.
- `{"status": "renewed" | "reacquired", "hold_id", "issued_at", "view_token", "expires_in_s": 120}`: use the NEW
  `hold_id` and token for the beacon. At most 3 renewals per chain.
- `{"status": "unavailable"}`: the slot may stay on screen but is not billable (cap exhausted, filtered, limit).
- `{"status": "killed"}`: the ad was stopped; no token.

## Server rules to know
- Hold TTL 2 min, view token TTL 30 min, dedupe per (session, slot, ad, minute).
- Hard `impression_cap` and per-session frequency cap are enforced atomically; the lock order is documented
  in `platform/migrations/0033_ads_serve_holds.sql` and `0034_ads_hold_renewal.sql`.
- Reporting: `atlas_platform.ads.reporting.funnel` reports eligible, served, reserved, measurable, viewable
  (= committed), open, form_start and verified_lead separately; every row is
  `pilot_client_reported_viewability=true`. Flat/CPM/CPC/CPL cost is charged once per line item and allocated
  to the paisa across its placements.
