# Government / Statutory Data Sources - Gujarat Real Estate

Compiled 2026-11-20. Method: web searches plus single polite robots.txt requests only (no crawling, no captcha handling, no logins).
Caveat on robots results: the fetches came from a non-Indian tool host. A 404 means "no robots.txt served to us", which is not the same as "permission granted". 403 or timeouts are recorded as UNVERIFIED. Site terms still apply. Many search facts come from third-party blogs and are flagged UNVERIFIED where no official page was seen.

Label types: REGISTRY, STATUTORY, INDEX, INFRA, MARKET (distress/auction), CONTEXT.
Priority: P1 core, P2 useful, P3 context.

## Summary table

| # | Source | URL | Label | Delivery | Captcha/login | robots.txt | Personal data | Priority |
|---|--------|-----|-------|----------|---------------|------------|---------------|----------|
| 1 | GujRERA projects/agents/QPR/orders | gujrera.gujarat.gov.in | REGISTRY | JSON (known) + HTML | none known for getproject-details; others UNVERIFIED | 404 | Yes (promoter/agent names, phones, emails) | P1 |
| 2 | Jantri rates (GARVI / Revenue Dept) | garvi.gujarat.gov.in ; revenuedepartment.gujarat.gov.in | STATUTORY | HTML/maps, PDF | UNVERIFIED | 404 (garvi) | No | P1 |
| 3 | GARVI Index-2 / property search / EC | garvi.gujarat.gov.in ; stampsregistration.gujarat.gov.in | REGISTRY | HTML form; certified copies paid | Login/payment for copies; search UNVERIFIED | 404 | Yes (party names) | P1 (blocked in practice) |
| 4 | E-stamping Gujarat | via GARVI / SHCIL | REGISTRY | transactional | Login | n/a | Yes | P3 |
| 5 | AnyROR (7/12, 8A, VF6) | anyror.gujarat.gov.in | REGISTRY | captcha form, HTML | Captcha | 404 | Yes (owner names) | P2 (not automatable) |
| 6 | iORA | iora.gujarat.gov.in | REGISTRY | service portal | Login | UNVERIFIED | Yes | P3 |
| 7 | AUDA TP schemes / DP | auda.org.in | STATUTORY | HTML + PDF/forms | none seen | 404 | No | P1 |
| 8 | GUDA | guda.gujarat.gov.in | STATUTORY | HTML/PDF (Gujarati) | UNVERIFIED | UNVERIFIED | No | P2 |
| 9 | SUDA | UNVERIFIED (official site not confirmed) | STATUTORY | UNVERIFIED | UNVERIFIED | UNVERIFIED | No | P2 |
| 10 | VUDA | vuda.co.in (UNVERIFIED) | STATUTORY | HTML/PDF | UNVERIFIED | UNVERIFIED | No | P2 |
| 11 | RUDA | rajkotuda.com | STATUTORY | PDF drafts | none seen | UNVERIFIED | No | P2 |
| 12 | Urban Development Dept / eNagar / ODPS | udd.gujarat.gov.in ; enagar (UNVERIFIED) | STATUTORY | portal | Login | UNVERIFIED | Yes | P3 |
| 13 | AMC (BPSP, BU, property tax) | ahmedabadcity.gov.in | STATUTORY | PDF, forms, tax lookup | Tax lookup by tenement no. | cert error, UNVERIFIED | Yes (tax: owner name) | P2 |
| 14 | SMC Surat (BU list, TP notifications) | suratmunicipal.gov.in | STATUTORY | PDF/HTML | none seen | UNVERIFIED | Low | P1 |
| 15 | VMC Vadodara | vmc.gov.in | STATUTORY | HTML/PDF | UNVERIFIED | UNVERIFIED | Low | P2 |
| 16 | RMC Rajkot / GMC Gandhinagar | rmc.gov.in ; gandhinagarmunicipal.com | STATUTORY | HTML/PDF | UNVERIFIED | UNVERIFIED | Low | P3 |
| 17 | GIDC e-auction / allotment | gidc.gujarat.gov.in | MARKET/INFRA | PDF notices; bidding on nprocure | Login for bidding; PDFs open | 404 | Low (officer contacts) | P1 |
| 18 | nProcure (e-auction + tenders) | nprocure.com | INFRA | HTML, login-gated | Login/registration | UNVERIFIED (socket closed) | Low | P2 |
| 19 | GeM | gem.gov.in | INFRA | HTML | Login for most | Disallows /cgi-bin/ and /resources/ only | Low | P3 |
| 20 | Dholera SIR / DICDL / DSIRDA | dholera.gujarat.gov.in | INFRA/STATUTORY | HTML, PDF | none seen | UNVERIFIED | No | P1 |
| 21 | GIFT City / GIFTCL | giftgujarat.in | INFRA | HTML, PDF policy | none seen | UNVERIFIED | No | P2 |
| 22 | Kandla/Mundra ports, SEZ, Sanand industrial areas, GRIDC | not searched in depth | INFRA | UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED | P3 |
| 23 | NHSRCL (bullet train) | nhsrcl.in | INFRA | HTML, press PDFs | none | UNVERIFIED | No | P2 |
| 24 | GMRC (Ahmedabad/Surat metro) | gujaratmetrorail.com | INFRA | HTML (official status not retrieved) | none | UNVERIFIED | No | P2 |
| 25 | data.gov.in (OGD) | data.gov.in | INDEX/CONTEXT | CSV/JSON API with key | Free API key | 403 to us | No | P2 |
| 26 | Gujarat-specific open data / BISAG-N GIS | UNVERIFIED | CONTEXT | GIS | UNVERIFIED | UNVERIFIED | No | P3 |
| 27 | Bhuvan (ISRO NRSC) | bhuvan.nrsc.gov.in | CONTEXT | GIS tiles/WMS | Login for downloads (UNVERIFIED) | 404 | No | P3 |
| 28 | Census 2011 (ORGI NADA) | censusindia.gov.in/nada | CONTEXT | PDF, XLSX | none | UNVERIFIED | No (aggregates) | P2 |
| 29 | NHB RESIDEX | nhb.org.in | INDEX | Press-release PDFs | none | UNVERIFIED | No | P2 |
| 30 | RBI HPI / RPPI (DBIE) | data.rbi.org.in ; rbi.org.in | INDEX | Press PDF, DBIE series | none for PDFs | 418 to us | No | P1 |
| 31 | MoSPI | mospi.gov.in | INDEX | PDF, tables | none | UNVERIFIED | No | P3 |
| 32 | Gujarat Socio-Economic Review / DES | gujecostat (UNVERIFIED) | CONTEXT | PDF | none | UNVERIFIED | No | P3 |
| 33 | PMAY, Smart Cities, MoHUA | mohua.gov.in | CONTEXT | PDF, dashboards | none | UNVERIFIED | No | P3 |
| 34 | BAANKNET | baanknet.com | MARKET | HTML listings | Login for bidding; listings open | Allow all (User-agent *, empty Disallow) | Branch contacts | P1 |
| 35 | IBAPI | ibapi.in | MARKET | HTML | UNVERIFIED | Error page (UNVERIFIED) | Branch contacts | P2 |
| 36 | MCA company master data | mca.gov.in | REGISTRY | Captcha form | Captcha | 403 to us | Directors' names | P2 (not automatable) |
| 37 | GST taxpayer search | gst.gov.in | REGISTRY | Captcha form | Captcha | UNVERIFIED | Proprietor names | P3 (not automatable) |
| 38 | eCourts / NCLT / DRT | ecourts.gov.in ; nclt.gov.in | CONTEXT | Captcha forms, PDF cause lists | Captcha | UNVERIFIED | Yes (litigant names) | P3 |

