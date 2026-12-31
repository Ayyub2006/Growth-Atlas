# Context data sources: infrastructure, market, macro, geography, demand, trust

Researched 2026-11-20. Method: web searches plus ONE robots.txt request per site (polite UA). No crawling, no logins, no captcha handling.
Verdict legend: OK = robots allows general crawling; PARTIAL = some paths blocked; BLOCK = Disallow all; WAF = request blocked (403/418, robots not readable, treat as not permitted to automate); NONE = no robots.txt (404); ERR = unreachable.
"UNVERIFIED" = not confirmed by this research (from background knowledge or a search snippet only).
Reuse default for all news/report sources: store headline + URL + date + our own paraphrased tags; no full-text copying; quote at most 15 words.

## Summary table

| # | Source | Label | Delivery | robots | Priority | Red flag |
|---|--------|-------|----------|--------|----------|----------|
| 1 | OpenStreetMap / Geofabrik / Overpass | GEO | bulk PBF, API | OK (osm.org asks to use bulk, not scrape); Overpass: /api/ disallowed for bots; Geofabrik NONE | P1 | ODbL share-alike and attribution |
| 2 | data.gov.in (All-India Pincode Directory, GODL) | GEO / MACRO | API (key), CSV | UNVERIFIED (not fetched) | P1 | API key needed |
| 3 | DataMeet / Census ward + district boundaries | GEO | bulk download | UNVERIFIED | P1 | Licence varies per layer |
| 4 | Bhuvan (NRSC/ISRO) | GEO | WMS/WFS, portal | NONE (404) | P2 | Registration for many layers; terms UNVERIFIED |
| 5 | Survey of India | GEO | portal | ERR (500) | P3 | Restricted open-series maps; terms UNVERIFIED |
| 6 | Wikipedia / Wikidata pageviews API | DEMAND | REST API | OK | P1 | Must send compliant User-Agent; new 2026 rate tiers |
| 7 | Google Trends | DEMAND | web UI (explore disallowed), API alpha (application) | PARTIAL: /trends/explore? disallowed | P2 | No scraping of explore; alpha API by application only |
| 8 | Reddit (r/ahmedabad, r/surat, r/India) | DEMAND | official API | BLOCK (Disallow all) | P3 | Public Content Policy restricts use; do not scrape |
| 9 | NHAI | INFRA | HTML, PDF | NONE (404) | P1 | Tender pages are PDF-heavy |
| 10 | MoRTH | INFRA | HTML, PDF | PARTIAL/UNVERIFIED (returned SPA HTML) | P2 | JS app, robots unclear |
| 11 | Gujarat Metro Rail (GMRC, Ahmedabad) | INFRA | HTML | NONE (404) | P1 | none known |
| 12 | Surat Metro Rail | INFRA | HTML | OK (Allow /) | P1 | none known |
| 13 | NHSRCL (bullet train) | INFRA | HTML, PDF | NONE (404) | P1 | none known |
| 14 | AAI (airports) | INFRA | HTML, PDF | BLOCK (Disallow /) | P3 | Do not automate; read manually |
| 15 | Gujarat Maritime Board (gmbports.org) | INFRA | HTML | ERR (unreachable) | P2 | Site flaky |
| 16 | Dholera SIR (dholera.gujarat.gov.in) | INFRA | HTML, PDF | OK (sitemap offered) | P1 | none known |
| 17 | GIFT City (giftcity.co.in) | INFRA / INDEX | HTML, PDF | WAF (Cloudflare challenge) | P2 | Bot challenge; do not bypass |
| 18 | PIB (pib.gov.in) incl. RSS | NEWS / INFRA | HTML, RSS | UNCLEAR (non-standard robots page) | P1 | Govt content, attribute |
| 19 | Gujarat Information Dept / GIL / Vibrant Gujarat | INFRA / MACRO | HTML, PDF | UNVERIFIED (not fetched) | P1 | none known |
| 20 | CWG 2030 / Olympics 2036 official pages | INFRA | HTML | UNVERIFIED | P2 | Fast-moving, check dates |
| 21 | DeshGujarat | NEWS | RSS (UNVERIFIED), HTML | PARTIAL (search/staging blocked) | P1 | Headline+link only |
| 22 | Divya Bhaskar | NEWS | Google News sitemap, HTML | OK; GPTBot/CCBot blocked | P1 | AI-training bots blocked; terms UNVERIFIED |
| 23 | Gujarat Samachar | NEWS | HTML | OK (Allow /, /api/ blocked) | P2 | Do not use /api/ |
| 24 | Sandesh | NEWS | sitemap.xml | OK | P2 | none known |
| 25 | Times of India (Ahmedabad) | NEWS | RSS (topic feeds, UNVERIFIED) | PARTIAL (rssarticleshow path blocked) | P1 | Syndication terms; headline+link only |
| 26 | DNA India | NEWS | HTML | WAF (403) | P3 | Blocked; skip automation |
| 27 | Business Standard | NEWS | RSS (UNVERIFIED), HTML | PARTIAL | P2 | Paywall on some content |
| 28 | Economic Times (Realty) | NEWS | RSS (UNVERIFIED) | PARTIAL | P2 | Same terms as TOI group |
| 29 | ET Infra | NEWS / INFRA | HTML, RSS (UNVERIFIED) | PARTIAL | P1 | Same group terms |
| 30 | Moneycontrol | NEWS | HTML | WAF (403) | P3 | Blocked; skip |
| 31 | Hindu BusinessLine | NEWS | RSS (UNVERIFIED) | PARTIAL; GPTBot blocked | P2 | Paywall; AI-bots blocked |
| 32 | Knight Frank India | INDEX | PDF, HTML | PARTIAL (many query paths blocked) | P1 | Report PDFs copyrighted; use headline figures only |
| 33 | JLL India | INDEX | PDF, HTML | UNCLEAR (robots URL returned homepage) | P2 | Form-gated downloads for some reports |
| 34 | CBRE India | INDEX | PDF | WAF (Cloudflare) | P2 | Read manually |
| 35 | Cushman & Wakefield | INDEX | PDF | WAF (403) | P2 | Read manually |
| 36 | Colliers India | INDEX | PDF | WAF (Cloudflare) | P2 | Read manually |
| 37 | ANAROCK | INDEX | HTML, PDF | OK (sitemap offered) | P1 | Report PDFs copyrighted |
| 38 | PropEquity | INDEX | HTML, press | ERR (unreachable on this host) | P2 | Data is commercial; public teasers only |
| 39 | Liases Foras | INDEX | HTML | PARTIAL | P3 | Core data paywalled |
| 40 | NAREDCO | INDEX | HTML | PARTIAL (standard CMS rules) | P3 | Little data |
| 41 | CREDAI Gujarat / Ahmedabad | INDEX | HTML | ERR (crediahmedabad.com unreachable) | P3 | Site URL UNVERIFIED |
| 42 | RBI (rbi.org.in, DBIE) | MACRO | HTML, XLS, API (DBIE) | WAF (418 on robots) | P1 | Automation blocked on main site; use DBIE downloads manually |
| 43 | NHB (RESIDEX, housing finance) | MACRO / INDEX | HTML, PDF | OK but Content-Signal: ai-train=no | P2 | AI-training use reserved; use for reference/analytics only, read terms |
| 44 | MoSPI | MACRO | HTML, XLS, PDF | UNCLEAR (SPA) | P2 | none known |
| 45 | Census of India | GEO / MACRO | PDF, XLS | NONE (404) | P1 | Latest census pending; 2011 base |
| 46 | DPIIT | MACRO | HTML, PDF (FDI factsheet) | OK (Allow /) | P1 | none known |
| 47 | Invest India | MACRO | HTML | OK | P2 | none known |
| 48 | Gujarat budget / Finance Dept; Gujarat Industrial Policy | MACRO | PDF | UNVERIFIED | P1 | PDFs only |
| 49 | Bank home-loan rate pages (SBI, HDFC, ICICI) | MACRO | HTML | UNVERIFIED (not fetched) | P2 | Weekly spot-check, per-bank terms |
| 50 | GST council / GSTN | MACRO | HTML, PDF | UNVERIFIED | P3 | Rates only, low volatility |
| 51 | MCA / ROC company data | TRUST | portal (login/captcha for master data) | WAF (403) | P3 | Captcha and login: do not automate |
| 52 | Gujarat RERA (gujrera.gujarat.gov.in) | TRUST | HTML portal | ERR (unreachable from this host) | P1 | Complaint and order lists name complainants (personal data) |
| 53 | NCLT / consumer-court orders | TRUST | PDF, portal | NCLT WAF (403) | P3 | Personal data in orders; captcha on e-Jagriti/NCLT (UNVERIFIED) |

