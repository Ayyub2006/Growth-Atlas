"""Housing-finance and economy points: ranges read as low/high, blanks absent (never zero), lender columns labelled, CPI read only from the release's own wording."""

from atlas_platform.intake.macro import build_points

CPI = """PRESS RELEASE OF CONSUMER PRICE INDEX ON BASE 2024=100 FOR JUNE, 2026
Retail inflation based on Consumer Price Index in June, 2026 is 4.38%
Year on year food inflation, based on Consumer Food Price Index, in June, 2026 is 5.32%
Housing Inflation: - Year-on-year Housing inflation rate for the month of June, 2026 is 2.10% (Provisional)
National Level Division wise Inflation Rate (%)
0.00 2.00 4.00
Food and beverages 5.05
Health 1.42
Page 2 of 10"""


def one(ps, **kw):
    r = [p for p in ps if all(getattr(p, k) == v for k, v in kw.items())]
    assert len(r) == 1, (kw, r)
    return r[0]


def test_policy_rates_skip_blank_cells_and_rate_structure_reads_a_range_as_low_and_high():
    ps = build_points({"policy_rates": [{"effective_date": "2008-04-26", "crr": "7.75", "repo": "", "bank_rate": ""}],
                       "rate_structure": [{"year_end_march": "2008-09", "lending_rate_pct": "11.50-16.75", "call_notice_money_pct": "7.26", "savings_deposit_pct": ""}]})
    assert [p.series for p in ps if p.dataset == "policy_rates"] == ["Cash reserve ratio"]
    r = one(ps, dataset="rate_structure", series="Lending rate")
    assert (r.value, r.value2) == (11.5, 16.75)
    assert one(ps, dataset="rate_structure", series="Call money").value2 is None


def test_lender_columns_are_labelled_and_a_state_figure_keeps_its_state():
    ps = build_points({"ihl_monthly": [{"as_on": "2024-10-31", "hfc_cr": "633272", "psb_cr": "1483409", "pvb_cr": "1264170", "rrb_cr": "43057", "total_cr": "3423908"}],
                       "state_disbursement": [{"name": "Gujarat", "fy25_hfcs": "100", "fy25_psbs": "200", "fy25_pvbs": "300", "fy25_total": "600", "h1_fy26_total": "310"}]})
    assert one(ps, dataset="ihl_monthly", series="Public sector banks").value == 1483409
    g = one(ps, dataset="state_disbursement", state="Gujarat", grp="Total", period="FY 2024-25")
    assert g.value == 600 and not [p for p in ps if p.dataset == "state_disbursement" and p.value == 0]


def test_gdp_keeps_yoy_as_value2_and_sibc_reads_three_dates():
    ps = build_points({"gdp_gva": [{"prices": "constant", "sector": "1.2. Mining & Quarrying", "q1_2024_25": "141822", "q1_2025_26": "159472", "q1_2026_27": "155584", "yoy_pct_2025_26": "12.4", "yoy_pct_2026_27": "-2.4"}],
                       "credit_sibc": [{"statement": "Statement 1", "sector": "3.8 Commercial Real Estate", "date_1": "5.Apr,2024", "date_2": "4.Apr,2025", "date_3": "31.Mar,2026", "outstanding_1_rs_crore": "1", "outstanding_2_rs_crore": "2", "outstanding_3_rs_crore": "3"}]})
    g = one(ps, dataset="gdp_gva", period="Q1 2026-27")
    assert (g.series, g.value2) == ("Mining & Quarrying", -2.4)
    assert one(ps, dataset="credit_sibc", period="31 Mar 2026").value == 3


def test_cpi_reads_headline_food_housing_and_divisions_from_the_release_text_only():
    ps = build_points({}, cpi_texts=[CPI, "a page with no release title"])
    assert one(ps, dataset="cpi", series="Retail inflation (CPI)", period="Jun 2026").value == 4.38
    assert one(ps, dataset="cpi", series="Housing inflation").value == 2.1
    assert one(ps, dataset="cpi", series="Health", grp="division").value == 1.42
    assert len({p.period for p in ps}) == 1