## Per-source notes

### 1. GujRERA (https://gujrera.gujarat.gov.in)
- Data: project registrations (project, promoter, internal and external developers per the known endpoint), agents, complaints, QPR (quarterly progress), notices/judgements. Granularity is per project and per promoter, with district, pincode, area, cost filters on the search map (per third-party guides).
- Known endpoint (from the brief): /project_reg/public/getproject-details/<id> returns JSON from Indian IPs only.
- Other sections: from search only. Third-party guides describe Registration > Projects and Agents, a map search with filters, public complaints, QPR, and orders/judgements. Exact URL paths UNVERIFIED. The homepage fetch returned only a title (JS-rendered), so menu paths could not be read. Next step: open the site in a browser from an India IP and read the network panel once.
- Counts quoted by blogs conflict (about 3,500 to 13,834 projects). Treat as UNVERIFIED.
- robots.txt: 404.
- Licence: no open-data licence seen. UNVERIFIED. Assume copyright statutory notice applies; reuse facts, do not mirror documents.
- Captcha/login: promoter/agent logins exist; public pages UNVERIFIED.
- India-IP-only: yes for the known JSON endpoint.
- Personal data: promoter/agent individual names, phones, emails, addresses are likely (UNVERIFIED but typical). Drop or hash them.
- Update: promoters file QPRs quarterly.
- Risk: foreign-IP blocking is deliberate; use an Indian host, low rate, identify the bot.

