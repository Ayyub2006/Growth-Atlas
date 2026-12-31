---
source: garvi_jantri
approved_on: 2026-11-24
expires: 2027-01-31
rate_seconds: 3
contacts: drop
approver: Nash (in chat 2026-11-24 and 2026-11-25; scope widened on 2026-11-25 with 'try to fetch every possible data as the more we get is better')
evidence: Nash asked in chat to start the Jantri lookup and keep a tracker of what was taken and what is pending. No written permission from the Revenue Department exists.
---

## What was checked
- robots.txt: 404 for garvi.gujarat.gov.in (no restrictions published; a 404 is not permission).
- Terms (Website Policies page, read 2026-11-25): no prohibition of automated access. Copyright Policy: material may be reproduced free of charge after taking proper permission by sending a mail to the department; it must be reproduced accurately, not in a misleading context, and the source must be prominently acknowledged. So internal analysis is fine; PUBLIC reproduction of raw Jantri material needs that permission mail first, and any published figure must acknowledge the source (Inspector General of Registration, Government of Gujarat, gARVI).
- The page has no captcha on the calculator form.

## Limits agreed
- Rate: 1 request per 3 s (never faster), adaptive: errors, 429/5xx, Retry-After and latency spikes slow it automatically (up to 10x); three slowdowns in a run stop the run for the day.
- Staged daily cap (decided by the Fable advisor on Nash's delegation, 2026-11-25): 6,000 requests per UTC day; 9,000 only after 7 consecutive clean days (no errors, slowdowns, challenge); any serious trouble (degraded run, challenge, 3+ slowdowns) in the last 48 hours demotes the cap to 3,000. Enforced in the database (`gate_usage`, `jantri_day`), usage written after every village.
- Window: 21:00 to 06:00 IST (15:30 to 00:30 UTC) only, so citizens are not sharing the server with the collector.
- Expires 2027-01-31. A challenge page stops the job (exit 5) and puts it back to a person; nothing is solved.
- Pass order: quick (residential land and flat, first survey) over every village first, then standard, then deep for priority districts.
- Scope: dropdown option lists (district, taluka, village) and rates as the calculator shows them (j1, j2, c1) for every village, every working property type and land type, with the first, middle and last survey. Widened by Nash on 2026-11-25 (earlier: 10-locality sample only). The Atlas session's earlier 'no bulk pull' note is superseded by this owner decision.
- Stop condition: any captcha or challenge page stops the run; it is never solved.
- Personal data: none is requested or stored.

## Notes
Tracker: `jantri_node` table; `jantri-status` shows listed versus pending. Rate lookups are still pending (survey list needs the page's script events).

## Amendment 2026-11-30 (Nash, in chat: "yes its a downtime for the Citizens as its close to late evenings, so we can do it till next morning")
Nash approved starting tonight's run early: from now (18:13 IST, 12:43 UTC, 30 Nov) instead of waiting for 21:00 IST, through the usual 06:00 IST end. His reasoning: traffic on the government site is already low this close to evening. This is a ONE-NIGHT extension of the window, not a permanent change to the 21:00–06:00 IST limit; tomorrow's run reverts to the normal start time unless he says otherwise again.
Same rate (adaptive, 3 s floor), same daily cap (6,000; no claim to the 9,000 tier), same stop conditions (challenge page, three slowdowns).

## Amendment 2026-11-30, second (Nash, in chat: "continue for Jantri upto 10000 a day between 11 PM to 6 AM IST as its completely quite window for India")
Nash raised the standing daily cap to 10,000 requests/day (replacing the 6,000/9,000 staged tiers — effective immediately, not gated behind 7 clean days) and narrowed the collection window to 23:00–06:00 IST (17:30–00:30 UTC), his stated reasoning being that this is the genuinely quiet hour range for Indian traffic generally, not just a one-off evening lull. This is a standing change to the window and cap, replacing the 21:00 start and the 6,000/9,000 staging from the original decision above. Same rate (adaptive, 3 s floor), same stop conditions (challenge page, three slowdowns, demotion to 3,000 on serious trouble in the last 48 hours).

## Amendment 2026-12-01 (Nash, in chat: asked to start Jantri early tonight; reason given: "traffic is low right now, same as before")
Nash approved starting tonight's run early, from 18:59 IST, ahead of the standing 23:00 IST window start, through the usual 06:00 IST end. This is a ONE-NIGHT extension, same pattern as 2026-11-30's early start, not a change to the standing 23:00–06:00 IST window. Same rate, same 10,000 cap, same stop conditions as the amendment above.
