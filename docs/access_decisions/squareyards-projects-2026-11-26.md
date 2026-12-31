---
source: squareyards_projects
approved_on: 2026-11-26
expires: 2027-02-28
rate_seconds: 5
contacts: drop
approver: "Nash, in chat 2026-11-26 (crawl Square Yards for all major Gujarat cities, all data; build and parse the new-projects pages)"
evidence: owner instruction in chat and the in-house robots policy in docs/DECISIONS.md; no written permission from the site
---

## What was checked
- robots.txt verdict and date: not fetched; runs under the owner's ignore_robots policy (private in-house use, anonymous numbers only).
- Terms of use verdict: not read; automated access is believed restricted, accepted by the owner as in-house risk.
- Bot protection: the sale and rent crawls of the same site run through the US VPN with no block. The Ahmedabad new-projects page loaded with HTTP 200 and no challenge on 2026-11-26. A block, captcha or challenge page stops the source immediately and is reported, never bypassed.
- Written permission: none.

## Limits agreed
- Rate and daily volume: 1 request per 5 s, at most 500 requests per day, until 2027-02-28. Routed through the US-exit VPN (network: vpn).
- Allowed paths and data types: `/new-projects-in-<city>` for the Gujarat cities of the sale source, and their `?page=N` pages; project tiles only (project name, locality, configurations with BHK, price and area, possession or construction status, number of units, RERA number, project link); no detail or floor-plan pages.
- Personal data handling: lead buttons, contact forms, agent names and images are never read.
- Measure type: `context`. Prices are developer-quoted launch prices, never blended with asking prices.
- Stop condition: any challenge or captcha blocks the source and is reported; never bypassed.

## Notes
- 2026-11-26: Dholera has no new-projects page on Square Yards (HTTP 404); the seed is dropped by the crawler as not found.

## Amendment 2026-12-01 (Nash, in chat: "use the VPS for both these sites magicbricks and Squareyards... keep changing the country or IP every 1 hr"; when asked US-only vs any country: "Least Latency Top 10 Locations but except India")
The fixed single US-exit VPN is replaced for this source by hourly rotation through PrivadoVPN's SOCKS5 proxy, cycling the lowest-measured-latency exit cities (any country except India - Mumbai explicitly excluded per Nash), the same amendment already applied to the sale and rent sources on this site. Same rate and daily cap as before; same stop conditions (challenge/captcha never bypassed). Credentials: PrivadoVPN SOCKS5 account, stored in engine/.env (gitignored), never committed.

## Amendment 2026-12-03 (gap found during ops review)
This source's config was missed when the 2026-12-01 amendment above was applied to its two sibling sources (squareyards, squareyards_rent) - its `vpn_exit` field was left at the strict default, so every launch through the EU-labeled rotation pool failed `vpn_ready()` and the source ran zero requests for two days despite otherwise being wired into the same rotation script. Config corrected to match the amendment already agreed above.


## Amendment 2026-12-04 (Nash, in chat: "you already have all the cities which we have imported so far, and then schedule them one by one with magicbricks and squareyards to ensure we get all the data collection done")
Scope extended beyond Gujarat to the 23 non-Gujarat cities already imported via hand-delivered Google Drive exports (Bengaluru, Bhubaneswar, Chandigarh, Chennai, Delhi, Ghaziabad, Greater Noida, Gurugram, Howrah, Hyderabad, Jaipur, Kanpur, Kochi, Kolkata, Lucknow, Mumbai, Nagpur, Navi Mumbai, Noida, Patna, Pune, Thane, Thiruvananthapuram), so this engine crawls them directly too rather than relying only on manual Drive drops. Seeds added for the same listing-type families already covered for Gujarat; the `url_allow` safety pattern extended to match. Asked Nash how to pace this against the existing shared daily cap (keep cap fixed and add cities gradually, split into a separate budget pool, or raise the cap) - he chose to raise the cap so the new cities do not dilute Gujarat's existing coverage. Same rate (5 s), same stop conditions (challenge/captcha never bypassed, nothing here changes that).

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

## Amendment 2026-12-08 (Gujarat gap districts, Gujarat-first depth plan)
Nash: "coordinate with Atlas and ensure you follow all its instructions as we need a regular
data collection for Gujarat... Gujarat State, All Cities in Gujarat and All Areas in each
cities of Gujarat should be the prime focus." Atlas's gap report (2026-12-08,
docs/platform/GUJARAT_DEPTH_PLAN_20261208.md on the Atlas box) flagged 14 Gujarat districts
with zero listings; checking the live DB first showed 5 of those (Banaskantha/palanpur,
Kutch/bhuj+gandhidham, Kheda/nadiad, Panchmahal/godhra, Dahod) already have real listings, so
Atlas's gap data was stale for those. The other 9 (Gir Somnath, Aravalli, Sabarkantha, Tapi,
Chhota Udepur, Mahisagar, Narmada, Botad, Devbhumi Dwarka) genuinely had no seed anywhere -
added their district HQ towns (veraval, modasa, himmatnagar, vyara, chhota-udepur, lunawada,
rajpipla, botad, khambhalia, dwarka) to this source's seed list and url_allow, same listing-type
families already covered for the rest of Gujarat. Rate/budget unchanged this pass (small towns,
low expected volume); will revisit if these districts turn out to have real listing supply worth
a bigger daily budget share.
