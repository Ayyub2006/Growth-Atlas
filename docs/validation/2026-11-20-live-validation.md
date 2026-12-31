# Live validation, 2026-11-20 (Mac, Airtel IN connection)

Purpose: verify robots handling, gating and block classification on real sites. Not data collection.
All ten sources ran as `pending_consent`: probe mode only, max 4 URLs, 10 s apart, evidence-only snapshots.

## robots.txt from an Indian connection

| source | verdict |
|---|---|
| baanknet, squareyards, adanirealty, deshgujarat | rules fetched, allowed |
| auda, gujrera | no robots.txt (404): allowed |
| 99acres, magicbricks | 401/403 on robots.txt itself: fail-closed, DENIED |
| housing, makaan | robots.txt unavailable (timeout/5xx): fail-closed, DENIED |

These results differ from the research agents' non-Indian-host findings only in that 99acres/MagicBricks
also refuse robots.txt from India: bot protection, not geography.

## Probes

| source | result |
|---|---|
| baanknet | 2 requests ok, 401,699 bytes |
| squareyards | 2 ok, 1,378,340 bytes |
| adanirealty | 2 ok, 608,943 bytes |
| auda | 1 ok, 129,407 bytes |
| deshgujarat_rss | 1 ok, 13,590 bytes |
| gujrera (project 8704) | 1 ok, 4,031 bytes (same size as the manual check) |
| 99acres, magicbricks, housing, makaan | 9 requests, all `robots_denied`: zero page fetches |

Latency p50 187 to 768 ms, p95 up to 769 ms.

## Side effects verified

- 9 snapshots stored, all `evidence_only`; 0 records parsed; 98 contact patterns redacted on write.
- 0 contact patterns remain in the 9 stored files (re-scanned); 0 contacts in request paths.
- `export` produced an empty verified bundle: probe evidence never leaves the machine.
- No source blocked; all breakers closed.

## The "test crawl of the big players" request

The engine refused it by design. The four portals deny or hide robots.txt, so the fail-closed policy
stops every page request. Proceeding would mean overriding the robots policy or defeating bot protection,
which this engine deliberately cannot do. Next step for them is written permission, then an access decision.
