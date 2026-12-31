# Realty Atlas prototype: backend requirements from the UI

Prototype: `/root/PropertyAtlas/prototype/index.html` (hash routes, no build). Everything tagged Sample in the UI is
illustrative. Real data used: RBI 18-city index, NHB 50-city index, GujRERA export (17,129 projects, 2026-11-24).
Endpoints are proposals; names can change, the fields cannot be dropped.

## Cross-cutting rules the UI depends on
- Every metric carries `{value|range, unit, measure, as_of, source_families[], evidence: "range"|"weak"|"tracking"}`.
  `tracking` means no value at all: the UI never shows a blank or a fake number.
- Measures never mix: `asking_inr_sqft`, `rbi_hpi` (registered), `nhb_residex` (lender valuation), `jantri`, `rera_supply`.
- Each response says `provisional: bool` (RBI latest quarter is provisional).
- Geometry is separate from metrics so unmeasured areas still draw (hatched). A region is coloured only if the API
  returns a `state_metric` for it; the UI does not aggregate city points into a state.
- Attribution list in every map response (OSM ODbL, boundary source). Tile URL is one constant in `app.js` (`TILE_URL`).
- IST timestamps, Indian digit grouping done client side; send raw numbers.
- **Wording rule: every headline number names its field source.** Example: "82 projects list a future declared completion
  date (GujRERA `completion_date`, as of 24 Nov 2026)". A declared completion date is NOT proof of construction: never
  write "under construction" or "being built" from it. Project counts are never "supply units"; units need a units field.
  API returns `source_field`, `as_of` and `count_kind: "projects"|"units"` with each count so copy can be generated safely.
- No derived series: the API must not return a locality time series unless it is blended from real dated observations.
  The UI draws only real city/all-India index lines on the index chart and shows locality asking price as a range card.

## 1. India landing
- `GET /api/v1/india/cities?measure=rbi_hpi|nhb_residex` -> `[{city, lat, lng, value, yoy_pct, base, period, provisional}]`
  (18 RBI, 50 NHB). RBI cities `Bangalore`, `Gautam Buddha Nagar` need a canonical name + coordinates.
- `GET /api/v1/india/coverage` -> states with `{state, measured:false|true, state_metric|null, deep_data:bool}`.
- `GET /api/v1/geo/states` (simplified GeoJSON, ~140 KB; prototype uses 36 states from open district data).
- `GET /api/v1/india/summary` -> all-India index, yoy, base year, RERA project total, covered states count.
- Layers: growth (%), price (INR/sqft, none published yet), projects count (Gujarat only; count, not units).
- Open UX: should NHB and RBI be shown together? Kolkata RBI shows -31.5% yoy (real, noisy): add an outlier flag?

## 2. Gujarat
- `GET /api/v1/states/gujarat/districts?metric=rera_pipeline` -> `[{district, total, pipeline}]`; pipeline = declared
  completion on or after the as-of month start. Names must be normalised (export has case/spacing variants,
  e.g. `Sabar Kantha`, `Chhota udepur`, `Panchmahals`) and joined to current 33-district boundaries.
- `GET /api/v1/geo/gujarat/districts` (GeoJSON; prototype has 33 current districts).
- `GET /api/v1/states/gujarat/cities` -> NHB/RBI city points with yoy; price range when blended.
- Headline text is generated server-side or from `top_district` + totals.
- Districts missing from the export are uncoloured with "No records in this export / coverage unknown" (Codex 2026-11-25): an incomplete export (17,129 of 17,802 projects, 31 of 33 districts) never proves zero. Export coverage and as-of are shown separately.

## 3. Ahmedabad
- `GET /api/v1/cities/ahmedabad/localities?sort=&q=` -> `[{slug, name, lat, lng, projects, pipeline, price_range|null,
  trend_range|null, evidence, last_change}]`. Prototype `projects` = projects whose GujRERA address names the locality; each
  project counts once (see counting rule). `review` = also names another locality. Backend needs a locality master list plus address matching (no lat/long in the
  GujRERA export).
- `GET /api/v1/compare?areas=a,b,c` (max 3) -> price range, trend + confidence, supply, RERA counts, last meaningful change.
- Counting rule (prototype, recomputed 2026-11-24): match addresses against the locality master list, longest alias first
  (`South Bopal` before `Bopal`), alias must start at a word boundary. A project is counted in exactly one locality; an address
  naming two or more localities goes to a `needs_review` bucket (131 of 4,882 Ahmedabad projects) and 3,195 name none.
  Result: Bopal 89 (36 list a future declared completion), South Bopal 40 (15); the two never overlap (asserted in the build).
  API returns `review` per locality so the UI can say "N more also name another locality".
- Search: `GET /api/v1/search?q=` -> areas with page URL (header box is wired to a datalist today).
- Open UX: map and list are equal views; on phones they are a Map/List switch. Pin colour = project count only.

