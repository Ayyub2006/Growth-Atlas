"""National and state housing-finance and economy tables, reduced to tidy points (ext_macpc.macro_point): policy rates, interest-rate structure, bank
credit, GDP by sector, CPI, housing loans by lender, region and state, and state finances. Pure: no I/O. Every point names its source dataset; a
figure the source leaves blank is absent, never zero. State names attach to a page's state only on an exact or folded match (never "review").
CPI comes from press-release text: only the headline, food, housing and division figures that match the release's own wording are read."""

from __future__ import annotations

import re
from dataclasses import dataclass

from atlas_platform.intake.merge_context import _num

# dataset -> (staged table, columns needed)
TABLES = {
    "policy_rates": ("reference_rbi_policy_rates_history", ("effective_date", "bank_rate", "repo", "reverse_repo", "sdf", "msf", "crr", "slr")),
    "rate_structure": ("reference_rbi_structure_of_interest_rates", ("year_end_march", "call_notice_money_pct", "savings_deposit_pct", "term_deposit_1_3y_pct", "term_deposit_3_5y_pct",
                                                                     "term_deposit_above_5y_pct", "lending_rate_pct", "mclr_1yr_pct", "walr_outstanding_pct", "walr_fresh_pct")),
    "credit_sector": ("reference_rbi_sectoral_bank_credit_outstanding", ("sector", "fiscal_year", "outstanding_rs_crore")),
    "credit_sibc": ("reference_rbi_sibc_sectoral_credit_mar_2026", ("statement", "sector", "date_1", "date_2", "date_3", "outstanding_1_rs_crore", "outstanding_2_rs_crore", "outstanding_3_rs_crore")),
    "gdp_gva": ("reference_mospi_gdp_gva_by_sector_q1_2026_27", ("prices", "sector", "q1_2024_25", "q1_2025_26", "q1_2026_27", "yoy_pct_2025_26", "yoy_pct_2026_27")),
    "ihl_monthly": ("reference_nhb_credit_ihl_outstanding_monthly_by_lender", ("as_on", "hfc_cr", "psb_cr", "pvb_cr", "rrb_cr", "total_cr")),
    "ihl_bank_type": ("reference_nhb_tp_scb_housing_loans_by_bank_type", ("name", "accounts_mar21", "accounts_mar25", "outstanding_cr_mar21", "outstanding_cr_mar25")),
    "hfc_indicators": ("reference_nhb_tp_hfc_key_indicators", ("name", "mar23", "mar24", "mar25")),
    "region_disbursement": ("reference_nhb_tp_ihl_disbursement_by_region_lender", ("name", "fy25_hfcs", "fy25_psbs", "fy25_pvbs", "fy25_total", "h1_fy26_hfcs", "h1_fy26_psbs", "h1_fy26_pvbs", "h1_fy26_total")),
    "region_outstanding": ("reference_nhb_tp_ihl_outstanding_by_region_lender", ("name", "mar25_hfcs", "mar25_psbs", "mar25_pvbs", "mar25_total", "sep25_hfcs", "sep25_psbs", "sep25_pvbs", "sep25_total")),
    "state_disbursement": ("reference_nhb_tp_state_ihl_disbursement", ("name", "fy25_hfcs", "fy25_psbs", "fy25_pvbs", "fy25_total", "h1_fy26_hfcs", "h1_fy26_psbs", "h1_fy26_pvbs", "h1_fy26_total")),
    "state_outstanding": ("reference_nhb_credit_state_ihl_outstanding_2024_09_30", ("state", "hfc_cr", "psb_cr", "pvb_cr", "rrb_cr", "total_cr")),
    "state_hfc_urban_rural": ("reference_nhb_tp_state_hfc_disbursement_urban_rural", ("name", "fy25_urban", "fy25_rural", "fy25_total")),
    "bis_prices": ("reference_bis_selected_residential_property_prices_india", ("value", "unit_measure", "time_period", "obs_value")),
    "bis_detailed": ("reference_bis_detailed_residential_property_prices_india", ("covered_area", "unit_measure", "time_period", "obs_value")),
    "anarock": ("reference_market_reports_anarock_propequity_quarterly", ("quarter", "metric", "value", "unit", "verification")),
    "residex_headline": ("reference_nhb_residex_press_release_headline", ("period", "measure", "city", "pct")),
    "affordability": ("reference_knightfrank_affordability_index_h1_2026", ("market", "affordability_pct_h1_2026", "verification")),
    "office_market": ("reference_knightfrank_office_market_summary_h1_2026", ("city", "rent_inr_sqft_month_h1_2026", "completions_mn_sqft_h1_2026", "rent_yoy_pct_h1_2026", "transactions_mn_sqft_2025")),
    "office_leasing": ("reference_cushman_office_net_absorption_and_leasing_q3_2026", ("city", "net_absorption_msf_q3_2026", "gross_leasing_msf_q3_2026")),
    "logistics_leasing": ("reference_cushman_logistics_industrial_leasing_h1_2026", ("city", "h1_2026_msf", "h1_2025_msf", "yoy_pct")),
    "city_rates": ("reference_hexahome_property_rate_trends_cities", ("table_index", "table_title", "row_number", "column", "value")),
    "current_rates": ("reference_rbi_current_rates_snapshot_2026_11", ("item", "values_in_page_column_order")),
    "hpi_release": ("reference_rbi_hpi_press_release_q1_2026_27", ("section", "text")),
    "developer_survey": ("reference_credai_developer_sentiment_survey_2026_answers", ("question", "option", "percent", "confidence")),
    "metro_network": ("reference_parliament_metro_network_facts", ("metric", "value", "unit", "as_of", "detail")),
    "marketbeat_facts": ("reference_cushman_ahmedabad_marketbeat_facts", ("city", "metric", "period", "value", "unit", "verification")),
    "asking_levels": ("reference_city_listings_asking_price_levels_5_cities", ("city", "transaction", "property_type", "usable_listings", "p25_rs_per_sqft", "median_rs_per_sqft", "p75_rs_per_sqft")),
}
SOURCE = {
    "policy_rates": "RBI policy rates, history", "rate_structure": "RBI structure of interest rates", "credit_sector": "RBI sectoral deployment of bank credit, fiscal years",
    "credit_sibc": "RBI sectoral deployment of bank credit, March 2026", "gdp_gva": "MoSPI quarterly GDP, gross value added by sector", "cpi": "MoSPI consumer price index press releases (base 2024=100)",
    "ihl_monthly": "NHB individual housing loans outstanding, monthly by lender", "ihl_bank_type": "NHB Trend and Progress: housing loans of scheduled commercial banks",
    "hfc_indicators": "NHB Trend and Progress: housing finance companies, key indicators", "region_disbursement": "NHB Trend and Progress: individual housing loan disbursement by region",
    "region_outstanding": "NHB Trend and Progress: individual housing loans outstanding by region", "state_disbursement": "NHB Trend and Progress: individual housing loan disbursement by state",
    "state_outstanding": "NHB individual housing loans outstanding by state, 30 September 2024", "state_hfc_urban_rural": "NHB Trend and Progress: HFC disbursement by state, urban and rural",
    "state_fiscal": "RBI State Finances: a study of budgets",
    "bis_prices": "BIS selected residential property prices, India", "bis_detailed": "BIS detailed residential property prices, India",
    "anarock": "Anarock Research quarterly housing reports (each figure marked verified or from a search result only)", "residex_headline": "NHB RESIDEX press release, annual change by city",
    "affordability": "Knight Frank Affordability Index, H1 2026", "office_market": "Knight Frank India Real Estate, office market, H1 2026",
    "office_leasing": "Cushman and Wakefield India office MarketBeat, Q3 2026", "logistics_leasing": "Cushman and Wakefield India logistics and industrial leasing, H1 2026",
    "marketbeat_facts": "Cushman and Wakefield Ahmedabad MarketBeat figures",
    "current_rates": "RBI current rates page (year-ago week and the latest week of November 2026)",
    "hpi_release": "RBI press release 2026-2027/958: House Price Index, Q1 2026-27",
    "developer_survey": "CREDAI developer sentiment survey, December 2025 (answer shares the report prints with confidence; 15 of 18 questions read so far)",
    "metro_network": "Parliament reply (Ministry of Housing and Urban Affairs): operational metro network",
    "city_rates": "Average asking rates by city on a public property-listing source", "asking_levels": "Atlas's own listing summaries: asking-rate levels in five cities",
}
_LENDER = {"hfc": "Housing finance companies", "hfcs": "Housing finance companies", "psb": "Public sector banks", "psbs": "Public sector banks", "pvb": "Private banks", "pvbs": "Private banks", "rrb": "Regional rural banks", "total": "Total"}
FISCAL_HEADS = {"I.A.2.ii: Stamps and Registration Fees": "Stamps and registration fees", "I.A.2.i: Land Revenue": "Land revenue",
                "I.1.a.5: Housing": "Revenue spending on housing", "I.1.a.6: Urban Development": "Revenue spending on urban development"}


