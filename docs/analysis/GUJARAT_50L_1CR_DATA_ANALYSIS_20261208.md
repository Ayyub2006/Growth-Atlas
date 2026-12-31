# Gujarat residential, Rs 50 L to 1 Cr ticket: data analysis (not advice)

Role: data scientist reading Atlas data only. Not investment advice, not a ranking of "buys". Listing sources are Source A and Source B. Pulled 2026-12-08 from `published.*` and the 2026-12-04 intake tables.

## 1. What the data can and cannot say
- Asking prices (about 47,500 usable flat listings after cleaning: area 250-5000 sq ft, price Rs 5 L-50 Cr, Rs 1,200-40,000/sq ft). Asking is not transaction price; expect negotiation.
- Listing history is only 5 days (29 Nov-3 Dec), so locality price growth cannot be computed from listings. Growth proxies are the RBI HPI and NHB Residex (city level) plus a few locality YoY readings in the rate feeds.
- Area basis in listings is mixed (mostly super built-up). Rent is Source A only.
- RERA booking share covers Ahmedabad, Gandhinagar, Vadodara and GIFT City only. Surat and Rajkot have no booking data.

## 2. City level
| City | Median asking Rs/sq ft | Median flat ask (Rs L) | Flats in 50 L-1 Cr band | City index growth |
|---|---|---|---|---|
| Ahmedabad | 8,494 | 99 | 9,715 | RBI HPI 3y CAGR 6.6% (98.0 to 118.8), latest YoY 2.3%; Residex +5.9% (Mar-25) |
| Gandhinagar | 8,478 | 112 | 1,517 | Residex +5.4% |
| Surat | 5,556 | 74 | 1,860 | Residex +2.6% |
| Vadodara | 4,553 | 50 | 1,916 | Residex +2.45% |
| Rajkot | 5,333 | 38 | 259 | Residex +0.85% |
| Bharuch, Valsad, Vapi, Anand, Jamnagar | 2,500-3,600 | 24-36 | under 70 each | no index |

Affordability (Knight Frank H1 2026): Ahmedabad EMI is 23% of income, the lowest among the metros listed (Bengaluru 35%, Hyderabad 41%), so demand headroom is better than elsewhere.

## 3. Ahmedabad micro-markets (flats, 800-1,300 sq ft band, 2BHK-3BHK)
Gross yield = median asking rent x 12 / median asking price, same area band. Net yield assumes 25% leakage (maintenance, vacancy, tax): an assumption, not data.

| Locality | n sale | Median price (Rs L) | Gross yield | RERA booked share | Note |
|---|---|---|---|---|---|
| Chandkheda | 237 | 61 | 4.9% | 9.8% | cheapest, ~6,250 Rs/sq ft |
| Gota | 378 | 75 | 4.6% | 8.3% | 6,219 units in pipeline |
| SG Highway | 739 | 86 | 4.3% | n/a | 2.8k listings, deepest market; rate feed shows +10.7% YoY |
| SP Ring Road | 964 | 78 | 4.2% | n/a | 1,044 listings in the budget band |
| Shilaj | 271 | 88 | 4.1% | 11.3% | 8,115 units in pipeline |
| Bopal / Ghuma / Ambli-Bopal / Shela / South Bopal | 430-800 each | 78-82 | 3.9-4.1% | 5-15% | largest supply cluster; ~8,570 Rs/sq ft everywhere (little price differentiation) |
| Vaishnodevi Circle | 238 | 94 | 4.1% | n/a | |
| Naranpura (booking leader) | n/a | 132 (all sizes) | n/a | 33.6% | resale-heavy, most sold |
| Nikol / Naroda / Vastral | n/a | 44-60 | n/a | 2.7-9.8% | 18.6k, 17.6k, 8.4k units in pipeline; Vastral 2.7% booked |

Reading: Ahmedabad's west corridor (Bopal to Shela) has high liquidity but the heaviest new supply (about 30k units across Bopal, Shela, Shilaj, Ghuma, South Bopal) and low booking shares (5-15%), which usually caps price growth. East and north-east (Nikol, Naroda, Vastral) have the lowest booking (under 10%) with the biggest pipelines: price-per-sq-ft is low but absorption is weak. Naranpura and Vasna (20.6%) absorb best but at higher prices (Naranpura median Rs 1.3 Cr).

## 4. Other cities (budget fits)
| Locality | Median (Rs L) | Gross yield | Booked | Note |
|---|---|---|---|---|
| Gandhinagar: Sargasan | 85 | 3.8% | 30.8% | strong absorption, 3,759 units |
| Gandhinagar: PDPU Road | 104 | 3.8% | n/a | |
| GIFT City | 130 | 3.7% | 25% | above the band; rate feed +1.1% only |
| Surat: Jahangirabad / Palanpur / Adajan / Pal | 48 / 63 / 71 / 79 | 5.0 / 4.4 / 4.2 / 3.8% | no data | Surat pipeline small (435 projects) vs Ahmedabad 4,882 |
| Vadodara: Vasna-Bhayli Main Road / Bhayli / Gotri | 45 / 50 / 55 | 6.9 / 6.4 / 4.4-4.8% | Bhayli 35.5% | highest yield, highest booked share, and entry prices are Rs 45-56 L, so a 1 Cr budget covers about two units |

## 5. Supply pipeline (GujRERA, residential units)
Ahmedabad 380k units (4,882 projects), Vadodara 163k, Gandhinagar 137k, Rajkot 83k, Surat 41k. RERA completion years in Ahmedabad run about 400-470 projects a year through 2028, easing to 289 in 2030 and 106 in 2031. Overall booked share: Ahmedabad 10.6%, Vadodara 17.2%, Gandhinagar 21.7%.

## 6. Projections (data-derived scenarios, 1.0 = amount invested)
Low = latest city YoY, base = city index proxy, high = longest-run CAGR. Net yield = 75% of gross, reinvested nowhere (simple sum).

| Area | Net yield | Low 5y / 10y | Base 5y / 10y | High 5y / 10y |
|---|---|---|---|---|
| Ahmedabad west (SG Hwy, Bopal belt) | 3.1% | 1.28 / 1.60 | 1.45 / 2.02 | 1.55 / 2.31 |
| Ahmedabad north-west (Chandkheda, Gota) | 3.5% | 1.30 / 1.65 | 1.47 / 2.07 | 1.58 / 2.37 |
| Gandhinagar (Sargasan, PDPU) | 2.8% | 1.28 / 1.60 | 1.46 / 2.06 | 1.57 / 2.36 |
| Surat | 3.2% | 1.24 / 1.50 | 1.30 / 1.65 | 1.45 / 2.03 |
| Vadodara west (Bhayli, Gotri) | 3.8% | 1.27 / 1.56 | 1.33 / 1.70 | 1.48 / 2.10 |

Figures are total value (price plus rent) before tax, stamp duty, brokerage and financing costs. Unlevered.

## 7. What the data suggests, and where it is thin
- Highest data-supported growth and liquidity: Ahmedabad and Gandhinagar (index growth 5-7%, low EMI burden). Highest yield: Vadodara west and Surat, with weaker price growth.
- Biggest risk signal: supply overhang with low absorption in Ahmedabad east and the Bopal belt.
- Weak data: no transaction prices, no locality-level price history, no Surat or Rajkot booking data, Thaltej/Bodakdev/Ambli are above the band (median over Rs 2.9 Cr).
- Next steps to firm this up: pull two more listing deliveries (a month apart) for locality-level price drift; MacPc to ship Surat and Rajkot booking data; add Jantri-to-asking gap per locality.