def test_state_fiscal_prefers_accounts_then_revised_then_budget_and_marks_the_basis():
    rows = [{"state": "Gujarat", "budget_head": "I.A.2.ii: Stamps and Registration Fees", "fiscal_year": "2023-2024", "accounts": "15334.02", "revised": "15000", "budget": "13950"},
            {"state": "Gujarat", "budget_head": "I.A.2.ii: Stamps and Registration Fees", "fiscal_year": "2025-2026", "accounts": "", "revised": "", "budget": "19800"},
            {"state": "All States/UT", "budget_head": "I.A.2.i: Land Revenue", "fiscal_year": "2023-2024", "accounts": "1", "revised": "", "budget": ""},
            {"state": "Gujarat", "budget_head": "Some other head", "fiscal_year": "2023-2024", "accounts": "9", "revised": "", "budget": ""}]
    ps = build_points({}, fiscal_rows=rows)
    assert (one(ps, series="Stamps and registration fees", period="2023-2024").value, one(ps, series="Stamps and registration fees", period="2023-2024").note) == (15334.02, "accounts")
    assert one(ps, series="Stamps and registration fees", period="2025-2026").note == "budget estimate"
    assert one(ps, series="Land revenue").state == "" and len(ps) == 3


def test_market_reports_become_points_keyed_by_city_with_blanks_absent():
    ps = build_points({
        "bis_prices": [{"value": "R: Real", "unit_measure": "771: Year-on-year changes, in per cent", "time_period": "2010-Q1", "obs_value": "8.2404"}],
        "anarock": [{"quarter": "2023-Q1", "metric": "sales_units", "value": "113770", "unit": "units", "verification": "verified"}, {"quarter": "2023-Q1", "metric": "other", "value": "1"}],
        "affordability": [{"market": "Ahmedabad", "affordability_pct_h1_2026": "23", "verification": "verified"}],
        "office_market": [{"city": "Ahmedabad", "rent_inr_sqft_month_h1_2026": "45", "rent_yoy_pct_h1_2026": "3", "completions_mn_sqft_h1_2026": "", "transactions_mn_sqft_2025": "2"}],
        "logistics_leasing": [{"city": "Ahmedabad", "h1_2026_msf": "2.2", "h1_2025_msf": "1.7", "yoy_pct": "31"}],
        "city_rates": [{"table_index": "0", "table_title": "T", "row_number": "1", "column": "City", "value": "Noida"}, {"table_index": "0", "table_title": "T", "row_number": "1", "column": "Avg Price/sqft", "value": "₹12,900/sqft"}]})
    assert one(ps, dataset="bis_prices").period == "Q1 2010" and one(ps, dataset="bis_prices").series == "Real price, year-on-year change"
    assert one(ps, dataset="anarock").note == "verified" and len([p for p in ps if p.dataset == "anarock"]) == 1
    assert one(ps, dataset="affordability", series="Ahmedabad").value == 23
    assert (one(ps, dataset="office_market", series="Office rent").value, one(ps, dataset="office_market", series="Office rent").value2) == (45, 3)
    assert not [p for p in ps if p.series == "Office completions"]  # a blank cell is absent, never zero
    assert one(ps, dataset="logistics_leasing", period="H1 2026").value2 == 31
    assert one(ps, dataset="city_rates").value == 12900 and one(ps, dataset="city_rates").series == "Noida"


def test_hpi_release_snapshot_and_survey_are_read_from_their_own_wording():
    hpi = [{"section": "highlight_qoq", "text": "The All India HPI increased by 1.1 per cent and stood at 117.5 in Q1:2026-27 compared to previous quarter, primarily"},
           {"section": "highlight_yoy", "text": "The HPI registered an annual growth of 3.6 per cent in Q1:2026-27, same as"}]
    snap = [{"item": "Policy Repo Rate", "values_in_page_column_order": "5.50 5.50 5.50 5.50 5.50 5.50"}, {"item": "Cash Reserve Ratio", "values_in_page_column_order": "3.25 3.00 3.00 3.00 3.00 3.00"},
            {"item": "Base Rate", "values_in_page_column_order": "8.35/10.00 8.40/10.00 8.40/10.00 8.40/10.00 8.40/10.00 8.40/10.00"}]
    sv = [{"question": "Top Risks concerning Developers (Fig 16, multi-select)", "option": "Regulatory hurdles", "percent": "65", "confidence": "high"}]
    ps = build_points({"hpi_release": hpi, "current_rates": snap, "developer_survey": sv})
    h = one(ps, dataset="hpi_release", series="All-India house price index")
    assert (h.value, h.value2, h.period) == (117.5, 1.1, "Q1 2026-27") and one(ps, dataset="hpi_release", series="All-India house price index, annual growth").value == 3.6
    assert one(ps, dataset="current_rates", series="Cash reserve ratio", period="2025-11-14").value == 3.25 and one(ps, dataset="current_rates", series="Cash reserve ratio", period="2026-11-13").value == 3.0
    assert not [p for p in ps if p.series == "Base rate"]  # a low/high pair is not one rate
    s = one(ps, dataset="developer_survey")
    assert (s.series, s.grp, s.value, s.value2) == ("Top Risks concerning Developers", "Regulatory hurdles", 65, 16.0) and "multi-select" in s.note
