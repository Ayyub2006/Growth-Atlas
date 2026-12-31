# How to use the v6 data for the India (country) page

For the Atlas platform and growthatlas.com. Every table is a CSV under `reference/<source>/` in `reference_*.zip`, with a `.meta.json` next to it (source URL, document SHA-256, method, validation result, note). Read the `.meta.json` note before using a table: it says what the numbers are and what they are not.

## Ground rules

1. **Never blend sources into one series.** RBI, BIS, NHB RESIDEX and the consultants measure different things on different bases. One chart = one source, labelled.
2. **Keep the price base.** Rows that carry `price_base` / `base_year` are only comparable inside the same base.
3. **Growth is a score, not one number.** Single-quarter city price changes are noise (RBI HPI over four quarters: Chandigarh +49.6%, Kolkata -31.5%). Rank on several smoothed signals, show how many signals agree, flag low confidence (see "Growth score").
4. **Label what is secondary or press-reported.** `verification` columns say `verified`, `not_found_in_page` or `page_unavailable`: show only `verified` as fact, or show the others with a visible "unconfirmed" mark.
5. **Developer-quoted prices are context.** Listings with `measure_type = context` (Houssed, Square Yards projects) never go into asking-price averages.
6. **Indian formats.** Lakh / crore, never K / M / B. Table units are in each column name (`_cr` = rupees crore, `_rs_lakh`, `_msf` = million sq ft).
7. **Exclude non-places from rankings.** In `crosswalk/state_names`, only `kind` = `state` or `ut` are places. `aggregate`, `region` and `unallocated` rows are totals.

## Join keys

- **States:** join every state table through `crosswalk/state_names` (`source_name` -> `canonical_name`, `iso_3166_2`). 60 spellings map to 36 places (28 states, 8 UTs). Dadra & Nagar Haveli and Daman & Diu are one UT (merged 2020); the old separate spellings map to it.
- **Cities:** spellings differ: Bangalore = Bengaluru; NCR = Delhi NCR (RBI HPI "Delhi" is the city); MMR = Mumbai Metropolitan Region (Knight Frank affordability) vs "Mumbai" elsewhere. There is no city crosswalk yet: match by hand and keep the source's own label in the tooltip.
- **Gujarat places:** `places_*` tables in the Gujarat data zip (`place.id` like `gj/gandhinagar/gift-city`; join `listing_place` on `(source_id, listing_key)`).

## Blocks: what to show and from which table