@dataclass(frozen=True)
class MacroPoint:
    dataset: str
    series: str
    grp: str  # a sub-grouping: a lender, a statement, a CPI division, "" when none
    period: str
    value: float
    value2: float | None
    unit: str
    state: str  # a state name as the source gives it; "" for a national figure
    note: str = ""


def _pt(ds, series, period, value, unit, grp="", value2=None, state="", note="") -> MacroPoint | None:
    return None if value is None else MacroPoint(ds, series, grp, period, round(float(value), 4), None if value2 is None else round(float(value2), 4), unit, state, note)


def _clean(xs) -> list[MacroPoint]:
    return [x for x in xs if x is not None]


def _range(s) -> tuple[float | None, float | None]:
    """'11.50-16.75' -> (11.5, 16.75); '7.26' -> (7.26, None); blank -> (None, None)."""
    m = re.match(r"^\s*([\d.]+)\s*-\s*([\d.]+)\s*$", s or "")
    return (_num(m.group(1)), _num(m.group(2))) if m else (_num(s), None)


def policy_rates(rows):
    names = {"bank_rate": "Bank rate", "repo": "Repo rate", "reverse_repo": "Reverse repo", "sdf": "Standing deposit facility", "msf": "Marginal standing facility", "crr": "Cash reserve ratio", "slr": "Statutory liquidity ratio"}
    return _clean(_pt("policy_rates", n, r["effective_date"], _num(r.get(c)), "%") for r in rows for c, n in names.items() if (r.get("effective_date") or "").strip())


