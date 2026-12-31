# India page: data plan (Growth Atlas)

Goal: one country page where a visitor, buyer, investor or seller sees what is happening across India: which states are growing, which property types are booming, which cities and areas inside a state are growing, and the supporting context (credit, supply, prices, rents, policy, infrastructure).

Status words: HELD = extracted and in `engine/extracts/` or the database; PARTIAL = held but thin or old; GAP = not collected yet. Source rows marked UNSEEN were named by a search sweep but not opened, so they are leads, not facts.

## Principle: growth is a score, not one index's YoY number

The RBI price index alone gives Chandigarh +49.6% and Kolkata -31.5% over four quarters: small samples, not markets. Every "growing" ranking on the page must combine several independent signals (prices, credit, supply, demand, infrastructure) after smoothing, show how many signals agree, and flag low-confidence cells. Nothing is ranked on a single source.

## Questions the page answers

| # | Question | Metric | Granularity | Status | Source (held or lead) |
|---|---|---|---|---|---|
| 1 | Which states are growing? | housing-loan stock and disbursement growth | state | HELD | NHB Trend and Progress 2024-25 (`nhb_tp/state_ihl_*`) |
| 1b | | economic size and income | state | HELD | RBI Handbook 2025 Table 10, per-capita NSDP constant prices, 34 states/series, 1999-2000 to 2024-25 (`rbi/per_capita_nsdp_*`). Read from the RBI publication HTML page, no PDF needed |
| 1c | | FDI inflow into real estate by state | state | GAP | DPIIT FDI data cell (lead) |
| 2 | Are prices rising? | price index, YoY, 5-year | city, all-India | HELD | RBI HPI (`rbi/`), NHB RESIDEX (`nhb/`), BIS (`bis/`) |
| 2b | | asking price per sq ft by locality | locality | HELD for Gujarat only | Square Yards, MagicBricks, Houssed listings and rate pages |
| 2c | | asking price per sq ft, other states | locality | GAP | same sites, other states (Gujarat crawl pattern is reusable) |
| 3 | Is demand healthy? | sales units, launches, unsold stock, months of inventory | top 7 and top 9 cities | PARTIAL | Anarock, PropEquity quarterly (`market_reports/`, press-reported, flagged verified or not) |
| 3b | | registrations (units sold) by state | state | GAP | no online series found; RTI or vendor |
| 4 | Which property types are booming? | office leasing, warehouse/industrial leasing, residential, plots | 8 cities incl. Ahmedabad | HELD (8 cities) | Knight Frank H1 2026 (`knightfrank/`: residential and office summary per city), Cushman logistics H1 2026 and Ahmedabad MarketBeat (`cushman/`). CBRE page has no table in its HTML (script-loaded), not extracted |
| 4b | | sale vs rent vs commercial asking-listing mix | city, Gujarat | HELD for Gujarat | our listing tables by measure type |
| 5 | Which cities and areas in a state are growing? | composite score from questions 1-4 plus new-project counts | city, locality | HELD for Gujarat, GAP elsewhere | places layer plus listings; GujRERA new projects |
| 6 | What does it cost to hold? | rental yield, rent level | city | PARTIAL | Square Yards rent, MagicBricks rent (Gujarat); Global Property Guide and Anarock (lead) |
| 7 | Can people afford it? | share of income needed for EMIs | 8 markets | HELD (secondary) | Knight Frank Affordability Index H1 2026 via a news article (`knightfrank/affordability_index_h1_2026`, all 8 figures found in the page); primary release not opened |
| 8 | What is the credit environment? | home-loan stock by lender, monthly | national | HELD | NHB monthly credit flow, 23 months Oct 2024 to Sep 2026 (`nhb_credit/ihl_outstanding_monthly_by_lender`; Mar 2026 missing); state table as of Sep 2024 (`nhb_credit/state_ihl_outstanding_2024_09_30`) gives one-year state growth. Repo rate and lending-rate history still a GAP (RBI pages redirect or block) |
| 9 | How safe is the market? | RERA registered projects and complaints | state | GAP | MoHUA RERA status tracker PDF (08-04-2024, old); Parliament answers (lead) |
| 10 | What is being built that will lift an area? | infrastructure pipeline: metro, expressways, corridors, SIRs | state, city | PARTIAL: metro HELD (`parliament/metro_projects_*`: 30 projects with progress, 16 approvals since 2024 with cost; includes Surat 81% and Ahmedabad 2A/2B); expressways, corridors still GAP | MoSPI PAIMANA flash report (state table), PPP-in-India (leads); Gujarat SIR notices HELD |
| 11 | What does the government earn? | stamp duty and registration revenue, 1990-91 to 2025-26 | 31 states | HELD | RBI State Finances 2025-26 data workbook (`rbi/state_finances_property_revenue`, saved by hand). Stamp duty revenue is a proxy for transaction activity; circle rates and duty RATES by state remain a GAP |
| 12 | Is housing supply keeping up? | urbanisation, construction output, housing shortage, PMAY-U progress | state | PARTIAL (urban population 1951-2011 and construction GSVA by state HELD from RBI Handbook; shortage is a 2012 report) | PMAY-U city-wise progress HELD; TG-12 shortage report (2012 base) lead |
| 13 | Land | agricultural land price index | state | GAP | IIMA ISALPI (Dec 2024) lead |

## Held today (national and state)