## 4. Bopal (locality)
- `GET /api/v1/localities/bopal` -> headline facts, ribbon (price, direction, supply, each with `evidence`),
  `series` (city and all-India RBI index by quarter only; no locality line or band until real blended history exists), `supply_by_start_year`,
  `supply_by_completion_year`, `types`, `new_projects[]` (name, type, declared price bounds, start, completion, reg_no).
- Declared GujRERA price bounds are NOT asking prices; label `declared_unit_price_min/max` and use `*_norm` columns
  only when raw min and max are both > 0 (swapped bounds already repaired).
- `GET /api/v1/budget-lens?budget_inr=&type=flat&areas=a,b,c` -> per area `{size_sqft_range|null, price_range, evidence,
  area_basis, as_of}`. Server does the maths (budget / range ends); no stamp duty, GST, loans or forecast.
- Ads: `GET /api/v1/pages/bopal/ads` -> 5 slots `{slot: strip|feature|band|card, advertiser, logo_url, message,
  full_message, image_url, link(rel=sponsored), project_ad:bool, rera_no, qr_url}`; server render, fixed sizes, no
  third-party scripts. Impression = 50% visible for 1 s (client beacon `POST /api/v1/ads/events`: impression, open,
  form_start, otp_verified).
- Contact: `POST /api/v1/leads/otp {ad_id, phone}` then `POST /api/v1/leads {ad_id, name, phone, email, message,
  consent:true, consent_text_version, otp}`. Consent text must name the advertiser. Rate limit and anti-abuse needed;
  email goes to the advertiser, fingerprint stays internal.
- Evidence state demo: the header select (Range / Weak / Tracking) mirrors the three values the API must return.
- Open UX: tile -> card is hover (fine pointer, >=768 px) or persistent bottom sheet; Esc closes; confirm 350 ms delay.
  On phones the strip sits after the first insight (after chart). Two ad tiles can end up adjacent on phones; reorder?

## 5. Project page
- `GET /api/v1/projects/{entity_id}` -> name, reg_no, type, address, declared bounds, start, completion, description,
  `milestones[{date, label, source: "register"|"quarterly_update"}]`. Only start and completion exist in the export;
  other milestones need the GujRERA quarterly update feed (prototype marks them Sample).
- `GET /api/v1/projects/{id}/diff?since=` (signed-in, on shortlist) -> changed fields and new milestones.
- `POST/DELETE /api/v1/me/shortlist/{id}`, max 3 saved areas per spec section 10.
- Open UX: what counts as a "meaningful change" (date slip vs new filing)?

## 6. Admin: import review (spec 16e)
- `POST /admin/imports` (file) -> `{batch_id, sha256, rows, mapping_id}`; `GET /admin/imports/{id}/report` ->
  `{rows_in, exact_duplicates, already_present, versioned, held, quarantined_rows, quarantined_clusters, cross_source_links,
  to_insert, blocked_by_batch|null}` with the identity `rows_in = exact + present + held + quarantined + to_insert`
  (links and versions are inside the insert count). The UI recomputes and shows pass/fail.
- `GET /admin/imports/{id}/groups/{name}.csv` for each group; `POST .../commit`; `POST .../rollback` (one click, whole batch);
  `POST .../reobserve {as_of}` for the same-file case (updates last_seen only).
- Staging table only until Commit. Audit log of who committed (IST). Personal data views are logged.
- Open UX: unknown source family of the Drive file; mapping screen is not prototyped.

## 7. Ads Manager
- `GET /api/v1/ads/pages` -> `[{page_id, label, measured_weeks, weekly_viewable_range|null}]`; range only when
  measured_weeks >= 4, else `null` and the UI shows "New page: estimate unavailable".
- `GET /api/v1/ads/availability?page=&slot=&from=&to=` -> per week `free|booked|waitlist`.
- `POST /api/v1/ads/bookings` (needs RERA no. for project ads; goes to admin approval) and `POST .../waitlist`.
- Pricing: pilot is free; no price field until the pilot shows lead quality (spec 12a, pending Nash).
- Leads: `GET/PATCH /api/v1/ads/leads` (status new|contacted|site visit|won|lost, follow_up, note), CSV export;
  funnel per placement: viewable impressions, opens, form starts, verified leads, outcomes, renewal.
- Open UX: phone masked in list, full number in export only for the advertiser who owns the lead?

## Top backend requirements (summary)
1. Evidence-state contract on every number (range | weak | tracking) plus measure/unit/as_of, never a blank.
2. Locality master list with address-to-locality matching and coordinates (GujRERA has none).
3. District/state name normalisation and boundary join (33 districts, 36 states).
4. Import guard report with the conservation identity, staged commit, one-click rollback, per-group CSVs.
5. Ad serving with 5 fixed slots, viewability beacon, OTP-verified consent lead capture with the advertiser named.