def rate_structure(rows):
    names = {"call_notice_money_pct": "Call money", "savings_deposit_pct": "Savings deposit", "term_deposit_1_3y_pct": "Term deposit, 1 to 3 years", "term_deposit_3_5y_pct": "Term deposit, 3 to 5 years",
             "term_deposit_above_5y_pct": "Term deposit, over 5 years", "lending_rate_pct": "Lending rate", "mclr_1yr_pct": "One-year MCLR", "walr_outstanding_pct": "Weighted average lending rate, outstanding",
             "walr_fresh_pct": "Weighted average lending rate, fresh"}
    out = []
    for r in rows:
        for c, n in names.items():
            lo, hi = _range(r.get(c, ""))
            out.append(_pt("rate_structure", n, r["year_end_march"].strip(), lo, "%", value2=hi))
    return _clean(out)


def credit_sector(rows):
    return _clean(_pt("credit_sector", r["sector"].strip(), r["fiscal_year"].strip(), _num(r.get("outstanding_rs_crore")), "Rs crore") for r in rows)


def credit_sibc(rows):
    out = []
    for r in rows:
        for i in (1, 2, 3):
            out.append(_pt("credit_sibc", re.sub(r"^[\dIVX.]+\s+", "", r["sector"].strip()), (r.get(f"date_{i}") or "").replace(".", " ").replace(",", " ").strip(), _num(r.get(f"outstanding_{i}_rs_crore")), "Rs crore", grp=r.get("statement", "")))
    return _clean(out)


def gdp_gva(rows):
    out = []
    for r in rows:
        for col, per, yoy in (("q1_2024_25", "Q1 2024-25", None), ("q1_2025_26", "Q1 2025-26", "yoy_pct_2025_26"), ("q1_2026_27", "Q1 2026-27", "yoy_pct_2026_27")):
            out.append(_pt("gdp_gva", re.sub(r"^[\d.]+\s*", "", r["sector"]).strip(), per, _num(r.get(col)), "Rs crore", grp=r.get("prices", ""), value2=_num(r.get(yoy)) if yoy else None))
    return _clean(out)


def ihl_monthly(rows):
    return _clean(_pt("ihl_monthly", _LENDER[c.split("_")[0]], r["as_on"], _num(r.get(c)), "Rs crore") for r in rows for c in ("hfc_cr", "psb_cr", "pvb_cr", "rrb_cr", "total_cr"))


