### indiaproperty_sale  (latest 150, observations 156)
- city: ahmedabad 64, vadodara 47, surat 14, rajkot 8, jamnagar 5, valsad 3, bhuj 3, nadiad 2
- property_type: flat 80, house 52, other 16, commercial_land 1, plot 1
- listing_type: sale 150
- segment: residential 149, commercial 1
- price_basis: total 150
- area_kind: carpet 92, built_up 41, plot 17
- usable: True 150
- needs_review: False 150
- source_id: indiaproperty 150
- price_inr n=150 (100%): {'p1': 900000.0, 'p5': 1600000.0, 'p25': 3500000.0, 'p50': 5200000.0, 'p75': 9000000.0, 'p95': 27500000.0, 'p99': 62500000.0, 'min': 638000.0, 'max': 80500000.0, 'n': 150}
- area_sqft n=150 (100%): {'p1': 116.0, 'p5': 500.0, 'p25': 915.0, 'p50': 1260.0, 'p75': 1800.0, 'p95': 6500.0, 'p99': 45000.0, 'min': 103.0, 'max': 261360.0, 'n': 150}
- derived price/sqft n=150: {'p1': 418.3, 'p5': 849.34, 'p25': 2727.27, 'p50': 4000.0, 'p75': 5937.5, 'p95': 12500.0, 'p99': 45714.29, 'min': 114.78, 'max': 109090.91, 'n': 150}  (>1,000,000: 0, <100: 0)
- issues: 
- listing_key unique 150 of 150; dup keys 0
- observations per listing: max 3, listings with >1 obs 11; observed_at 2026-11-26..2026-11-26
- raw json keys (first 2000 rows): area 150, link 150, price 150, title 150, locality 150