## Per-source notes

Fields not repeated if identical to the defaults above. "PD" = personal data present. Update frequency is from general knowledge and UNVERIFIED unless noted.

### Geography and base layers

**1. OpenStreetMap, Geofabrik, Overpass.** https://download.geofabrik.de (India/Gujarat extract; confirm a Gujarat-level file exists: UNVERIFIED), https://planet.openstreetmap.org, https://overpass-api.de. Data: roads, POIs, boundaries, buildings, rail, metro stations. Delivery: bulk PBF (preferred), Overpass API for small queries. Robots: osm.org robots explicitly asks users to take bulk data instead of scraping; Overpass disallows /api/ for generic bots (so use only the documented interpreter with a UA and low rate, or prefer extracts). Licence: ODbL 1.0, attribution "OpenStreetMap contributors", share-alike for derived databases. Login none. PD: usernames in metadata only; strip them. Update: daily extracts. P1. Risk: ODbL share-alike applies to a combined derived database; keep OSM layers separable.

**2. data.gov.in All-India Pincode Directory.** https://data.gov.in/catalog/all-india-pincode-directory-through-webservice and a "till last month" file. Fields: office, pincode, district, state (no polygons, offices only). Licence: GODL-India (commercial reuse allowed, attribution to source; confirmed via search; verify at data.gov.in/government-open-data-license-india). API needs a free key. PD none. Update monthly. P1. Risk: pincode is a post-office delivery area, not a boundary; do not treat as polygons.