def ihl_bank_type(rows):
    out = []
    for r in rows:
        n = (r.get("name") or "").strip()
        for per, a, o in (("Mar 2021", "accounts_mar21", "outstanding_cr_mar21"), ("Mar 2025", "accounts_mar25", "outstanding_cr_mar25")):
            out.append(_pt("ihl_bank_type", n, per, _num(r.get(o)), "Rs crore", value2=_num(r.get(a))))  # value2 = accounts
    return _clean(out)


def hfc_indicators(rows):
    return _clean(_pt("hfc_indicators", (r.get("name") or "").strip(), per, _num(r.get(c)), "Rs crore") for r in rows for c, per in (("mar23", "Mar 2023"), ("mar24", "Mar 2024"), ("mar25", "Mar 2025")))


def _by_lender(ds, rows, name_col, periods, state_scope):
    """Columns like fy25_hfcs / mar25_total: (period prefix, lender code)."""
    out = []
    for r in rows:
        n = (r.get(name_col) or "").strip()
        for prefix, label in periods:
            for code in ("hfcs", "psbs", "pvbs", "total"):
                out.append(_pt(ds, n if not state_scope else "Total", label, _num(r.get(f"{prefix}_{code}")), "Rs crore", grp=_LENDER[code], state=n if state_scope else ""))
    return _clean(out)


def region_disbursement(rows):
    return _by_lender("region_disbursement", rows, "name", (("fy25", "FY 2024-25"), ("h1_fy26", "H1 FY 2025-26")), False)


def region_outstanding(rows):
    return _by_lender("region_outstanding", rows, "name", (("mar25", "Mar 2025"), ("sep25", "Sep 2025")), False)


def state_disbursement(rows):
    return _by_lender("state_disbursement", rows, "name", (("fy25", "FY 2024-25"), ("h1_fy26", "H1 FY 2025-26")), True)


def state_outstanding(rows):
    return _clean(_pt("state_outstanding", "Total", "30 Sep 2024", _num(r.get(c)), "Rs crore", grp=_LENDER[c.split("_")[0]], state=(r.get("state") or "").strip()) for r in rows for c in ("hfc_cr", "psb_cr", "pvb_cr", "rrb_cr", "total_cr"))


def state_hfc_urban_rural(rows):
    return _clean(_pt("state_hfc_urban_rural", "Total", "FY 2024-25", _num(r.get(c)), "Rs crore", grp=g, state=(r.get("name") or "").strip()) for r in rows for c, g in (("fy25_urban", "Urban"), ("fy25_rural", "Rural"), ("fy25_total", "Total")))


def state_fiscal(rows):
    """Stamp duty, land revenue and housing/urban spending, every state and the all-state total, per fiscal year: the audited accounts figure where there is one,
    else the revised estimate, else the budget estimate (the basis is in `note`)."""
    out = []
    for r in rows:
        head = FISCAL_HEADS.get((r.get("budget_head") or "").strip())
        if not head or not (r.get("state") or "").strip():
            continue
        for col, basis in (("accounts", "accounts"), ("revised", "revised estimate"), ("budget", "budget estimate")):
            v = _num(r.get(col))
            if v is not None:
                out.append(_pt("state_fiscal", head, r["fiscal_year"].strip(), v, "Rs crore", state="" if r["state"].startswith("All States") else r["state"].strip(), note=basis))
                break
    return _clean(out)


_MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], 1)}


def _code(x: str) -> str:
    """'771: Year-on-year changes, in per cent' -> 'Year-on-year changes, in per cent'."""
    return (x or "").split(": ", 1)[-1].strip()


def bis_prices(rows):
    out = []
    for r in rows:
        per = re.sub(r"^(\d{4})-Q(\d)$", r"Q\2 \1", (r.get("time_period") or "").strip())
        yoy = "Year-on-year" in (r.get("unit_measure") or "")
        out.append(_pt("bis_prices", f"{_code(r.get('value', ''))} price, {'year-on-year change' if yoy else 'index, 2010 = 100'}", per, _num(r.get("obs_value")), "%" if yoy else "index"))
    return _clean(out)


def bis_detailed(rows):
    out = []
    for r in rows:
        per = re.sub(r"^(\d{4})-Q(\d)$", r"Q\2 \1", (r.get("time_period") or "").strip())
        out.append(_pt("bis_detailed", _code(r.get("covered_area", "")), per, _num(r.get("obs_value")), "index" if "Index" in (r.get("unit_measure") or "") else _code(r.get("unit_measure", "")) or "value"))
    return _clean(out)