### 2. Jantri rates (https://garvi.gujarat.gov.in ; https://revenuedepartment.gujarat.gov.in)
- Data: statutory annual statement of rates (land/construction) by district, taluka, village, zone and survey, used for stamp duty. Rates in force are widely reported as effective 15 April 2023; revised drafts reportedly published Nov 2024 and not confirmed as notified (UNVERIFIED).
- Delivery: web lookup and revenue department district map; PDFs likely. Raw bulk file not confirmed.
- robots.txt: garvi 404.
- Licence: UNVERIFIED.
- Captcha: UNVERIFIED. Personal data: none. Update: annual or on revision.
- Priority P1 as the statutory price floor. Effort: medium (village-level enumeration of a form). Risk: large enumeration looks like scraping, so prefer PDFs/bulk if provided.

### 3. GARVI registration data (Index-2, EC)
- Data: Index-2 of registered documents (party names, survey number, consideration value, SRO) is searchable per search guides; certified copies and EC cost money and need login/payment. 294 SROs reportedly online (a 2024 government document, UNVERIFIED).
- Personal data: yes, buyer and seller names and document details. Do not collect at scale. There is no public transaction dump seen.
- Verdict: highest-value data but not politely automatable. Alternative: seek official aggregate stats or RTI-style data requests.

### 4. E-stamping
SHCIL's role in Gujarat is UNVERIFIED. Transactional; no public dataset. P3.

### 5. AnyROR (https://anyror.gujarat.gov.in)
- Data: 7/12 (rights and cultivation), 8A (holdings by khatedar), VF6 (mutation/changes), rural and urban records. Captcha required to fetch each record (per several guides). Printouts are information copies; certified copies via iORA or e-Dhara centres.
- Personal data: yes, owner names, share, encumbrances.
- Verdict: do not scrape (captcha plus owner PII). Use only for one-off, user-initiated lookups.
- robots: 404.

### 6. iORA (https://iora.gujarat.gov.in)
Revenue service delivery (7/12 correction, NA permission). Login-based. Out of scope for collection.