- `nhb_tp/`: all-India and state-wise housing-loan outstanding and disbursement (totals verified), bank housing loans by bank type, HFC indicators, HFC disbursement urban/rural by state, full report text.
- `nhb/`: RESIDEX city price index, press-release headline, unsold-property series.
- `rbi/`: city house price index, quarterly.
- `bis/`: India residential property price index (2009 Q1 to 2026 Q2) and the detailed series.
- `market_reports/`: Anarock and PropEquity quarterly figures with a per-figure verification flag.
- `pmay/`: PMAY-Urban city-wise progress.
- Gujarat in depth: listings (sale, rent, commercial, projects), GujRERA, GARVI, places layer.

## Collection order (value for the page, effort)

1. State economic base: DONE (RBI Handbook Table 10 from the page HTML). Other RBI publication pages hold their tables as HTML too: try those before any Chrome export.
2. RERA by state: counts and complaints, from MoHUA tracker and later Parliament answers.
3. Commercial: DONE for 8 cities (Knight Frank, Cushman). RBI Handbook and MoHUA RERA tracker are blocked to automated fetches (block page / 403): they need a Chrome download saved by Nash, or are skipped.
4. Rate and yield context: RBI Weekly Statistical Supplement (repo, MCLR); rental yield by city.
5. Infrastructure: PAIMANA state table; metro and corridor lists by city.
6. Other states' asking prices and areas: reuse the Gujarat listing crawl on the same portals for the 8 largest states, within each source's access decision.
7. Stamp duty rates and circle rates by state (aggregators first, primary portals to confirm).

## Gaps with no online source

Property registrations by state, NRI deposits by state, urban share of population (Census 2011 only), PMAY-Gramin by state. These need a purchased dataset, RTI, or a stated proxy on the page.

## Rules that stay in force

No personal data. Non-government sources through the VPN, government sources on the Mac's Indian IP. A block page stops that source. Every figure keeps its source URL and a verified or unverified flag. Press-reported figures are never presented as raw tables.


## Added 2026-11-26 (second collection pass)

- `nhb_credit`: monthly lender series and the Sep-2024 state table. Housing-loan stock growth Sep-24 to Sep-25, states over ₹10,000 cr: Chandigarh +12.6%, Delhi +10.5%, Goa +9.9%, Gujarat +9.7%, Haryana +9.4%, Telangana +9.0%.
- `rbi/urban_population_census`, `rbi/construction_gsva_current_prices` (33 states, two price bases).
- `mospi/gdp_gva_by_sector_q1_2026_27`: Q1 2026-27 construction GVA +7.7% real (+16.5% current); 'Financial, Real Estate, Ownership of dwelling, IT and Professional Services' +12.1% real. One quarter only.
- `cushman/office_net_absorption_and_leasing_q3_2026`: 8 cities, net absorption sums to the printed 14.1 msf.
- Not reachable from our fetcher (403, certificate or captcha), not worked around: MoHUA RERA tracker, PIB, data.gov.in, RBI sectoral-credit workbook (captcha), Global Property Guide, CBRE, Business Standard, IGR Maharashtra, NGDRS.

- `rbi/sibc_sectoral_credit_mar_2026`: bank credit by sector at 31 Mar 2026: housing ₹33.56 lakh crore (+11.5%), commercial real estate +19.9%, construction industry +12.1%. Cross-checked against Handbook Table 42.
- `rbi/state_finances_property_revenue`: stamp duty and registration revenue by state 1990-91 to 2025-26. Five-year CAGR 2018-19 to 2023-24: Gujarat +14.5% (₹15,334 cr in 2023-24), Maharashtra +12.2%, Telangana +21.7%. RBI's all-states row is not the exact sum of the states (recorded in the extract note).
- `rbi/policy_rates_history`, `structure_of_interest_rates`, `sectoral_bank_credit_outstanding`, `current_rates_snapshot_2026_11` (Handbook 2026): 56 repo changes since 2008. CHECK BEFORE CHARTING: the Handbook ends at repo 5.25% (Dec 2025) but RBI's current-rates page shows 5.50% in Oct-Nov 2026.
- RERA by state: still a GAP (MoHUA tracker link 404, unified portal did not load, dashboard national only).

- `parliament/metro_projects_status_june_2026`, `metro_projects_approved_since_2024`, `metro_network_facts` (Lok Sabha Unstarred Q 1943, 30 July 2026): sums match the printed totals. 
- `parliament/smart_cities_projects_by_city` (Lok Sabha Starred Q 279, 6 Aug 2026): 100 smart cities, 8,064 projects (₹1,64,811 cr), 7,790 completed; city rows add exactly to the printed totals. Gujarat: Ahmedabad 70/69 done, Surat 87/87, Rajkot 71/71, Vadodara 52/52, Gandhinagar 43/42, Dahod 36/36.

## GIFT City / Gandhinagar corridor (2026-11-27)
- Held: MagicBricks (locality pages 85-96% of site counts) + Square Yards + Houssed listings for GIFT City (813), Sargasan (1,373), Kudasan (887), Raysan, Zundal, Koba, Randesan, Adalaj, Vavol, Khoraj, Infocity, Pethapur; MagicBricks locality rate/trend tables; Cushman Ahmedabad MarketBeat (GIFT City 43% of Grade A office leasing); metro Phase 2A/2B from Lok Sabha Q1943 (2B 3.33 km, Rs 1,067.35 cr; 2A 6.032 km, Rs 2,169.04 cr; the Rs 900 cr in a Deshgujarat article conflicts: use the Parliament figure); `gift_city/official_headline_figures` (9 verified figures from giftgujarat.in and ifsca.gov.in).
- Blocked or empty (not worked around): other portals (Makaan, PropTiger, CommonFloor, Roofandfloor 404; OLX timeout; NoBroker JS-only), GUDA site (TLS error), PMIndia (403). Developer marketing blogs (SOBHA) give unsourced prices/rents: do not use as data.