def anarock(rows):
    names = {"sales_units": "Homes sold", "launches_units": "Homes launched", "unsold_units": "Unsold homes", "price_rs_per_sqft": "Average price"}
    return _clean(_pt("anarock", names[r["metric"]], re.sub(r"^(\d{4})-(Q\d)$", r"\2 \1", r["quarter"].strip()), _num(r.get("value")), "Rs/sq ft" if r["metric"] == "price_rs_per_sqft" else "homes",
                      note=r.get("verification", "")) for r in rows if r.get("metric") in names)


def residex_headline(rows):
    return _clean(_pt("residex_headline", (r.get("city") or "").strip(), (r.get("period") or "").strip(), _num(r.get("pct")), "% a year", grp=(r.get("measure") or "").strip()) for r in rows)


def affordability(rows):
    return _clean(_pt("affordability", (r.get("market") or "").strip(), "H1 2026", _num(r.get("affordability_pct_h1_2026")), "% of income to EMI", note=r.get("verification", "")) for r in rows)


def office_market(rows):
    cols = (("rent_inr_sqft_month_h1_2026", "Office rent", "H1 2026", "Rs/sq ft/month", "rent_yoy_pct_h1_2026"), ("completions_mn_sqft_h1_2026", "Office completions", "H1 2026", "mn sq ft", None),
            ("transactions_mn_sqft_2025", "Office transactions", "2025", "mn sq ft", None))
    return _clean(_pt("office_market", n, per, _num(r.get(c)), u, grp=(r.get("city") or "").strip(), value2=_num(r.get(y)) if y else None) for r in rows for c, n, per, u, y in cols)


def office_leasing(rows):
    return _clean(_pt("office_leasing", n, "Q3 2026", _num(r.get(c)), "mn sq ft", grp=(r.get("city") or "").strip()) for r in rows for c, n in (("net_absorption_msf_q3_2026", "Net absorption"), ("gross_leasing_msf_q3_2026", "Gross leasing")))


def logistics_leasing(rows):
    return _clean(_pt("logistics_leasing", "Logistics and industrial leasing", per, _num(r.get(c)), "mn sq ft", grp=(r.get("city") or "").strip(), value2=_num(r.get("yoy_pct")) if per == "H1 2026" else None)
                  for r in rows for c, per in (("h1_2025_msf", "H1 2025"), ("h1_2026_msf", "H1 2026")))


def marketbeat_facts(rows):
    names = {"office_leasing": "Office leasing", "office_net_absorption": "Office net absorption"}
    return _clean(_pt("marketbeat_facts", names.get(r["metric"], r["metric"].replace("_", " ").capitalize()), (r.get("period") or "").replace("-", " "), _num(r.get("value")), r.get("unit", ""),
                      grp=(r.get("city") or "").strip(), note=r.get("verification", "")) for r in rows)


_CURRENT = {"Policy Repo Rate": "Repo rate", "Bank Rate": "Bank rate", "Cash Reserve Ratio": "Cash reserve ratio", "Statutory Liquidity Ratio": "Statutory liquidity ratio",
            "Marginal Standing Facility (MSF) Rate": "Marginal standing facility"}


def current_rates(rows):
    """The page lists six weekly columns: the year-ago week (14 Nov 2025) first, then the five latest weeks to 13 Nov 2026 (MacPc, who read the page). Only the first and
    last column are kept, as dated points that continue the policy-rate history; a 'low/high' cell is not a single rate and is skipped."""
    out = []
    for r in rows:
        name = _CURRENT.get((r.get("item") or "").strip())
        vals = (r.get("values_in_page_column_order") or "").split()
        if name and len(vals) == 6 and all("/" not in v for v in (vals[0], vals[-1])):
            out += [_pt("current_rates", name, "2025-11-14", _num(vals[0]), "%"), _pt("current_rates", name, "2026-11-13", _num(vals[-1]), "%")]
    return _clean(out)


def hpi_release(rows):
    """All-India HPI level, quarter-on-quarter and year-on-year change, read from the release's own sentences (index 117.5, +1.1% and +3.6% in Q1 2026-27)."""
    t = " ".join((r.get("text") or "") for r in rows)
    m = re.search(r"All India HPI (increased|decreased) by ([\d.]+) per cent and stood at ([\d.]+) in (Q\d):(\d{4})-(\d{2})", t)
    y = re.search(r"annual growth of ([\d.]+) per cent in (Q\d):(\d{4})-(\d{2})", t)
    if not m:
        return []
    per = f"{m.group(4)} {m.group(5)}-{m.group(6)}"
    sign = 1 if m.group(1) == "increased" else -1
    return _clean([_pt("hpi_release", "All-India house price index", per, _num(m.group(3)), "index", value2=sign * float(m.group(2)), note="quarter on quarter, %"),
                   _pt("hpi_release", "All-India house price index, annual growth", per, _num(y.group(1)) if y else None, "% a year")])