### 7-12. Development authorities
- AUDA (https://auda.org.in/TPScheme.aspx): TP scheme list with sanction stage dates (draft, preliminary, final under the GTPUD Act 1976), counts on page (83 completed, 48 under preparation, date unknown). Forms linked per scheme; village-wise map PDFs reportedly not published (UNVERIFIED, third-party). No captcha seen. robots 404. P1.
- GUDA: publishes village list (Gujarati) and TP menu per a third-party guide (UNVERIFIED).
- SUDA, VUDA: official URLs not confirmed. SUDA draft plan material found only via studio portfolios, not official.
- RUDA (https://rajkotuda.com): hosts Second Revised Draft DP 2031 PDF and a feedback form for DP 2047 (status UNVERIFIED).
- Surat TP notifications are on suratmunicipal.gov.in as PDFs (TP57, TP90, TP87, TP46 seen).
- GIDC and Dholera: see 17 and 20.
- Licence for all: UNVERIFIED. Data is PDF-heavy; extraction effort medium. No personal data except occasional officer names.

### 13-16. Municipal corporations
- AMC: BPSP (Building Plan Scrutiny Pool) procedure PDFs, development permission forms, and BU/occupancy rules; no published BU list found. Property tax lookup by 16-character tenement number (owner name shown, UNVERIFIED). AMC requires property-tax no-dues before BU. robots: certificate error, UNVERIFIED.
- SMC: has a "Building Use Permission List" in its town development disclosure (best municipal list found), plus ODPS/e-Nagar mention. Highest value municipal source.
- VMC: Building Permission section under downloads; BU granted within 21 days of completion report (per FAQ).
- RMC, GMC: no BU list found. Gandhinagar listed as fully online for building permission (india.gov.in).
- Statewide ODPS/eNagar (common GDCR) exists, but project-level permission data is login-gated and not public (UNVERIFIED).
- Context: a state survey found large shares of buildings without BU, including 1,050 in Ahmedabad and 1,000 in Surat sampled. Useful as a risk feature.

### 17. GIDC (https://gidc.gujarat.gov.in)
- Data: e-auction notices (PDF) with plot-wise reserve prices, estate and region; allotment policy pages; plan approval pages. Dated notices seen 2021 to May 2026. Bidding on nProcure with EMD. Regular estates are first-come online application, and saturated estates by auction only.
- robots: 404. Licence UNVERIFIED. Personal data: low, officer contacts. P1 for industrial land pricing comps. Effort: PDF parsing.

### 18-19. nProcure and GeM
- nProcure (https://www.nprocure.com): Gujarat tenders and GIDC auctions; registration/login for documents. robots UNVERIFIED (socket closed). Tender aggregators exist but terms differ. P2.
- GeM: robots disallows only /cgi-bin/ and /resources/, sitemap offered. Mostly goods/services, little real-estate value. P3.

### 20-22. Special zones
- Dholera (https://dholera.gujarat.gov.in): land allotment policy, forms, pricing page (one page cites Rs 2750/sq m, date UNVERIFIED), DICDL e-auctions of real-estate plots (TP Scheme 2A), tenders. P1 for new-city pricing and activation area progress.
- GIFT City (https://giftgujarat.in): pricing and allotment policy effective 15 Sep 2024 (PDF), developer services page. No live inventory found. Press reports about half of built-up area allotted (UNVERIFIED, news). P2.
- Kandla/Mundra ports, SEZ, Sanand, GRIDC: not researched in depth. UNVERIFIED.

### 23-24. Transport infrastructure
- NHSRCL (https://www.nhsrcl.in): progress figures only via press citing NHSRCL (for example 365 to 371 km viaduct in Aug/Sep 2026). Target dates conflict across outlets (2027 vs 2029). Official status page not retrieved.
- GMRC (https://www.gujaratmetrorail.com): official site not retrieved. Press: Ahmedabad Metro Phase 2 and Phase 2A under way, Surat Metro Phase-I 40.35 km with 38 stations in construction. Dates UNVERIFIED.
- Use as INFRA event timeline; scrape cadence monthly at most.

### 25-27. Open data and GIS
- data.gov.in: OGD platform, GODL (commercial reuse with attribution, notified 13 Feb 2017). API requires a free key (header/param form conflicts across third-party pages, check official guide). Gujarat entries exist (crops, CPI). No Gujarat state instance found. Robots 403 to us.
- BISAG-N and Gujarat GIS: no confirmed public layer for villages. UNVERIFIED.
- Bhuvan: Bhuvan Panchayat offers administrative boundaries under its terms (read terms before use). A DataMeet village boundary set is ODbL, but one source says it was pulled from a Bhuvan graphql API (provenance risk). 2011 census-linked boundary files are marked restricted in one catalog.

### 28-33. Statistics and indices
- Census 2011 (ORGI NADA catalogue): district census handbooks Part A (village/town directory) and Part B (PCA), Gujarat village and town amenities XLSX, houselisting tables (H-series). Aggregates only. Census 2027 houselisting data not found.
- NHB RESIDEX: quarterly press-release PDFs with city HPI (Ahmedabad included; recent Surat figure not seen). A city-level downloadable table not confirmed. CEIC hosts series but is subscription (not official).
- RBI: HPI from the Residential Asset Price Monitoring Survey (bank/HFC loan data). Base moved to 2022-23, 18 cities including Ahmedabad (Oct 2025 release). Time series on DBIE (data.rbi.org.in). Best official city price index. P1.
- MoSPI, Socio-Economic Review (Budget Publication 34 from DES, GAD Planning), MoHUA/PMAY/Smart Cities: context PDFs. The official DES site was not located.

### 34-35. Bank auctions
- BAANKNET (https://www.baanknet.com): robots allows all. Property listings (reserve price, location, auction date) with branch/nodal contacts in bank notices. Login for bidding. Third-party aggregators exist, not authoritative. Terms of use UNVERIFIED. P1 for distress comps.
- IBAPI (https://ibapi.in): returned an error page, relationship to BAANKNET unclear. UNVERIFIED.
- Bank-hosted auction PDFs (Canara, SBI, BoB) are public but vary in format.
- Personal data: borrower names appear in many auction notices and officer phones. Strip.

### 36-38. Company, tax and court data
- MCA master data: captcha form; official page warns that master data may be inaccurate due to legacy migration. No official API. Do not automate. Alternative: data.gov.in RoC-wise company master data (existence UNVERIFIED beyond a third-party mention).
- GST taxpayer search: public lookup by GSTIN/PAN with captcha, no login. Do not automate; use user-supplied GSTINs one at a time.
- eCourts/NCLT/DRT: not verified (captcha forms are standard, UNVERIFIED). Litigant names are personal data. Low value for the pipeline.

## Cross-cutting recommendations
1. Automate politely only where there is no captcha or login: AUDA, SMC, GIDC PDFs, Dholera, GIFT, RBI, NHB, Census, BAANKNET listings, GujRERA known JSON (from an India IP).
2. Not politely automatable (captcha/login): AnyROR, GARVI copies, MCA, GST, eCourts, nProcure bidding, iORA.
3. Strip personal data at ingestion: promoter/agent contacts, owner and party names, borrower names, officer phones.
4. Confirm licence per source; only data.gov.in has a clear open licence (GODL). Everywhere else treat as unlicensed public information: store facts and derived fields, link to originals, and keep raw PDFs out of redistribution.
5. Unverified list to resolve next: GujRERA public page paths and captcha status; garvi/jantri bulk availability and captcha; official SUDA/VUDA/GUDA sites; BISAG-N layers; NHSRCL/GMRC official pages; robots.txt for nprocure, mca, rbi, nhb, nhsrcl, gmrc, giftgujarat, dholera, suratmunicipal, censusindia.
