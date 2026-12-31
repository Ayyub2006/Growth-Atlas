---
source: proptiger
approved_on: 2026-11-25
expires: 2027-02-28
rate_seconds: 5
contacts: drop
approver: "Nash, by the in-house robots.txt policy (chat 2026-11-26)"
evidence: owner-level policy recorded in docs/DECISIONS.md; no written permission from the site
---

## What was checked
- robots.txt verdict and date: served (HTTP 200) on 2026-11-26; this source runs under the owner's ignore_robots policy (private in-house use, anonymous numbers only).
- Terms of use verdict: not read; automated access is believed to be restricted, accepted by the owner as in-house risk.
- Bot protection: none seen; city pages return normally (HTTP 200, server-rendered project cards).
- Written permission: none.

## Limits agreed
- Rate and daily volume: 1 request per 5 s, at most 100 requests per day, until 2027-02-28.
- Allowed paths and data types: city overview pages for Ahmedabad, Surat, Vadodara, Rajkot and Gandhinagar; project cards only (project name, locality, developer-quoted starting price, link).
- Personal data handling: nothing personal is on these cards; builder names are corporate and not extracted in this decision.
- Stop condition: any challenge or captcha blocks the source and is reported; never bypassed.

## Notes
Prices are developer-quoted starting prices for projects, not resale asking prices.

## Amendment 2026-11-30 (Nash, in chat: "You have my YES, do everything you can to make the data more thin and dense")
Nash approved adding 8 more cities: Bhavnagar, Junagadh, Jamnagar, Mehsana, Bharuch, Anand, Navsari, Valsad. Checked live before adding: `proptiger.com/<city>-real-estate` returns HTTP 200 for all 8 (same pattern as the original 5, server-rendered project cards). Same rules as before: 1 request per 5 s, at most 100 per day (now shared across 13 city pages instead of 5), project cards only, no personal data, expires unchanged (2027-02-28).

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
