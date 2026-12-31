# 01 - Private public-listing portals: vetted candidate sources (Gujarat)

Research date: 2026-11-20. Method: web searches plus one robots.txt fetch per site (and a few homepages). Nothing was crawled at scale; no logins, no CAPTCHA contact.

Conventions
- Type label: ASKING = advertised price (not a transaction). REGISTRY = government record of record. AUCTION = reserve price (not a market price). REPORT = broker research, aggregate only.
- "UNVERIFIED" means I could not confirm it. Common causes: our fetch tool received 403/401/406 or a TLS error (this is itself a weak anti-bot signal for the site, not proof of a rule), or the ToS text was not retrievable.
- ToS stance: I could not read the actual Terms pages for most sites. Where marked "per third-party", it comes from vendor/scraper-marketing pages and is not authoritative. Legal review of ToS is required before any crawl (contract risk exists even when robots.txt allows).
- Contact info (phones/emails): in general, big portals gate owner/agent numbers behind a login/OTP "Contact" action. I did not test this; marked UNVERIFIED unless noted. Project policy recommendation: do not collect personal phone/email at all; store listing ID plus URL only.

## Summary table

| # | Site | Type | Delivery (best evidence) | robots.txt verdict | Anti-bot | Priority |
|---|------|------|--------------------------|--------------------|----------|----------|
| 1 | 99acres | ASKING | JS-heavy, XHR (UNVERIFIED) | UNVERIFIED (403 to our fetch) | Yes, 403 on plain fetch; likely WAF | P1 (high risk) |
| 2 | MagicBricks | ASKING | JS-heavy, XHR (UNVERIFIED) | UNVERIFIED (fetch refused) | Likely | P1 (high risk) |
| 3 | Housing.com | ASKING | Server HTML + JSON (listing pages exist as static-looking URLs) | UNVERIFIED (406) | Akamai per third-party | P1 (high risk) |
| 4 | NoBroker | ASKING (owner-direct) | JS/API; /api/ paths disallowed | Disallows /api/, /property/listing/, /profile/; no crawl-delay | UNVERIFIED | P2 |
| 5 | Square Yards | ASKING | Server HTML (sale/rent pages indexable) | Disallows search/filter/sort, price-trend, compare; sitemaps listed; blocks Yandex | UNVERIFIED | P1 |
| 6 | PropTiger | ASKING (new projects) | UNVERIFIED | Disallows /project/, /city/, /locality/, /builder/, /listing/, /property/ (all key pages); several bots blocked | UNVERIFIED | P3 (blocked by robots) |
| 7 | CommonFloor | ASKING | UNVERIFIED | Disallows search/listing paths; blocks CCBot, Bing, Amazonbot, Applebot; Claude-User allowed | UNVERIFIED | P3 |
| 8 | Makaan | ASKING | UNVERIFIED | UNVERIFIED (403) | Likely | P3 |
| 9 | Quikr Homes | ASKING | UNVERIFIED | Header says automated access needs permission; blocks CCBot, Semrush | UNVERIFIED | P3 |
| 10 | OLX India (property) | ASKING | JSON API exists but /api/ disallowed | Content-Signal ai-train=no, search=yes; /api/ disallowed; blocks many bots | UNVERIFIED | P3 |
| 11 | Sulekha property | ASKING | UNVERIFIED | Any URL with query string blocked for generic bots; GPTBot/ClaudeBot etc. allowed by default | UNVERIFIED | P3 |
| 12 | IndiaProperty | ASKING | UNVERIFIED | Disallow: / for generic bots and most named bots | UNVERIFIED | Exclude |
| 13 | PropertyWala | ASKING | UNVERIFIED | Blocks AI training crawlers (GPTBot, ClaudeBot, CCBot); /handler/ /user/ /click/ disallowed | UNVERIFIED | P3 |
| 14 | RealEstateIndia | ASKING (agent listings) | Server HTML (.htm / .php) | Light: only /myaccount/, /search.php and a few; sitemap index | UNVERIFIED | P2 |
| 15 | Ghar.tv | ASKING (0% brokerage) | Server HTML (static paginated URLs seen) | Search/listing .php endpoints disallowed; static resale pages not obviously disallowed; no sitemap | UNVERIFIED | P2 |
| 16 | 1acre.in | ASKING (land, verified) | Next.js; /_next/data and *.json disallowed | Crawl-delay 10; dashboard/map/json disallowed; sitemap index; no AI rules | UNVERIFIED | P1 (land) but ToS forbids automation |
| 17 | Nestoria India | ASKING aggregator | UNVERIFIED | UNVERIFIED (401) | UNVERIFIED | P3 |
| 18 | Mitula India | ASKING aggregator | UNVERIFIED | UNVERIFIED (401) | UNVERIFIED | P3 |
| 19 | OwnPetz / HexaHome | ASKING classifieds | UNVERIFIED | UNVERIFIED (not fetched) | UNVERIFIED | P3 |
| 20 | CommercialSquare | ASKING (commercial) | UNVERIFIED | UNVERIFIED (fetch failed) | UNVERIFIED | P3 |
| 21 | Anarock (public site) | ASKING/project pages | UNVERIFIED | Allow all; sitemap listed | UNVERIFIED | P2 |
| 22 | BAANKNET | AUCTION | UNVERIFIED (public browse likely, registration needed to bid) | Allow all, empty Disallow, no sitemap | UNVERIFIED | P1 (auctions) |
| 23 | CityAir.in (DRT/auction aggregator) | AUCTION | Server HTML (per-notice pages) | Allow all; sitemap.xml | UNVERIFIED | P2 |
| 24 | eBkray | AUCTION | UNVERIFIED | UNVERIFIED (domain ebkray.in did not resolve; correct domain unknown) | UNVERIFIED | P3 |
| 25 | IBAPI | AUCTION | UNVERIFIED | UNVERIFIED (site returned error page) | UNVERIFIED | P3 |
| 26 | GIDC (gidc.gujarat.gov.in) | AUCTION/ALLOTMENT | PDF notices + e-auction portal | UNVERIFIED (not fetched) | UNVERIFIED | P1 (industrial) |
| 27 | GujRERA | REGISTRY | Gov portal | UNVERIFIED | UNVERIFIED | P1 (supply/launch ground truth; separate doc) |
| 28 | Broker research (Cushman, Savills, Knight Frank, CBRE) | REPORT | PDF/HTML | UNVERIFIED | UNVERIFIED | P2 (context only) |
| 29 | Builder sites (15) | ASKING/project | Mostly server HTML (WordPress) | See builder table | UNVERIFIED | P2 |

