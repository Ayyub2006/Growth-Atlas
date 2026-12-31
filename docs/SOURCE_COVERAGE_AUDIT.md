# Source coverage audit (2026-11-26)

Checked one by one against what we actually hold in the database and a live probe of each URL (one request each; government sites on the Mac's Indian IP, others through the US VPN; Haiku searched the unknown URLs). "Covered" means data is in our database today.

Legend: EXTRACTED (original file downloaded, table or text extracted, in engine/extracts and in data drops under reference/), COVERED, PARTIAL (crawl in progress), REACHABLE (loads, not collected yet), BLOCKED (block or challenge page; never bypassed), CAPTCHA (a person must solve it; never automated), DEAD (404/410/DNS/certificate failure), PAID (commercial or sales contact), NOT CHECKED.

## A. Government and official (24)

| # | Source | Status | Evidence and next step |
|---|---|---|---|
| A1 | RBI HPI via DBIE | EXTRACTED | (2026-11-26) DBIE House Price Index opened in Chrome with no CAPTCHA; the owner exported and saved the text file (our scripted client cannot save from that report). 1,142 index values, 18 cities, three base years (2008-09, 2010-11, 2022-23) through Q1 2026-27; Ahmedabad 118.83 (base 2022-23, provisional); All India 117.49 matches the press release. Quarterly refresh needs a human export. |
| A2 | RBI HPI press releases | EXTRACTED | (2026-11-26) Q1 2026-27 all-India HPI 117.5 and the 18-city list (Ahmedabad included) saved as text; the city-wise series sits only in DBIE (JS app). |
| A3 | NHB RESIDEX main page | DEAD | https://www.nhb.org.in/residex/ returns 404 (moved). Need the new URL. |
| A4 | NHB RESIDEX press releases | EXTRACTED | (2026-11-26) Press release PDF parsed: 7 major cities plus the 50-city composite (4.8% YoY). |
| A5 | NHB Annual Report 2024-25 | EXTRACTED | (2026-11-26) Annexure III parsed and validated: 50 cities, Ahmedabad 203/205/210/213/215 index, YoY 6.1. |
| A6 | NHB RFP publication | EXTRACTED | (2026-11-26) RFP text extracted (106 sections). |
| A7 | CEIC mirror | PAID | Home page loads; the series need a subscription. |
| A8 | data.gov.in | CHECKED, NOTHING TO COLLECT | (2026-11-26) Loads fine in a normal Chrome (no CAPTCHA; only our scripted client got 403). Searched 'house price index' (only consumer price index datasets), 'stamp duty registration' (one Maharashtra stamp-duty dataset, nothing for Gujarat) and 'Gujarat housing' (no results). No Gujarat housing or registration dataset exists there today. |
| A9 | PMAY-U MIS | EXTRACTED | (2026-11-26) City-wise progress PDF parsed: 4,869 cities in 35 states, 201 in Gujarat (10.0 lakh houses sanctioned, 9.4 lakh completed). |
| A10 | MoHUA PMAY dashboard | DEAD | TLS certificate fails verification. I do not disable verification. |
| A11 | GujRERA | PARTIAL | 3,856 of 17,129 projects collected (crawl continues daily at 3,000 a day). Booked and completed units per inventory line ARE on the project pages (stored in the units file). Quarterly progress is NOT in this endpoint: checked 120 project JSONs, no progress, quarter or unsold fields. |
| A12 | National RERA portal | DEAD | The host name does not resolve. |
| A13 | Gujarat Jantri (GARVI) | PARTIAL | 526 of 22,565 villages collected (Ahmedabad district first, highest-value villages next). Resumes each UTC day. |
| A14 | CAG Gujarat stamp duty audit | EXTRACTED | (2026-11-26) Chapter PDF text extracted (32 sections). |
| A15 | Maharashtra IGR mortgage-deed stats | DEAD | TLS certificate fails verification. |
| A16 | Maharashtra IGR registration stats | DEAD | Same host, same certificate failure. |
| A17 | Gujarat IGR monthly registrations | NOT FOUND | Haiku: GARVI has no statistics pages; igr.gujarat.gov.in does not resolve. GARVI's daily-data page (FrmDailyData_New.aspx) is behind a CAPTCHA. Annual totals appear only in CAG PDFs and press reports. High priority, still a gap: needs a human decision (RTI request or a vendor). UPDATE 2026-11-26: the GARVI dashboard loads in a normal Chrome with no CAPTCHA (it only blocked our scripted client). It gives CUMULATIVE totals since 1 Apr 2024 (5,132,800 registrations received), not monthly. Also extracted from GARVI's public downloads: SRO office to village map (20,164 villages, 298 offices) and the e-stamping rules text. The market-value rules PDF is a scanned image (needs OCR via Qwen). Property search and Index-2 pages hold personal data and are not collected. |
| A18 | Census 2011 houses and amenities | PARTIAL | (2026-11-26) HL-01 Gujarat table (households by house condition, 115 rows state/district/town) extracted; other Census tables not yet. |
| A19 | DataMeet maps | EXTRACTED | (2026-11-26) 26 Gujarat districts (2011 boundaries) as GeoJSON plus a table with bounding boxes; CC BY 4.0 attribution carried in meta. |
| A20 | Geofabrik India (OpenStreetMap) | DEFERRED | (2026-11-26) The 212 MB Western Zone PBF download hit my own size cap after 15 min on the slow VPN (cap option was not wired: fixed). Overpass API queries for Ahmedabad/Surat/Vadodara/Rajkot/Gandhinagar timed out or returned 502. Retry later, or download the PBF with a 300 MB limit and parse it. |
| A21 | Bhuvan (ISRO) | REACHABLE | Home loads; boundary downloads need registration and have terms to read. |
| A22 | MoSPI | EXTRACTED | (2026-11-26) MoSPI CPI press releases (June and October 2026) saved as page text; June housing inflation 2.10%. Urban housing series not extracted. |
| A23 | Gujarat Open Data portal | DEAD | ogd.gujarat.gov.in does not resolve. |
| A24 | Indiastat Gujarat housing | PAID | Page loads; the data is commercial (price unknown). |

## B. Private, research, third-party and builder (33)

| # | Source | Status | Evidence and next step |
|---|---|---|---|
| B1 | Knight Frank India Real Estate H1 2026 | EXTRACTED | (2026-11-26) Knight Frank India office and residential H1 2026 PDF (100 pages) saved as text; Ahmedabad: H1 sales 9,581 units, QTS 8.1 quarters (pages 5, 6, 15). Replaces the dead link. |
| B2 | Knight Frank Affordability Index | NOT CHECKED | Same research site. |
| B3 | Cushman and Wakefield Ahmedabad MarketBeat | EXTRACTED | (2026-11-26) MarketBeat page text extracted (8 sections). |
| B4 | Anarock research | DEAD | /research returns 404; site is up, report page differs. |
| B5 | PropEquity | REACHABLE | Home loads; primary reports not found. |
| B6 | PropTiger Real Insight Q3 2025 | REACHABLE | PDF probe hit a VPN proxy hiccup (503); retry. |
| B7 | MagicBricks PropIndex | NOT CHECKED | We crawl MagicBricks listings (sale, rent, commercial); the PropIndex publications are separate and not collected. |
| B8 | 99acres Insite reports | BLOCKED | 99acres returns 403 Access Denied. |
| B9 | Square Yards rates and research | EXTRACTED | (2026-11-26) Ahmedabad rates: 9 tables, 126 cells. |
| B10 | NoBroker rate blog | DEAD | HTTP 410 Gone. |
| B11 | NoBroker rent reports | DEAD | NoBroker has no Gujarat listings; no rent reports located. |
| B12 | CREDAI | EXTRACTED | (2026-11-26) CREDAI CREMatrix Developer Sentiment Survey 2026 (national), 44 pages of text. |
| B13 | JLL India research | NOT CHECKED | |
| B14 | CBRE India research | NOT CHECKED | Earlier note: CBRE serves a bot challenge. |
| B15 | Colliers India research | NOT CHECKED | Earlier note: bot challenge. |
| B16 | Savills India research | NOT CHECKED | |
| B17 | CRISIL, ICRA, India Ratings | NOT CHECKED | |
| B18 | HexaHome | EXTRACTED | (2026-11-26) Rate-trends table (16 cells). |
| B19 | Housing.com Ahmedabad | BLOCKED | 406 "Security Alert" bot protection. UPDATE 2026-11-26: loads in the owner's normal Chrome (21,268+ Ahmedabad flats, cards show price, price per sq ft, area, locality, possession). Trial through the US VPN with the headless browser (1 request) was BLOCKED, so the source is stopped. The Indian-IP trial (owner-approved) was ALSO BLOCKED; source stopped on both routes. Only a normal Chrome session loads it (30 cards per page readable from the page, but the browser tool returns about 1,000 characters per call and cannot save files, so a bulk Chrome-session collection is impractical): left uncollected, MagicBricks and Square Yards already cover Gujarat. |
| B20 | Houzekart, Propyaar, Housivity | NOT FOUND | Haiku: Housivity is Gandhinagar-focused, Propyaar has no Ahmedabad page, Houzekart shows only a tracking page. |
| B21 | Kaggle India housing datasets | REACHABLE | Search page loads; dataset downloads need a Kaggle login. Licences to check. |
| B22 | PyPI india-housing-datasets | REACHABLE | PyPI showed a client-challenge page to our client; the package could be installed with pip instead. Provenance unknown. |
| B23 | Zenodo record | REACHABLE | Page loads (a machine-learning house-price paper); contents not checked. |
| B24 | Google Trends | REACHABLE | Page loads; needs a trends client or API; not collected. |
| B25 | Wikidata | EXTRACTED | (2026-11-26) 243 Gujarat settlements with population (31) and coordinates (221), CC0. |
| B26 | Wikipedia (Ahmedabad Metro) | EXTRACTED | (2026-11-26) Ahmedabad Metro text extracted (17 sections). |
| B27 | Adani Realty | COVERED | 35 Gujarat project pages, 5 with a quoted price; refreshed daily. |
| B28 | Other Gujarat builders (Goyal, Shivalik, Sun, Godrej, Savvy, Applewoods, Rajhans) | DEFERRED | (2026-11-26) Haiku found only Godrej has an official listing page; the rest are aggregator pages (Square Yards, Housing, Housiey), whose projects our Square Yards crawl already reaches. Godrej's page loads but its static HTML shows no prices (data is script-loaded): needs the browser renderer and a per-site adapter, low value. |
| B29 | GujRERA project registry | PARTIAL | Same as A11. |
| B30 | GRI Institute | BLOCKED | Cloudflare "Attention Required" 403. |
| B31 | Ahmedabad Metro phases (pmindia.gov.in) | BLOCKED | 403 Access Denied to our client. |
| B32 | Developer and broker blogs (Sobha) | REACHABLE | Loads; commentary only, low value. |
| B33 | Paid data vendors | PAID | PropStack is blocked by Cloudflare; Liases Foras loads (sales contact needed). Evaluate with sample data requests. |

## Beyond the list (already collected)

MagicBricks sale 15,104, rent 13,091 and commercial 4,260 listings; Square Yards 5,495; PropTiger 174; IndiaProperty 150; AUDA notices 14; DeshGujarat news 11.

## Counts

EXTRACTED (reference files, 2026-11-26) 16, COVERED 2, PARTIAL 4 (A11, A13, A18, B29), REACHABLE 11, DEFERRED 1, BLOCKED 6, CAPTCHA 1 (GARVI daily data), DEAD 10, PAID 4, NOT FOUND 3, NOT CHECKED 8.