def developer_survey(rows):
    out = []
    for r in rows:
        q = re.sub(r"\s*\((Fig \d+[^)]*)\)\s*$", "", (r.get("question") or "").strip())
        fig = re.search(r"Fig (\d+)", r.get("question") or "")
        if q and r.get("option"):
            out.append(_pt("developer_survey", q, "Dec 2025", _num(r.get("percent")), "% of developers", grp=r["option"].strip(), note=f"{r.get('confidence', '')}; multi-select" if "multi-select" in (r.get("question") or "") else r.get("confidence", ""),
                           value2=float(fig.group(1)) if fig else None))
    return _clean(out)


def metro_network(rows):
    return _clean(_pt("metro_network", "Operational metro network (incl. RRTS)", (r.get("as_of") or "").strip(), _num(r.get("value")), (r.get("unit") or "").strip(), note=(r.get("detail") or "").strip()) for r in rows)


def city_rates(triples):
    """Row/column triples (City, Avg Price/sqft) -> one point per city. 'Rs 12,900/sqft' is read as 12900."""
    by: dict = {}
    for t in triples:
        by.setdefault((t["table_index"], t["row_number"]), {})[t["column"]] = t["value"]
    return _clean(_pt("city_rates", r["City"].strip(), "latest", _num(re.sub(r"[^\d.,]", "", r.get("Avg Price/sqft", ""))), "Rs/sq ft") for r in by.values() if r.get("City"))


def asking_levels(rows):
    return _clean(_pt("asking_levels", (r.get("city") or "").strip(), "latest", _num(r.get("median_rs_per_sqft")), "Rs/sq ft", grp=f"{r.get('transaction', '')} {r.get('property_type', '')}".strip(),
                      value2=_num(r.get("p75_rs_per_sqft")), note=f"{r.get('usable_listings', '')} usable listings") for r in rows)


def cpi(texts: list[str]) -> list[MacroPoint]:
    """Headline, food and housing inflation and the division list, from each CPI press release's own wording. `texts` = one string per release (pages joined)."""
    out = []
    for t in texts:
        m = re.search(r"CONSUMER PRICE INDEX ON BASE 2024=100 FOR ([A-Z]+),\s*(\d{4})", t)
        if not m or m.group(1).lower() not in _MONTHS:
            continue
        per = f"{m.group(1).capitalize()[:3]} {m.group(2)}"
        for series, pat in (("Retail inflation (CPI)", r"Retail inflation based on Consumer Price Index in [A-Za-z]+,\s*\d{4} is ([\d.]+)%"),
                            ("Food inflation (CFPI)", r"food inflation, based on Consumer Food Price Index, in [A-Za-z]+,\s*\d{4} is ([\d.]+)%"),
                            ("Housing inflation", r"Housing inflation rate for the month of [A-Za-z]+,\s*\d{4} is ([\d.]+)%")):
            g = re.search(pat, t, re.IGNORECASE)
            out.append(_pt("cpi", series, per, _num(g.group(1)) if g else None, "% a year"))
        blk = re.search(r"Division wise Inflation Rate \(%\)(.*?)Page \d+ of", t, re.DOTALL)
        for line in (blk.group(1).splitlines() if blk else []):
            d = re.match(r"^\s*([A-Za-z ,&.…]+?)\s+(-?[\d.]+)\s*$", line)
            if d and len(d.group(1)) > 3:
                out.append(_pt("cpi", d.group(1).strip().rstrip("…").strip(), per, _num(d.group(2)), "% a year", grp="division"))
    return _clean(out)