**3. DataMeet and Census boundaries.** DataMeet (GitHub/community maps) hosts Census 2011 district/sub-district/ward style shapefiles. Search did not confirm these; all UNVERIFIED. Licence differs per layer (some CC-BY, some inherited from govt). Municipal ward maps (AMC, SMC) are on civic sites as PDF/image; digitised wards sometimes appear in DataMeet or OSM. P1 for wards because micro-market joins need them. Risk: check licence per layer; boundaries become stale after delimitation.

**4. Bhuvan (https://bhuvan.nrsc.gov.in).** Land use/land cover, thematic layers, WMS. robots 404. Terms: UNVERIFIED; many downloads need free registration (login, so do not automate). P2.

**5. Survey of India (https://surveyofindia.gov.in).** Open Series Maps and administrative boundaries; robots request returned HTTP 500. Policy on map reuse UNVERIFIED. P3.

**Geocoders.** Not recommended as a collection source. Google Maps Platform terms generally forbid caching/storing geocodes beyond short limits (UNVERIFIED current text); use Nominatim only via self-hosted instance (public Nominatim usage policy forbids bulk geocoding: UNVERIFIED) or Pelias/Photon on the OSM extract. OpenFreeMap (OSM-based tiles, https://openfreemap.org) is for display, not data collection; check attribution terms (UNVERIFIED).

### Infrastructure and development timeline

**9. NHAI (https://nhai.gov.in).** Project status, tenders, press releases. HTML/PDF. robots 404 (no restrictions stated). Licence: govt site policy; attribute; paraphrase. PD low (tender contacts). Update daily to weekly. P1. Risk: status pages inconsistent; prefer press releases and tender notices as dated events.

**10. MoRTH (https://morth.nic.in).** Annual reports, project lists. robots URL returned the app shell, not a real file (UNVERIFIED). P2.

**11. Gujarat Metro Rail (GMRC), Ahmedabad and Surat.** https://gujaratmetrorail.com (robots 404). Phase 2 corridors, station openings, ridership. HTML/PDF. P1.

**12. Surat Metro Rail (https://suratmetrorail.com).** robots: Allow /, sitemap and an llms.txt policy exist (read /llms.txt before use). P1.

**13. NHSRCL (https://nhsrcl.in).** Mumbai-Ahmedabad HSR progress, station area plans. robots 404. P1. Gujarat stations (Vapi, Bilimora, Surat, Bharuch, Vadodara, Anand, Ahmedabad, Sabarmati) are key location labels.

**14. AAI (https://aai.aero).** Airport traffic statistics (Ahmedabad, Surat, Vadodara, Rajkot, Dholera airport). robots: Disallow / for all agents, so do not automate; use manual download of monthly traffic PDFs or secondary reporting. P3.

**15. Gujarat Maritime Board (gmbports.org) and Mundra/Kandla.** Port cargo statistics, new port projects. Site unreachable during this run (ERR). Adani Ports and DPA Kandla pages not checked (UNVERIFIED). P2.

**16. Dholera SIR (https://dholera.gujarat.gov.in).** DSIRDA authority: master plan, tenders, notices, investor list. robots allows, sitemap offered. P1.

**17. GIFT City (https://giftcity.co.in).** Cloudflare challenge on robots request: automated access not appropriate, do not bypass. Use press releases from PIB/GIL and manual reading. P2.

**18. PIB (https://pib.gov.in).** Union cabinet approvals (rail, highways, semiconductors), RSS by ministry (UNVERIFIED which feeds). robots page returned a non-standard HTML placeholder, so treat as no explicit restriction but poll gently. Govt press releases are generally reusable with attribution (UNVERIFIED exact notice). P1.

**19. Gujarat Information Dept, Gujarat Industrial Policy, GIL, Vibrant Gujarat.** https://gujaratindia.gov.in, https://www.vibrantgujarat.com (all URLs UNVERIFIED). MoUs, investment intent, policy PDFs. P1. Risk: MoU headline values are intent, not realised investment; label accordingly.

**20. CWG 2030 and Olympics 2036 pages.** Commonwealth Sport (thecgf.com) awarded Ahmedabad CWG 2030 (confirm status: UNVERIFIED in this run); Olympics 2036 is a bid only. Source of venue/area announcements (Sabarmati, Motera sports enclave). Official pages not fetched. P2.

### News and announcements

General: use RSS or Google-News sitemaps where offered, store headline + link + timestamp, do not copy body text. For syndicated Times Internet properties, feed terms prohibit commercial redistribution beyond headline/link (UNVERIFIED exact wording); read each feed's terms before use.

**21. DeshGujarat (https://deshgujarat.com).** Gujarat politics and development. robots blocks search and staging only. WordPress, so /feed/ likely (UNVERIFIED). P1.
**22. Divya Bhaskar.** Gujarati; Google News sitemap listed in robots; CCBot and GPTBot disallowed (signals publisher's stance against AI training; keep to headline+link). P1.
**23. Gujarat Samachar.** Gujarati; /api/ and previews disallowed. P2.
**24. Sandesh.** Gujarati; sitemap-index and top-10 sitemap listed. P2.
**25. Times of India, Ahmedabad/Surat city feeds.** Topic RSS exist (UNVERIFIED URLs); robots disallows rssarticleshow. P1 for city real-estate/infra headlines.
**26. DNA India.** 403 for robots, skip. **30. Moneycontrol.** 403, skip.
**27. Business Standard**, **28. Economic Times Realty**, **29. ET Infra**, **31. Hindu BusinessLine.** Partial robots; paywalls apply to some articles; feeds UNVERIFIED. ET Infra is the best single source for project milestones (P1).

### Market intelligence and reports

Public pages typically carry press-release summaries and gated PDFs. Store the headline figure (e.g. quarterly launches, sales, price per sq ft) with source and date; do not mirror PDFs.

**32. Knight Frank India.** https://www.knightfrank.co.in; India Real Estate and Ahmedabad market reports; robots blocks many query-style URLs; PDFs are public to read. P1.
**33. JLL India.** Some reports form-gated. P2.
**34-36. CBRE, Cushman & Wakefield, Colliers.** Bot protection returned challenge or 403, so no automated access; headline numbers can be read manually or via press coverage. P2.
**37. ANAROCK.** Public city reports and press releases with quarterly numbers; robots OK. P1.
**38. PropEquity.** Quarterly data via press; site unreachable on bare host (try www, UNVERIFIED). P2.
**39. Liases Foras.** Most data paywalled. P3.
**40. NAREDCO** and **41. CREDAI Ahmedabad/Gujarat.** Association news; little structured data. P3.

### Demand and search signals

**6. Wikipedia pageviews / Wikidata.** https://wikimedia.org/api/rest_v1/metrics/pageviews (documented; page-level daily views for e.g. "Dholera", "GIFT City"). Licence: CC0 for stats; Wikipedia text CC BY-SA. Requires descriptive User-Agent with contact; per search, 2026 rate tiers apply (unauthenticated low limit, HTTP 429 on excess; exact numbers UNVERIFIED). Low volume of Gujarat-specific pages. P1 for cheap proxy.
**7. Google Trends.** robots disallows /trends/explore?. Alpha official API (announced July 2025, by application, ~1,800 days of history, ISO 3166-2 regional breakdown); current availability UNVERIFIED. Use manual exports of a fixed keyword list ("flat in Ahmedabad", "plot in Dholera"), not scraping. P2.
**8. Reddit.** robots Disallow /; Reddit Public Content Policy restricts use. Only the official API under its data terms, if at all; do not scrape. PD present (usernames). P3.
YouTube: not evaluated (UNVERIFIED); Data API has quota and terms limiting storage of data; low priority.

### Macro and finance

**42. RBI.** Repo rate, housing price index (quarterly, Ahmedabad/major cities), DBIE bulk series. Robots request got HTTP 418 (WAF), so no scripted access to the main site; use manual DBIE downloads or republished series. P1.
**43. NHB.** RESIDEX city price indices (Ahmedabad included, UNVERIFIED current availability) and housing finance reports. robots permits search/reference use but states ai-train=no. P2.
**44. MoSPI**, **45. Census of India**, **46. DPIIT** (FDI equity by state, Gujarat share; xls/pdf; robots Allow), **47. Invest India**, **48. Gujarat budget and Industrial Policy (finance.gujarat.gov.in, UNVERIFIED)**, **49. bank rate pages** (SBI, HDFC, ICICI, Bank of Baroda: collect weekly rate cards manually or per-site check), **50. GST**. Mostly PDF/HTML, govt open reuse with attribution. Rent/yield datasets: no open source found in this run (UNVERIFIED). Industrial park occupancy: GIDC (UNVERIFIED URL) is the likely public source. Population/migration: Census 2011 and PLFS (MoSPI) are the free options.

### Developer and agent trust data

**52. Gujarat RERA (https://gujrera.gujarat.gov.in).** Per secondary guides: project registry with district/pincode filters, agent search, complaint list, judgement/order tab listing complaint number, project, complainant and respondent names. Portal unreachable from this host so robots UNVERIFIED. Aggregate per promoter only; drop complainant names (PD). P1: best trust signal. Risk: portal 2.0 relaunched Nov 2023; complaint stats in guides disagree, verify at source.
**51. MCA/ROC.** Master data requires login and captcha, robots WAF 403: do not automate; use only manually retrieved public data for specific developers. P3.
**53. NCLT and consumer commissions.** NCLT returned 403 for robots; consumer orders are on e-Jagriti (UNVERIFIED). Orders contain personal names/addresses; collect only company-level counts, no individual details. P3.

## Top picks (P1 order of value)
1. OpenStreetMap extracts (GEO base). 2. Gujarat RERA (TRUST, if portal terms allow). 3. NHAI/NHSRCL/GMRC/Surat Metro/Dholera official pages (INFRA timeline). 4. PIB + GIL/Vibrant Gujarat releases (INFRA/MACRO). 5. ANAROCK and Knight Frank public report figures (INDEX). 6. ET Infra + TOI + DeshGujarat + Divya Bhaskar via RSS/sitemaps (NEWS). 7. DPIIT/RBI/NHB series (MACRO). 8. Wikimedia pageviews + manual Google Trends (DEMAND).

## Not verified in this run
robots for data.gov.in, DataMeet, PIB specifics, GIL, Vibrant Gujarat, bank sites, RERA Gujarat, GMB, PropEquity, CREDAI; RSS URLs and syndication terms for all news sites; Google Trends API current availability; exact Wikimedia rate numbers; Reddit API terms text; geocoder terms; CWG 2030 status; Gujarat Geofabrik extract existence. Page-level terms of use were not read for any site (only robots.txt and search snippets).
