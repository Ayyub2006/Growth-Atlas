# First-party analytics collector (Plan 3 Task 7c, backend)

`POST /api/v1/t` on the same origin as the site. `Cache-Control: no-store` on every response. Body is
JSON; `navigator.sendBeacon(url, JSON.stringify(batch))` is fine (text/plain is parsed as JSON).

```json
{ "v": 1,
  "consent": "granted | denied | unset",
  "vid": "<value of the consent cookie, 16-64 chars [A-Za-z0-9_-]; send ONLY when consent is granted>",
  "ref": "<document.referrer, first batch of a page load>",
  "utm": {"source": "...", "medium": "...", "campaign": "..."},
  "events": [ { "type": "page_view", "path": "/gujarat/ahmedabad/bopal", "area": "gujarat/ahmedabad/bopal" } ] }
```

- 1 to 12 events per batch; each event at most 4 KB; body at most 56 KiB (Caddy caps `/api/*` at 64 KiB, so the collector answers first). Any invalid or oversize event rejects the whole batch (400 invalid, 413 too many events / event or body too large, 429 rate limit with `Retry-After`). Send before the limit: `sendBeacon` itself allows 64 KiB per page unload, so flush at 12 events or 50 KB. Success is `204`.
- Event fields (`extra` keys are rejected): `type`, `path` (site path, query and fragment are dropped), optional `area` (`state/city/locality` slugs), `project` (slug), `q` + `n` (search text and result count), `ms` (engaged_time), `pct` (scroll_depth: 25, 50, 75 or 100), `name` + `value` (web_vital: LCP, CLS or INP), `props` (only these keys: `ptype` flat|house|plot, `budget` lakh band like `50-75`, `target` URL (host kept), `status`, `kind`, `err`).
- Types: page_view, engaged_time, scroll_depth, search, map_open, locality_select, compare_add, budget_lens_use, why_status_open, project_open, lead_form_start, lead_form_submit, save_area, alert_signup, outbound_click, not_found, js_error, web_vital. A search with zero results MUST send `n: 0`.
- Withdrawal: `POST /api/v1/t/forget` with `{"vid": "<cookie value>"}` deletes stored events for that id; the page also deletes the cookie.

## Identity tiers (server-decided; the client only reports consent)
| Request | Stored |
|---|---|
| `DNT: 1` or `Sec-GPC: 1` | Nothing in `analytics.event`. An hourly count per (page, event type, device class, coarse city) in `analytics.dnt_hour`: no id, referrer, user agent, search text or fine time. Events, never visitors. Reports hide cells under 5. |
| No consent (`denied`/`unset`) | Event row with a daily HMAC id (salt rotated daily, old salts deleted): unique visitors per day only. |
| `consent: granted` + valid `vid` | Also `visitor_hash` = sha256 of the cookie value (persistent id, return visits in cohorts). |
| Signed in + accounts `ad_interest` consent (not DNT/GPC) | Linked to the account (session cookie), and `accounts.interest_bump` is fed. Withdrawal stops it on the next event. |

The raw IP is never stored; it is used in memory for the GeoIP city/state lookup and the daily hash.
Search text is redacted (phone, email, PAN-like id, street address) before storage. Bots are stored flagged and excluded from rollups and reports.

Retention: raw events 13 months (`analytics-maint`, Compose profile `analytics`); rollups and DNT counts kept.
**Running since 2026-11-26 08:54 UTC** on ucrscraper: `restart: unless-stopped`, healthcheck `maint --check` every 5 min, a
receipt row in `analytics.job_run` per cycle (first: ok, 134 rollup rows). `deploy/deploy.sh` starts it with `--profile analytics`.
Alert: the container goes unhealthy when the last ok receipt is stale; check `docker inspect -f '{{.State.Health.Status}}'
realty-atlas-analytics-maint-1` and its logs.
Collector budget: 30 batches per minute per client address (429 with `Retry-After` beyond it; flush at most every few seconds).
The locality interest index is EXPERIMENTAL (`experimental: true`): one visitor-day contributes at most its strongest signal capped at 5, the area must match the page path, and an area with under 20 visitor-days is `insufficient_data`.
Admin reports (admin session, GET, JSON): `/admin/api/analytics/{traffic?by=page|area|source|device, searches, funnel, cohorts, vitals, locality-index, dnt-events}`.

## Browser emitter and launch proof (2026-11-25)

The browser side is `web/lib/analytics.ts` (`ANALYTICS_JS`, one inline script from `web/components/Analytics.tsx` in the root layout: no React, no extra request, not part of the JS-KB budget).
It sends `page_view` (with `area` or `project`), `search` (with `n`, `0` when nothing matched), `compare_add`, `scroll_depth`, `engaged_time`, `js_error` and RUM `web_vital` (LCP, CLS, INP, once per page load), in batches of at most 12, flushed after 4 s or at 12 events, and by `sendBeacon` when the page is hidden. Other code adds events with the `window` event `atlas:track` (`{type, q, n, area, project, props}`); only the types listed in `ALLOWED` pass. `save_area` and the other collector types are accepted by the collector and by `atlas:track`, but no page has a control that emits them yet (there is no save-area feature), so none are sent today.

- Identity: no cookie, ever. Consent is read from `ra-consent` (localStorage). Accept, or any ticked purpose, creates a random id kept in localStorage `ra-vid` as `{id, exp}` (id 16 to 64 chars; exp 13 months after it was made; an expired or older bare value is deleted at the next load and a new id is made only if consent is still granted) and sent as `vid` with `consent: "granted"`; the collector stores only its hash. Reject or withdrawal removes `ra-vid` and calls `POST /api/v1/t/forget`, queued behind every request already in flight so a late batch cannot recreate rows. A stale `ra-vid` without consent is forgotten at load.
- DNT and GPC: the browser's own `DNT` / `Sec-GPC` headers are what the collector acts on (hourly counts only). The page also reads `navigator.doNotTrack` and `navigator.globalPrivacyControl`: with either set it never makes or sends an id and reports `consent: "unset"`.
- The cookie list (`/cookies`) lists `ra-vid` as browser storage, in use.

**Proof (launch check 7).** `deploy/launch_check.sh` check 7 fails closed (NOT READY) unless `web/perf/analytics-e2e.json` is a complete, passing receipt at the deployed HEAD with all seven cases passed (`page_view_reaches_event_table`, `search_reaches_event_table`, `no_cookie_before_choice`, `accept_sets_consent_id`, `reject_deletes_id_and_events`, `dnt_and_gpc_store_hourly_count_only`, `copy_matches_browser_traffic`). The receipt is written by `web/tests/e2e/analytics.spec.ts`, which drives a real browser and READS THE DATABASE (`docker exec realty-atlas-db-1 psql`; the Playwright container needs the docker CLI and socket, see `web/PERF.md`). A case that does not run leaves the receipt incomplete. `web/tests/unit/disclosure.test.ts` keeps the case list in the spec and in the check identical. Tests: `deploy/test_launch_check.sh`.
Test events are stored in the preview database, tagged by random `zq...` utm/search strings and `/gujarat/zq...` paths; the Reject case deletes its own rows through `/forget`, the others stay (no data is deleted by tests).