BUILD = {"policy_rates": policy_rates, "rate_structure": rate_structure, "credit_sector": credit_sector, "credit_sibc": credit_sibc, "gdp_gva": gdp_gva, "ihl_monthly": ihl_monthly,
         "ihl_bank_type": ihl_bank_type, "hfc_indicators": hfc_indicators, "region_disbursement": region_disbursement, "region_outstanding": region_outstanding,
         "state_disbursement": state_disbursement, "state_outstanding": state_outstanding, "state_hfc_urban_rural": state_hfc_urban_rural, "bis_prices": bis_prices,
         "bis_detailed": bis_detailed, "anarock": anarock, "residex_headline": residex_headline, "affordability": affordability, "office_market": office_market,
         "office_leasing": office_leasing, "logistics_leasing": logistics_leasing, "city_rates": city_rates, "marketbeat_facts": marketbeat_facts, "metro_network": metro_network, "current_rates": current_rates, "hpi_release": hpi_release, "developer_survey": developer_survey, "asking_levels": asking_levels}


def build_points(src: dict, cpi_texts: list[str] | None = None, fiscal_rows: list[dict] | None = None) -> list[MacroPoint]:
    """src = {dataset: [row dict]}. First point per (dataset, series, grp, period, state) wins; a repeated row collapses."""
    out, seen = [], set()
    pts = [p for ds, f in BUILD.items() for p in f(src.get(ds, []))] + cpi(cpi_texts or []) + state_fiscal(fiscal_rows or [])
    for p in pts:
        k = (p.dataset, p.series, p.grp, p.period, p.state)
        if k not in seen:
            seen.add(k)
            out.append(p)
    return out


def read_text(conn, schema: str, table: str) -> str:
    """One staged text table (section, text) as a single string. Newlines inside cells are carried through the row protocol as a marker and restored."""
    rows = conn.execute(f'SELECT replace(replace("text", chr(13), \'\'), chr(10), \'~NL~\') FROM "{schema}"."{table}" ORDER BY "section"').fetchall()
    return "\n".join(r[0].replace("~NL~", "\n") for r in rows)


_CPI_PREFIX = "reference_mospi_cpi_press_release_"
_FISCAL = "reference_rbi_state_finances_full_data"
_FISCAL_COLS = ("state", "budget_head", "fiscal_year", "accounts", "revised", "budget")


def merge_macro(conn, schema: str, drop_id: str) -> int:
    """Rebuild this drop's housing-finance and economy points from the reference tables it staged. Returns the point count. Idempotent per drop; one transaction."""
    from atlas_platform.intake.merge_context import _check_reference, _rows
    from atlas_platform.intake.stage import staging_table_name, validate_schema

    validate_schema(schema)
    staged = {r[0] for r in conn.execute("SELECT staging_table FROM intake.receipt WHERE drop_id = %s", (drop_id,)).fetchall()}
    have = {ds: t for ds, (t, _) in TABLES.items() if staging_table_name(t) in staged}
    cpi_tabs = sorted(t for t in staged if t.startswith(_CPI_PREFIX))
    fiscal = _FISCAL in staged
    if not (have or cpi_tabs or fiscal):
        raise ValueError(f"refusing to publish: drop {drop_id} staged none of the housing-finance reference tables")
    _check_reference(conn, schema, drop_id, [*have.values(), *cpi_tabs, *([_FISCAL] if fiscal else [])])
    src = {ds: _rows(conn, schema, TABLES[ds][0], TABLES[ds][1]) for ds in have}
    pts = build_points(src, [read_text(conn, schema, t) for t in cpi_tabs], _rows(conn, schema, _FISCAL, _FISCAL_COLS) if fiscal else [])

    def lit(x):
        return "NULL" if x is None else repr(float(x))

    steps = [("DELETE FROM ext_macpc.macro_point WHERE drop_id = %s", (drop_id,))]
    for p in pts:
        steps.append(("INSERT INTO ext_macpc.macro_point (drop_id, dataset, series, grp, period, state, value, value2, unit, note, source) "
                      "VALUES (%s, %s, %s, %s, %s, %s, " + lit(p.value) + ", " + lit(p.value2) + ", %s, %s, %s)",
                      (drop_id, p.dataset, p.series, p.grp, p.period, p.state, p.unit, p.note, SOURCE[p.dataset])))
    first = next(iter([*have.values(), *cpi_tabs, *([_FISCAL] if fiscal else [])]))
    steps.append(("UPDATE intake.receipt SET note = COALESCE(note || '; ', '') || %s WHERE drop_id = %s AND staging_table = %s", (f"macro points: {len(pts)}", drop_id, first)))
    if hasattr(conn, "script"):
        conn.script(steps)
    else:
        with conn.transaction():
            for sql, params in steps:
                conn.execute(sql, params)
    return len(pts)