| Block | Table(s) | How |
|---|---|---|
| **State credit league** (who is lending most, who grows) | `nhb_tp/state_ihl_outstanding` (Mar-25, Sep-25), `nhb_credit/state_ihl_outstanding_2024_09_30` | Stock = `sep25_total`. One-year growth Sep-24 to Sep-25 = `sep25_total / total_cr - 1`. Example: Chandigarh +12.6%, Delhi +10.5%, Goa +9.9%, Gujarat +9.7%. Hide states under ₹10,000 cr stock from the growth ranking. |
| **National credit trend** | `nhb_credit/ihl_outstanding_monthly_by_lender` | 23 monthly points (Oct 2024 to Sep 2026; March 2026 missing in source): stacked area by lender. Sep 2026: ₹40.84 lakh crore. |
| **Lender mix and bad loans** | `nhb_tp/scb_housing_loans_by_bank_type`, `nhb_tp/hfc_key_indicators` | Bank housing loans Mar-21 vs Mar-25; HFC housing loans and GNPA/NNPA. |
| **State income** | `rbi/per_capita_nsdp_constant_prices` | Lines per state, ONE `price_base` per chart (use 2011-12). Growth = CAGR between two years of the same base. 2024-25 is partly empty. |
| **Urbanisation** | `rbi/urban_population_census` | Census years 1951-2011 only (thousands); no share, divide by total population if you add one. |
| **Construction activity by state** | `rbi/construction_gsva_current_prices` | Current prices, `price_base` per row, rupees lakh. |
| **Stamp duty (transaction activity proxy)** | `rbi/state_finances_property_revenue`, `budget_head = I.A.2.ii: Stamps and Registration Fees`, column `accounts_rs_crore` | 1990-91 to 2023-24 actuals; later years only in `revised_`/`budget_`. Growth = 5-year CAGR (2018-19 to 2023-24): Gujarat +14.5%, Maharashtra +12.2%, Telangana +21.7%. RBI's `All States/UT` row is NOT the sum of states (known): rank from state rows only. |
| **City prices** | `rbi/house_price_index_city_quarterly` (18 cities, 3 bases), `nhb/residex_city_hpi_assessment_prices` (50 cities) | One index per chart. For "growing" use the average of the last four year-on-year changes, not the latest quarter. |
| **India price index (independent check)** | `bis/selected_residential_property_prices_india` | Filter `UNIT_MEASURE` = index (628) or year-on-year (771). Matches RBI All-India within 0.1 pt. |
| **Demand and supply, 7 and 9 cities** | `market_reports/anarock_propequity_quarterly` | Pivot `metric` (sales_units, launches_units, unsold_units, price_rs_per_sqft). Anarock = top 7 cities, PropEquity = top 9: never plot them as one series. Press-reported: respect `verification`. |
| **City cards (8 markets)** | `knightfrank/residential_market_summary_h1_2026`, `knightfrank/office_market_summary_h1_2026` | One row per city (+ India). Empty cell = not stated on the page, show "n/a". |
| **Affordability** | `knightfrank/affordability_index_h1_2026` | Share of income needed for EMIs, 50% threshold. Secondary source (news article): label it. |
| **Office and warehouse demand** | `cushman/office_net_absorption_and_leasing_q3_2026`, `cushman/logistics_industrial_leasing_h1_2026`, `cushman/ahmedabad_marketbeat_facts` | Bar charts by city; Ahmedabad facts are single figures with a period. |
| **Economy context** | `mospi/gdp_gva_by_sector_q1_2026_27` | One quarter: construction +7.7% real, financial/real estate/IT services +12.1% real. Do not draw a trend from it. |
| **Rates** | `rbi/policy_rates_history`, `rbi/structure_of_interest_rates`, `rbi/current_rates_snapshot_2026_11` | Repo step chart from `repo` (empty = no change; carry the last value forward). **Check before publishing:** the Handbook history ends at repo 5.25% (5 Dec 2025) but RBI's current-rates page shows 5.50% in Oct-Nov 2026; confirm against an MPC press release. |
| **Bank credit by sector** | `rbi/sectoral_bank_credit_outstanding` (FY22-FY26), `rbi/sibc_sectoral_credit_mar_2026` | Housing, commercial real estate, HFC borrowing, construction industry. March 2026: housing ₹33.56 lakh crore (+11.5%), commercial real estate +19.9%. The two tables agree on housing within 0.5%. |
| **Affordable housing** | `pmay/pmay_u_city_wise_progress` | City-level houses sanctioned / grounded / completed; sum by `state` through the crosswalk for a state view. |

## Growth score (recommended)

For states, use four signals (each only where data exists): (1) credit stock growth Sep-24 to Sep-25, (2) stamp duty 5-year CAGR, (3) per-capita income CAGR (2011-12 base), (4) construction GSVA growth (one base). Convert each to a percentile rank across states with `kind = state/ut` and enough scale; the score is the mean of available percentiles. Show `n_signals` next to the score and mark states with fewer than 3 signals as low confidence. For cities: average of last four YoY changes of the RBI HPI (one base), plus Knight Frank sales trend and Cushman absorption where the city is covered; same rule for confidence.

## Known gaps (planned, not available yet)

State RERA counts (MoHUA source is blocked), property registrations by state, rental yield by city, repo history after the Handbook cut-off (see the check above), infrastructure pipeline, stamp-duty RATES and circle rates outside Gujarat, locality-level prices outside Gujarat. The page should show these as "coming" slots, not zeros.

## Not to do

Do not average across sources, do not rank on one quarter, do not drop the `verification` or `price_base` columns, do not show `aggregate` rows as states, do not treat the Anarock/PropEquity series as official statistics.