Not covered / dropped: no Gujarati-language property portal was found (searches returned only English-interface sites). Justdial/Google Maps directories: not researched; low relevance for listing prices.

## Per-site notes

### 1. 99acres - https://www.99acres.com
- Data (expected, UNVERIFIED): price, area, BHK, locality, project, builder, posted date, possession status, photos.
- robots.txt: our fetch got HTTP 403. UNVERIFIED.
- ToS: not retrievable. A vendor blog claims portal ToS prohibit scraping (third-party, unverified). Assume prohibited.
- Anti-bot: 403 to a plain request suggests WAF. Multiple commercial scraper vendors advertise 99acres extraction, implying that it is technically protected.
- Contact info: UNVERIFIED (typically login/OTP gated).
- India-IP-only: UNVERIFIED.
- Volume: UNVERIFIED. Likely largest inventory for Gujarat after Housing.com.
- Priority P1 for coverage, but highest legal/technical risk. Prefer licensed/partner data if the project can get it (the portals run partner APIs for brokers/developers, per a third-party guide).
- Risk: high. Do not circumvent blocks.

### 2. MagicBricks - https://www.magicbricks.com
- Data: same shape as above (UNVERIFIED).
- robots.txt: fetch tool refused the host. UNVERIFIED.
- ToS: per third-party scraper listings, terms forbid robots/spiders/automated extraction without written consent. Unverified; official text not read.
- Anti-bot: UNVERIFIED. Contact gating: UNVERIFIED. Volume: UNVERIFIED.
- P1 for coverage; high risk. Same stance as 99acres.

