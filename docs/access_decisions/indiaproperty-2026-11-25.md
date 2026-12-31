---
source: indiaproperty
approved_on: 2026-11-25
expires: 2027-02-28
rate_seconds: 5
contacts: drop
approver: "Nash, in chat 2026-11-26 (step 2: geo-blocked sites from the Indian IP if the VPN route fails) and the in-house robots policy"
evidence: owner instruction in chat; docs/DECISIONS.md; no written permission from the site
---

## What was checked
- robots.txt: believed to disallow all (SOURCE_LIST); this source runs under the owner's ignore_robots policy (private in-house use, anonymous numbers only).
- Terms of use: not read; accepted by the owner as in-house risk.
- Bot protection / geo: the US VPN exit gets HTTP 403 ("The request could not be satisfied") on every URL, so this source is fetched from the Mac's Indian connection (network: direct) by Nash's explicit exception to the all-private-sites-via-VPN rule. From India it serves normally (HTTP 200). A challenge page stops the source; nothing is bypassed.
- Rendering: listings and prices appear only after JavaScript runs, so pages are rendered in headless Chromium with the engine's honest user agent (render: browser). No stealth or fingerprint spoofing.
- Written permission: none.

## Limits agreed
- Rate and daily volume: 1 request per 5 s, at most 400 requests per day, until 2027-02-28.
- Allowed paths and data types: Gujarat city for-sale listing search pages (apartments/flats, independent villas, plots/land) and their next pages; listing cards only (title, price, area with its stated basis, locality, listing id).
- Personal data: seller and agent names appear in listing URLs and are removed (only the listing id is kept); no phones, names or photos are extracted.
- Stop condition: any challenge or captcha blocks the source; never bypassed.

## Notes
CommonFloor is skipped: from India it lists only about 5 properties for all of Ahmedabad.

## Amendment 2026-12-04 (priority cities)
Nash: "prioritize Chandigarh, Jaipur, Lucknow, Bhopal and Indore first for all type of data
collection form all available sources." Chandigarh/Jaipur/Lucknow were already in the 2026-12-04
23-city amendment above for the MagicBricks/Square Yards family; this amendment adds Bhopal and
Indore to those six sources, and adds all five priority cities (Chandigarh, Jaipur, Lucknow,
Bhopal, Indore) to housing, proptiger, and indiaproperty, which were Gujarat-only until now.
Same listing-type families already covered for Gujarat/the 23-city set; url_allow extended on the
sources that have one (MagicBricks family, Square Yards family, indiaproperty). daily_budget raised
proportionally on housing (5->30), proptiger (100->140), and indiaproperty (400->500) so the new
cities don't dilute existing coverage under a shared cap, following the same reasoning Nash gave for
the 2026-12-04 MagicBricks/Square Yards cap raise. Rate (per source's existing rate_seconds) and stop
conditions unchanged. 99acres and makaan remain pending_consent and baanknet remains excluded - none
of the three were touched, consistent with their existing consent status.
