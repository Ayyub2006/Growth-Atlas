---
source: gujrera_promoters
approved_on: 2026-11-28
expires: 2026-12-10
rate_seconds: 3
contacts: drop
approver: Nash (in chat 2026-11-28: "Yes, pilot first (Recommended)", after the scope below was stated to him; Atlas's session also reported Nash's own wish for promoter and builder data for Ahmedabad, Gandhinagar and GIFT City)
evidence: Nash chose the pilot option in chat on 2026-11-28. No written permission from GujRERA exists. PILOT ONLY: a full run needs a new yes.
---

## What was checked
- The public site (gujrera.gujarat.gov.in, "Public Search (No Login)") was used once as a visitor would: one search by registration number and one project page. No login, no CAPTCHA appeared on the search or the project page (a CAPTCHA endpoint exists on the home page; if any request returns a CAPTCHA or challenge the job stops and goes back to a person, nothing is solved).
- The project page makes public GET calls; the one used here is `/project_reg/public/alldatabyprojectid/{prjRegId}` (about 900 bytes). Same path prefix and same host as the already-approved `getproject-details/{id}`.
- robots.txt: 404 from the Mac connection earlier (no restrictions published; not permission).

## Scope (endpoint-specific)
- ONLY two calls: (1) `POST /project_reg/public/global-search` with body `{"query": "<public registration number>", "startWith": 0, "dataSize": 25}`, exactly what the site's public search box sends, to turn a registration number into a project id (the engine's `project` table does not store the public PR/GJ/... number); (2) `GET /project_reg/public/alldatabyprojectid/{prjRegId}`. Not the promoter profile endpoint (`promoter/profile`: it carries PAN numbers), not any other call.
- Request count: at most 2 per registration number (one search, one detail).
- Pilot: the 27 unique registration numbers Atlas listed (11 Ahmedabad, 16 Gandhinagar, 4 of them GIFT City). At most 60 requests in total.

## Data kept
projRegNo (public registration number), promoterId, promoterName, promoterType, projectName, projectType, fetched_at, source URL pattern. Everything else in the response is discarded in memory and never written: in particular `promoterEmailId`, `promoterMobileNo` and all document ids. If the promoter type is an individual or proprietorship, the NAME is withheld (type and registration number kept): company and entity data only, no individuals' personal data.

## Limits agreed
- 1 request per 3 s, never faster; stop at the first CAPTCHA/challenge page, any non-JSON body, 403/429, or three server errors in a row.
- Direct route (government host, Indian connection). Cap 60 requests for the pilot.
- No contacts, no PAN or other ids, no raw responses on disk.

## Amendment 2026-11-28 (Nash, in chat: "Yes, full run")
Nash approved the full run after being told the scope: all GJ-AHMEDABAD (4,882) and GJ-GANDHINAGAR (1,685) projects in the engine's `project` table. NOT approved: the id-list refresh.
- Only `GET /project_reg/public/alldatabyprojectid/{prjRegId}`, one call per project id (no search call needed), 3 s apart, never concurrent with the engine's own gujrera crawl (the script waits while one is running).
- Same data kept and same withholding rules as the pilot; output in CSV batches of 500 with the district added; resumable (ids already written are skipped).
- Stop at the first challenge/non-JSON/403/429 or 3 consecutive errors; report and wait for a person. expires stays 2026-12-10.

## Amendment 2026-11-30 (Nash, in chat: "You have my YES, do everything you can to make the data more thin and dense")
Nash approved extending promoter lookups to every GujRERA district (all ~17,129 projects), not only Ahmedabad and Gandhinagar. Same rules throughout: one public `GET /project_reg/public/alldatabyprojectid/{id}` call per project, 3 s pace, entity data only (individuals' names withheld, type kept), no contacts/PAN/login, stop on any challenge/block, resumable batches of 500 per district, biggest district first (continues: Ahmedabad done, Gandhinagar in progress, then Surat/Rajkot/Vadodara.../smallest last). Pauses while the engine's own GujRERA crawl is running. expires stays 2026-12-10.