### 3. Housing.com - https://housing.com
- Data: price, area, BHK, locality, project, builder, listing ID (rid in URL), "last updated" date, possession, owner/agent type, photos. One snapshot said Gujarat had 9077+ new projects, 21055+ resale projects, 8607+ owner properties (stale, dated). Ahmedabad: 1583+ ready, 3169+ under construction, 2795+ resale projects. Dholera, GIFT City, Shela, Bopal, commercial (including pre-leased filter) pages exist.
- Delivery: listing URLs look server-renderable (/buy-...-rid-NNN). Evidence only from search results.
- robots.txt: HTTP 406 to our fetch. UNVERIFIED.
- ToS: official text not retrieved. Assume automated access prohibited.
- Anti-bot: a scraper vendor claims Akamai Bot Manager (third-party, unverified).
- Contact info: UNVERIFIED. Many listings are sponsored; some show "null sqft" (data quality issue). Last-updated dates in 2024-2025 on some pages: staleness risk.
- Priority P1; high risk.

### 4. NoBroker - https://www.nobroker.in
- robots.txt (fetched): wildcard only. Disallows /api/ (v1-v5), /property/listing/, /profile/, /user/, /static/, /search-hs, admin/CMS paths; no crawl-delay; no AI-specific rules; sitemap https://www.nobroker.in/sitemap/sitemap_index.xml.
- Data: owner-direct rentals/sales (UNVERIFIED for fields). Gujarat presence: UNVERIFIED (NoBroker is strongest in metro cities; Ahmedabad coverage likely thin).
- Note: its public property pages sit under paths we cannot confirm; /property/listing/ is disallowed.
- Priority P2 for rentals; low Gujarat volume expected (UNVERIFIED).

