# Gujarat Realty Atlas: source list (merged, 2026-11-20)

Merged from `sources/01_listing_portals.md` (listings), `02_government_registry.md` (government), `03_context_infra_market.md` (context).
Detail, evidence and per-site notes live in those three files. Every item here is a CANDIDATE:
a source goes live only after its access decision file is approved (blueprint rule).

Caveats: robots.txt was fetched from a NON-Indian host, so a 404 or a refusal is not permission or denial.
Terms-of-use text was not read for most sites. UNVERIFIED means exactly that. Re-check robots.txt from the Mac before any crawl.

Proposed rates are per host, starting values, tunable in config, and capped by that host's robots.txt crawl-delay.

## Tier A: crawl-ready candidates (robots permissive, no captcha seen, no personal data expected)

| Source | Data | Label | Mode | Proposed rate |
|---|---|---|---|---|
| BAANKNET (baanknet.com) | bank auction listings, reserve prices | AUCTION | HTML | 1 req/s, robots allows all |
| CityAir.in | auction notice pages | AUCTION | HTML + sitemap | 1 req/s |
| GIDC notices (gidc.gujarat.gov.in) | industrial plot/shed auction and allotment PDFs | AUCTION | PDF | 1 req / 3 s |
| Square Yards | sale/rent listings | ASKING | HTML + sitemaps; skip search/filter/sort paths | 1 req / 2 s |
| Builder sites: Adani, Shivalik, Safal, Goyal, Sun Builders, Ganesh, Arvind SmartSpaces, Rajyash | project pages, launch status, pricing bands | ASKING/project | HTML + sitemaps | 1 req / 3 s each |
| Anarock public pages | project pages | ASKING | HTML + sitemap | 1 req / 3 s |
| RealEstateIndia, Ghar.tv (static resale pages only) | long-tail listings | ASKING | HTML | 1 req / 5 s |
| AUDA, SMC Surat, Dholera SIR, GUDA/RUDA | TP schemes, development plans, BU permissions | STATUTORY | HTML + PDF | 1 req / 5 s |
| NHAI, GMRC, Surat Metro, NHSRCL, Dholera | infrastructure status and timelines | INFRA | HTML/PDF | 1 req / 5 s |
| OpenStreetMap via Geofabrik bulk extract | base geography | GEO | bulk download (ODbL: attribute + share-alike) | n/a |
| Wikimedia pageviews API | demand signal | DEMAND | API, compliant User-Agent | per API limits |
| Census 2011, DPIIT, Invest India, Gujarat budget/policy PDFs, data.gov.in (free API key, GODL) | macro and base series | INDEX/MACRO | download/API | polite |
| News by RSS/sitemap: DeshGujarat, Divya Bhaskar, Gujarat Samachar, Sandesh, TOI, ET Infra, Business Standard | announcements | NEWS | headline + link only, no full-text copy | feed interval 1 h |

## Tier B: valuable, needs an access decision or written permission first (do not crawl yet)

| Source | Why held |
|---|---|
| GujRERA (all public sections) | Official registry, P1 for supply and launches. robots.txt not served (404 from abroad). Contains promoter/agent contact data, so it follows the contact-vault gate. Section paths still unconfirmed. |
| Jantri rates (GARVI / Revenue Dept) | P1 statutory rates. Search may be captcha-gated, bulk file availability unknown. |
| 99acres, MagicBricks, Housing.com, Makaan | Highest coverage, but third-party sources say terms forbid scraping, and fetches returned 403/406. Options: written permission or a data partnership, or manual/licensed data. |
| 1acre.in | Best land source. robots allows crawling (10 s delay) but its terms reportedly prohibit automation. Needs written permission. |
| NoBroker, Quikr, OLX, Sulekha, PropertyWala | /api/ disallowed, "automated access needs permission", or AI-use restrictions. |
| RBI HPI, NHB RESIDEX | RBI blocks scripts (HTTP 418), NHB states ai-train=no. Manual downloads for reference. |
| AMC property tax, eNagar/ODPS, nProcure, GeM, GIFT City | Login, owner names, or bot challenge. |
| Bank/broker reports (Knight Frank, JLL, ANAROCK reports) | Copyrighted PDFs. Headline figures only, with attribution. |

## Tier C: do not automate (manual reading only, or excluded)

- Captcha or login: AnyROR, GARVI certified copies and EC, iORA, MCA, GST taxpayer search, eCourts, NCLT/DRT/consumer courts.
- Bot challenge (do not bypass): CBRE, Colliers, Cushman & Wakefield, DNA India, Moneycontrol.
- robots.txt closes it: IndiaProperty (disallow all), PropTiger (key pages), CommonFloor (listing paths), AAI (disallow all), Reddit (disallow all plus content policy).

## Personal data rules (apply to every tier)

Strip individual names, phones, emails and party names at parse time. Contacts go to the vault only where that source's access decision allows it; otherwise dropped.
Sources flagged: GujRERA promoter/agent contacts, GARVI party names, AnyROR owner names, AMC tax owner names, auction borrower names and officer phones, court litigant names.

## Gaps to fill

SUDA, VUDA, BISAG-N, Gujarat DES, official NHSRCL/GMRC status pages, Rajkot and Gandhinagar municipal sites, Kandla/Mundra ports, SEZs, Sanand/GRIDC.
Developer domains: Bakeri, Pacifica, Parshwanath, Applewood, Savvy, Surat developers, Vadodara and Rajkot developers (none identified).
No Gujarati-language property portal was found by search.

## Honest coverage note

Under these rules, "every listing on every portal" is not reachable. The big four portals are Tier B. Coverage plan: auctions + builder sites + Square Yards + long-tail portals + GujRERA (supply ground truth) + statutory rates, then add the big portals if permission or licensed data is obtained.