### magicbricks_commercial  (latest 4260, observations 4468)
- city: ahmedabad 3153, vadodara 358, surat 172, gandhinagar 158, rajkot 99, anand 47, bharuch 35, vapi 31
- property_type: office 3773, commercial_land 254, shop 150, warehouse 76, plot 7
- listing_type: commercial_sale 4260
- segment: commercial 4260
- price_basis: total 4096, on_request 164
- area_kind: unknown 3969, (blank) 291
- usable: True 4260
- needs_review: False 4239, True 21
- source_id: magicbricks_commercial 4260
- price_inr n=4096 (96%): {'p1': 1000000.0, 'p5': 1900000.0, 'p25': 5500000.0, 'p50': 10600000.0, 'p75': 21600000.0, 'p95': 85000000.0, 'p99': 363000000.0, 'min': 100000.0, 'max': 1515150000000.0, 'n': 4096}
- area_sqft n=3969 (93%): {'p1': 121.0, 'p5': 210.0, 'p25': 500.0, 'p50': 864.0, 'p75': 1610.0, 'p95': 5200.0, 'p99': 14000.0, 'min': 10.0, 'max': 1136129.65, 'n': 3969}
- derived price/sqft n=3822: {'p1': 2352.94, 'p5': 4885.99, 'p25': 8254.72, 'p50': 12043.01, 'p75': 15725.81, 'p95': 21518.99, 'p99': 30303.03, 'min': 4.67, 'max': 9589556962.03, 'n': 3822}  (>1,000,000: 2, <100: 7)
- issues: {"code": "no_area", "field": "area", "se 18, {"code": "implausible_total", "field": " 3
- listing_key unique 4260 of 4260; dup keys 0
- observations per listing: max 17, listings with >1 obs 505; observed_at 2026-11-26..2026-11-26
- raw json keys (first 2000 rows): link 2000, price 2000, title 2000, area 1739

### magicbricks_rent  (latest 13091, observations 13499)
- city: ahmedabad 6757, vadodara 2070, surat 1612, gandhinagar 1546, rajkot 207, bharuch 149, anand 109, jamnagar 109
- property_type: flat 6777, office 4376, house 1717, shop 133, warehouse 84, plot 4
- listing_type: rent 13091
- segment: residential 8498, commercial 4593
- price_basis: total 12533, on_request 558
- area_kind: unknown 7476, (blank) 5615
- usable: True 13091
- needs_review: True 10835, False 2256
- source_id: magicbricks_rent 13091
- price_inr n=12533 (96%): {'p1': 5500.0, 'p5': 10000.0, 'p25': 21000.0, 'p50': 30000.0, 'p75': 60000.0, 'p95': 250000.0, 'p99': 1000000.0, 'min': 1500.0, 'max': 17500000.0, 'n': 12533}
- area_sqft n=7476 (57%): {'p1': 110.0, 'p5': 447.0, 'p25': 862.0, 'p50': 1200.0, 'p75': 1750.0, 'p95': 3000.0, 'p99': 4644.0, 'min': 1.0, 'max': 258333600.0, 'n': 7476}
- derived price/sqft n=7211: {'p1': 6.0, 'p5': 10.0, 'p25': 16.22, 'p50': 22.86, 'p75': 32.42, 'p95': 73.39, 'p99': 220.47, 'min': 0.0, 'max': 100000.0, 'n': 7211}  (>1,000,000: 0, <100: 6965)
- issues: {"code": "implausible_total", "field": " 10697, {"code": "no_area", "field": "area", "se 956
- listing_key unique 13091 of 13091; dup keys 0
- observations per listing: max 22, listings with >1 obs 2312; observed_at 2026-11-25..2026-11-26
- raw json keys (first 2000 rows): link 2000, price 2000, title 2000, area 1691

### magicbricks_sale  (latest 15104, observations 18683)
- city: ahmedabad 6775, surat 2469, vadodara 2344, gandhinagar 978, rajkot 544, bharuch 247, vapi 216, jamnagar 191
- property_type: flat 7496, house 5299, plot 2308, warehouse 1
- listing_type: sale 15104
- segment: residential 15103, commercial 1
- price_basis: total 14202, on_request 902
- area_kind: unknown 10210, (blank) 4894
- usable: True 15104
- needs_review: False 12684, True 2420
- source_id: magicbricks 15104
- price_inr n=14202 (94%): {'p1': 850000.0, 'p5': 1700000.0, 'p25': 4500000.0, 'p50': 8800000.0, 'p75': 21500000.0, 'p95': 72000000.0, 'p99': 180000000.0, 'min': 100000.0, 'max': 113703200000.0, 'n': 14202}
- area_sqft n=10210 (68%): {'p1': 92.0, 'p5': 425.0, 'p25': 828.82, 'p50': 1200.0, 'p75': 1845.0, 'p95': 3767.0, 'p99': 6500.0, 'min': 1.0, 'max': 93654000.0, 'n': 10210}
- derived price/sqft n=9668: {'p1': 1425.31, 'p5': 2259.26, 'p25': 4000.0, 'p50': 6201.55, 'p75': 9666.67, 'p95': 20645.14, 'p99': 118518.52, 'min': 0.02, 'max': 54823143.68, 'n': 9668}  (>1,000,000: 10, <100: 11)
- issues: {"code": "no_area", "field": "area", "se 2412, {"code": "implausible_total", "field": " 7, {"code": "bigha_unconfigured", "field":  2
- listing_key unique 15104 of 15104; dup keys 0
- observations per listing: max 17, listings with >1 obs 2753; observed_at 2026-11-25..2026-11-25
- raw json keys (first 2000 rows): link 2000, price 2000, title 2000, area 1857

### proptiger_sale_projects  (latest 174, observations 186)
- city: surat 39, vadodara 38, gandhinagar 36, ahmedabad 36, rajkot 25
- property_type: other 161, house 10, plot 2, flat 1
- listing_type: sale 174
- segment: residential 174
- price_basis: total 109, on_request 65
- area_kind: (blank) 174
- usable: True 174
- needs_review: False 174
- source_id: proptiger 174
- price_inr n=109 (63%): {'p1': 349000.0, 'p5': 657000.0, 'p25': 1651000.0, 'p50': 7870000.0, 'p75': 19700000.0, 'p95': 68300000.0, 'p99': 1000000000.0, 'min': 169000.0, 'max': 2147500000.0, 'n': 109}
- area_sqft n=0 (0%): {}
- issues: 
- listing_key unique 174 of 174; dup keys 0
- observations per listing: max 3, listings with >1 obs 11; observed_at 2026-11-25..2026-11-25
- raw json keys (first 2000 rows): link 174, price 174, title 174, locality 174

### squareyards_sale  (latest 5495, observations 17137)
- city: ahmedabad 2916, surat 1432, vadodara 796, rajkot 113, gandhinagar 80, valsad 44, bharuch 28, navsari 17
- property_type: flat 4295, house 1149, plot 50, other 1
- listing_type: sale 5495
- segment: residential 5495
- price_basis: (blank) 3084, total 2411
- area_kind: unknown 5490, (blank) 5
- usable: True 5495
- needs_review: False 5490, True 5
- source_id: squareyards 5495
- price_inr n=2362 (43%): {'p1': 1500000.0, 'p5': 2210000.0, 'p25': 4200000.0, 'p50': 6751000.0, 'p75': 12900000.0, 'p95': 35600000.0, 'p99': 66500000.0, 'min': 1035000.0, 'max': 717000000.0, 'n': 2362}
- area_sqft n=5490 (100%): {'p1': 40.13, 'p5': 82.0, 'p25': 750.0, 'p50': 1260.0, 'p75': 2117.57, 'p95': 5232.0, 'p99': 7614.0, 'min': 1.0, 'max': 50000.0, 'n': 5490}
- derived price/sqft n=2362: {'p1': 1799.76, 'p5': 2250.37, 'p25': 3550.0, 'p50': 4850.51, 'p75': 6657.85, 'p95': 11718.06, 'p99': 18859.84, 'min': 344.63, 'max': 91057.35, 'n': 2362}  (>1,000,000: 0, <100: 0)
- issues: {"code": "source_zero", "field": "area", 5
- listing_key unique 5495 of 5495; dup keys 0
- observations per listing: max 25, listings with >1 obs 1239; observed_at 2026-11-25..2026-11-25
- raw json keys (first 2000 rows): area 2000, link 2000, title 2000, locality 2000, bhk 1960, price 977