### 5. Square Yards - https://www.squareyards.com
- robots.txt (fetched): disallows search/filter/sort URLs (/resale/search*, /rental/search*, /search?*, sort=), analytics tools (heatmap, price_trends, compare), /realty/*, /gallery/*; fully blocks YandexBot; no crawl-delay; no AI rules. Sitemaps: sitemap-index.xml, sale-index.xml, rent-index.xml.
- Data: commercial and residential sale pages with "last updated" dates (a Vaishnodevi Circle page showed Jun 30, 2026). Sitemaps are the polite entry point.
- Delivery: server-rendered pages implied by indexed URLs (UNVERIFIED). Apify actors exist (third-party).
- ToS, contact gating, anti-bot, volume: UNVERIFIED.
- Priority P1: most crawl-permissive of the big portals (sitemaps explicit, no AI bot blocks), provided we obey the disallows and read ToS first.

### 6. PropTiger - https://www.proptiger.com
- robots.txt (fetched): disallows /project/*, /city/*, /locality/*, /builder/*, /listing/*, /property/ etc., which are the pages we would need. Blocks AhrefsBot, MJ12, PetalBot, DataForSeoBot, proximic. Yandex crawl-delay 10. Sitemaps and an RSS feed exist (https://www.proptiger.com/feed/rss-feed.xml), secure-sitemap-index.xml.
- Verdict: robots essentially closes the listing pages. P3. Same company family as Housing.com/Makaan (REA India): UNVERIFIED but likely shared ToS.

### 7. CommonFloor - https://www.commonfloor.com
- robots.txt (fetched): disallows search paths, /location-listing/*, /property-listing-public/*, /project-search*; blocks CCBot, Amazonbot, Applebot, Bingbot, Yandex, many others; Claude-User, ChatGPT-User, Perplexity-User explicitly allowed. Sitemap index listed.
- Gujarat volume: UNVERIFIED (CommonFloor is south-India-centric). P3.

### 8. Makaan - https://www.makaan.com
- robots.txt: 403 to our fetch. UNVERIFIED. Part of REA India group (with Housing.com/PropTiger). P3.

### 9. Quikr Homes - https://www.quikr.com
- robots.txt (fetched): header comment says automated access requires express permission and crawling is allowed only for search engines (paraphrase). Blocks many bots incl. CCBot, Semrush. Disallows /PostAd, /MyQuikr, /view-ad etc.
- Verdict: explicit anti-automation statement. P3. Listings are mostly owner/broker classifieds; volume UNVERIFIED.

### 10. OLX India - https://www.olx.in
- robots.txt (fetched): /api/ disallowed; blocks Amazonbot, CCBot, Bytespider, Yandex, many; Content-Signal: search=yes, ai-input=yes, ai-train=no; sitemap index https://www.olx.in/sitemapindex.xml.
- Note: ai-train=no is an explicit signal against data used for training. Property category is small and noisy. P3.

### 11. Sulekha (property) - https://www.sulekha.com
- robots.txt (fetched): generic bots blocked from any URL with a query string, internal APIs/AJAX, legacy sections; named search/AI bots allowed by default; sitemap index listed.
- Property inventory in Gujarat: UNVERIFIED, likely small. P3.

### 12. IndiaProperty - https://www.indiaproperty.com
- robots.txt (fetched): wildcard Disallow: / (plus many named bots blocked, Googlebot restricted to /sitemapindex/). Sitemap line is commented out.
- Verdict: closed to crawlers. Exclude.

### 13. PropertyWala - https://www.propertywala.com
- robots.txt (fetched): disallows /handler/, /user/, /payment/, /click/, /redirect/. Blocks GPTBot, ClaudeBot, CCBot, Bytespider, Google-Extended, Applebot-Extended, meta-externalagent. Allows search-style AI agents on the rest. No sitemap listed.
- Has Ahmedabad / SG Highway area pages with office listings (seen in search). Volume UNVERIFIED. P3.

### 14. RealEstateIndia - https://www.realestateindia.com
- robots.txt (fetched): single wildcard group; blocks /myaccount/, /search.php, a handful of scripts; no crawl-delay; no AI rules; sitemap index https://www.realestateindia.com/sitemap_index.xml.
- Data: broker/agent listings; Gujarat pages exist (e.g., Gandhinagar farm land). Older, long-tail broker inventory. Contact info likely shown (broker site): UNVERIFIED. P2; useful for farm land / commercial long tail, with duplicate risk.

### 15. Ghar.tv - https://www.ghar.tv
- robots.txt (fetched): disallows .php search/listing/paging endpoints, /dashboard.php, /postyourproperty.php, /secreal/ and all PDFs; no AI rules; no sitemap listed.
- Data: Ahmedabad resale/ready-to-move (3,512-3,540 ready-to-move flats reported), commercial SG Highway page (mostly a requirement form). Tags: RERA, Verified, 0% brokerage.
- Gujarat-focused; a rare local portal. P2. Pagination appears via static paths, which are not named in the disallow list (inference). ToS UNVERIFIED.

### 16. 1acre.in - https://1acre.in
- Data: verified land and plots; 358 verified lands/plots in Gujarat (284 lands, 74 plots) at time of search; per-mandal pages. Farm/agri land is the strongest niche. Also 2Bigha app (separate, app-first).
- robots.txt (fetched): crawl-delay 10; disallows /dashboard/, /map/, /@*, /_next/data/, any .json, /map-upload/; sitemap https://1acre.in/sitemap-index.xml; blocks AhrefsBot, SemrushBot, MJ12bot; no AI rules.
- ToS: a search snippet states its terms strictly prohibit automated extraction (third-party summary; official page not read). Conflict: robots permits, ToS forbids. Treat as prohibited unless permission is obtained.
- P1 for land by value, but only with written permission. Low volume (hundreds), so manual/permissioned access is feasible.

### 17-18. Nestoria India / Mitula India
- Aggregators: Nestoria showed 1,705 Gujarat land listings; Mitula weak for Gujarat land. Both returned 401 to our fetch for robots.txt: UNVERIFIED. Aggregators re-publish other portals' listings (duplicates, and upstream ToS applies). P3.

### 19. OwnPetz and HexaHome
- OwnPetz (Gujarat land/plots category) and HexaHome (self-described Gujarat verified listings): not fetched; a search warned HexaHome is a low-quality source. UNVERIFIED. P3.

### 20. CommercialSquare - https://www.commercialsquare.com
- robots.txt fetch failed. Everything UNVERIFIED. Gujarat commercial volume unknown. P3 (verify manually).

### 21. Anarock - https://www.anarock.com
- robots.txt (fetched): Allow all, sitemap https://www.anarock.com/sitemap.xml, no AI rules.
- Public site is project-led (new launches/market pages). ToS UNVERIFIED. P2 for new-launch/project metadata.

### 22. BAANKNET (bank auctions) - https://www.baanknet.com
- Platform for bank NPA auctions (residential, commercial, agricultural, industrial). Homepage shows listings and a state filter without login; bidding needs buyer registration (from homepage text). Gujarat bank notices (e.g., Canara Bank, Morbi industrial) reference BAANKNET.
- robots.txt (fetched): empty Disallow, no sitemap, no crawl-delay, no bot rules.
- Terms: Terms/Privacy pages exist; text not read. UNVERIFIED.
- Label: AUCTION (reserve price, EMD, auction date) - never mix with ASKING.
- P1 for industrial/land distress supply. Low-rate, polite crawling plausible; confirm ToS first.

### 23. CityAir.in (auction notice aggregator)
- Per-notice pages for DRT/bank auctions in Gujarat (Detroj, Sanand, Kalol, Gondal, Surat) with reserve price, EMD, date; many reference BAANKNET.
- robots.txt (fetched): Allow all; sitemap https://cityair.in/sitemap.xml.
- Third-party republisher: accuracy and staleness risk (e.g., a listing dated 2025 still shown). Use as discovery, verify against BAANKNET/bank notice. P2.

### 24-25. eBkray and IBAPI
- eBkray: ebkray.in did not resolve from our fetcher; correct domain UNVERIFIED. IBAPI (ibapi.in): returned a site error page; robots UNVERIFIED. Revisit manually. P3.
- DRT/NCLT liquidation e-auctions: not researched beyond the above (liquidator/eauction sites vary). UNVERIFIED.

### 26. GIDC - https://gidc.gujarat.gov.in
- Official channel for industrial plots/sheds: allotment on application in normal estates; public e-auction in saturated estates. Notices (PDFs) list sheds/plots by region (Ankleshwar, Panoli, Surat, Vapi, Vatva, Bhuj etc.) with reserve prices. GIDC states no third party/agency is authorized for allotment (paraphrase).
- Found no private marketplace for GIDC shed resale/rent; private resale shows up on Housing.com/99acres/IndiaMART-type sites (UNVERIFIED).
- Label: AUCTION/ALLOTMENT price, not market. robots.txt not fetched: UNVERIFIED. P1 for industrial land price anchors.

### 27. GujRERA - https://gujrera.gujarat.gov.in
- Registry of registered projects (13,834 reported by a third-party at some date). Public project search exists per guides; menu paths unconfirmed. Third-party aggregator: Landeed. Label REGISTRY for project existence/status, not price. Details belong in the registry doc, not this file. robots/ToS UNVERIFIED.

### 28. Broker research pages
- Cushman & Wakefield Ahmedabad MarketBeat (Q3 2026 office: ~0.23 MSF leasing, 0.68 MSF supply, rents +4% YoY; H1 2026 warehousing 1.8 MSF; Kheda, Changodar, Sanand active). Savills H1 2026 Ahmedabad industrial (absorption 1.2 mn sq ft; vacancy 12.6%). Knight Frank H1 2026 warehousing report (PDF). CBRE only Q3 2025 India industrial seen. JLL and Colliers Ahmedabad pages: not found.
- Label: REPORT (aggregates). Fetch manually per quarter; no crawl needed. Copyright applies. P2.

## Builder (developer) own sites - top ~15 Gujarat developers

Selection is based on search-result directory lists (Housing.com, BankBazaar, Aurum PropTech), which are not authoritative rankings. Verify via GujRERA. Project pages give launch/status/price-from (ASKING) directly from the source.

| Developer | City focus | Site | robots.txt result |
|-----------|-----------|------|-------------------|
| Adani Realty (Shantigram, Pratham) | Ahmedabad | adanirealty.com | Only /sitecore/ blocked; sitemap.xml |
| Shivalik Group | Ahmedabad | shivalikgroup.com | Blocks /search/, /api/, query patterns (?search=, ?filter=, ?sort=); sitemap.xml |
| Safal / HN Safal | Ahmedabad | safalgroup.com | Only /wp-admin/ blocked; sitemap_index.xml |
| Goyal & Co. | Ahmedabad | goyalco.com | Only /wp-admin/ blocked; sitemap_index.xml |
| Sun Builders (Sun Buildcon Gujarat LLP) | Ahmedabad (plots, resi, commercial) | sunbuilders.in | No disallows; sitemap.xml |
| Ganesh Housing | Ahmedabad | ganeshhousing.com (www host has a cert mismatch) | Only /404/ blocked; sitemap.xml |
| Arvind SmartSpaces | Ahmedabad | arvindsmartspaces.com | Blocks /dashboard/, /blog; some assets; sitemap.xml |
| Rajyash Group | Ahmedabad | rajyashgroup.com | No disallows; sitemap_index.xml |
| Bakeri Group | Ahmedabad | UNVERIFIED (domain not checked) | UNVERIFIED |
| Pacifica | Ahmedabad | UNVERIFIED | UNVERIFIED |
| Parshwanath Corporation | Ahmedabad | UNVERIFIED | UNVERIFIED |
| Applewood | Ahmedabad (SG Hwy) | UNVERIFIED | UNVERIFIED |
| Savvy Group | Ahmedabad | UNVERIFIED (www.savvygroup.in returned 404) | UNVERIFIED |
| Rajhans / Raghuvir / Manidhara / Hindva / White Wings / Shreepad | Surat | UNVERIFIED (names only, from directories) | UNVERIFIED |
| Vadodara and Rajkot developers | - | Not identified; no developer names surfaced for Rajkot. Gap to fill. | - |

Notes: Developer sites are typically WordPress or Next.js with sitemaps; per-project pages and RERA numbers are the useful fields. Price shown is usually "starting from" or "on request" (ASKING, sparse). Vishwanath, Gala and Shree Siddhi were requested but did not surface in search; UNVERIFIED. Also check each site's ToS and contact-form policy before use; do not harvest enquiry or personal data.

## Public APIs, sitemaps, RSS (what was confirmed)
- Sitemaps listed in robots.txt: NoBroker, Square Yards (3), PropTiger (many + RSS feed), CommonFloor, OLX, Sulekha, 1acre, RealEstateIndia, CityAir, Anarock, Adani, Shivalik, Safal, Goyal, Sun, Ganesh, Arvind, Rajyash.
- RSS: only PropTiger https://www.proptiger.com/feed/rss-feed.xml seen (note PropTiger disallows /feed? Not listed; Square Yards disallows /feed*).
- Public documented APIs: none found. Partner/broker APIs reportedly exist at MagicBricks and 99acres (third-party claim, UNVERIFIED); NoBroker disallows its /api/ paths in robots.txt.

## Red flags (robots.txt and ToS)
- Closed or near-closed by robots.txt: IndiaProperty (Disallow: /), PropTiger (key listing paths), CommonFloor (search/listing paths).
- Explicit anti-automation or AI language: Quikr (permission statement in robots header), OLX (ai-train=no), PropertyWala (blocks GPTBot/ClaudeBot/CCBot), 1acre (ToS prohibits automation per search snippet; robots permits with crawl-delay 10).
- Could not read robots.txt: 99acres (403), MagicBricks (tool refused), Housing.com (406), Makaan (403), Nestoria (401), Mitula (401), CommercialSquare (failed), eBkray (no DNS), IBAPI (error page).
- ToS text was not read for any site. Third-party claims suggest 99acres, MagicBricks, Housing.com forbid scraping; treat as UNVERIFIED but assume yes.

## Recommended crawl order (if approved after ToS review)
1. Government/registry and auction sources: GujRERA (separate doc), BAANKNET (plus CityAir for discovery), GIDC notices.
2. Square Yards via sitemaps at low rate (obey disallows); Anarock and builder sites via sitemaps.
3. Ghar.tv and RealEstateIndia for local long tail.
4. 99acres / MagicBricks / Housing.com: only via licensed/partner data or written permission; do not attempt to bypass blocks.
5. 1acre: seek written permission (low volume).

## Not verified (summary)
Actual ToS text of every site; robots.txt for 99acres, MagicBricks, Housing.com, Makaan, Nestoria, Mitula, CommercialSquare, eBkray, IBAPI, GIDC, GujRERA; contact-info gating; India-IP-only behavior (not tested for any site); per-city Gujarat listing volumes (only Housing.com, Ghar.tv, 1acre, Nestoria snapshots seen); CommercialSquare, eBkray domain, several builder domains.
