"""Anonymous asking-rate benchmarks: tidy rows from two public listing feeds, no feed or site name anywhere, artefacts dropped, not invented."""

from atlas_platform.intake.market_rates import build_rates, sy_rows

CANON = [("Gujarat", "Ahmedabad"), ("Gujarat", "Gandhinagar"), ("Gujarat", "GIFT City")]
FORBIDDEN = ("magicbricks", "squareyards", "square yards", "magic bricks")


def one(rs, **kw):
    r = [x for x in rs if all(getattr(x, k) == v for k, v in kw.items())]
    assert len(r) == 1, (kw, r)
    return r[0]


def sy(table_index, title, rows):
    """rows: list of {column: value}; returns the staged (table_index, table_title, row_number, column, value) triples."""
    return [{"table_index": str(table_index), "table_title": title, "row_number": str(i), "column": c, "value": v}
            for i, row in enumerate(rows, 1) for c, v in row.items()]


def test_locality_rate_keeps_range_change_and_period_and_attaches_to_its_city():
    mb = {"cards": [{"city": "Ahmedabad", "locality": "Shahibag", "low": "6237", "high": "9985", "avg": "8111", "qoq_pct": "9.0", "period": "Jul-Sep 2026", "trend_url": "https://x.example/y"}],
          "types": [{"city": "Ahmedabad", "locality": "Shahibag", "property_type": "Multistorey Apartment", "avg": "8111", "qoq_pct": "9.0", "low": "6237", "high": "9985"},
                    {"city": "Nowhere", "locality": "X", "property_type": "Plot", "avg": "1", "qoq_pct": "", "low": "1", "high": "1"}]}
    r = one(build_rates(CANON, mb, {}), kind="locality_rate", locality="Shahibag")
    assert (r.state, r.city, r.low, r.avg, r.high, r.change_pct, r.period, r.segment) == ("Gujarat", "Ahmedabad", 6237, 8111, 9985, 9.0, "Jul-Sep 2026", "Multistorey Apartment")
    assert not [x for x in build_rates(CANON, mb, {}) if x.city == "Nowhere"]


def test_quarter_series_normalises_the_period_label():
    mb = {"series": [{"city": "Gandhinagar", "locality": "Zundal", "page_type": "Multistorey Apartment", "quarter": "Jul-Sep'25", "avg": "3823", "low": "3313", "high": "4334"}]}
    assert one(build_rates(CANON, mb, {}), kind="locality_series").period == "Jul-Sep 2025"


def test_city_rate_series_from_the_row_column_triples_and_gift_city_title_resolves_to_gift_city():
    sy_t = {"sy_a": sy(0, "Ahmedabad Property Price Trends and Appreciation", [{"Quarter": "Sep 2026", "City Rate": "6500"}, {"Quarter": "Jun 2026", "City Rate": "6450"}]),
            "sy_g": sy(0, "Gift City, Ahmedabad Property Price Trends and Appreciation", [{"Quarter": "Sep 2026", "City Rate": "10950"}])}
    rs = build_rates(CANON, {}, sy_t)
    assert one(rs, kind="city_rate", city="Ahmedabad", period="Sep 2026").avg == 6500
    assert one(rs, kind="city_rate", city="GIFT City", period="Sep 2026").avg == 10950


def test_type_status_micro_market_and_project_rows_and_unit_rent():
    t = "Ahmedabad Property Price Trends and Appreciation"
    sy_t = {"sy_a": sy(1, t, [{"Micro Market": "Sg Highway", "Rate (₹/Sq.Ft)": "7,300", "Change %": "10.7"}])
            + sy(2, t, [{"Type": "Apartment", "Rate (₹/Sq.Ft)": "6,500", "Change %": "0.8"}])
            + sy(3, t, [{"Status": "Ready To Move", "No of Project": "500", "Rate (₹/Sq.Ft)": "5,744", "Change %": "-0.7"}])
            + sy(4, "Top Residential Projects and Developers in Ahmedabad", [{"Project Name": "Venus Atlantis, Prahlad Nagar", "Rate (₹/Sq.Ft)": "11,100", "Change %": "-"}])
            + sy(6, "Rental Trends and Average Rent in Ahmedabad", [{"Unit Type": "2 Bhk", "Rate (₹)": "25,850"}])}
    rs = build_rates(CANON, {}, sy_t)
    assert one(rs, kind="micro_rate", locality="Sg Highway").change_pct == 10.7
    assert one(rs, kind="type_rate", segment="Apartment").avg == 6500
    s = one(rs, kind="status_rate", segment="Ready To Move")
    assert (s.avg, s.n) == (5744, 500)
    p = one(rs, kind="project_rate")
    assert (p.name, p.locality, p.avg, p.change_pct) == ("Venus Atlantis", "Prahlad Nagar", 11100, None)
    assert one(rs, kind="rent_unit", segment="2 Bhk").avg == 25850


def test_duplicate_rows_collapse_and_a_constant_rent_per_sqft_artefact_is_dropped():
    t = "GIFT City, Gandhinagar Property Price Trends and Appreciation"
    loc = {"Location": "Raysan", "Rate (₹/Sq.Ft)": "4,450", "Change %": "-1.6"}
    sy_t = {"sy_gg": sy(1, t, [loc, loc]) + sy(4, "Rental Trends and Average Rent in GIFT City, Gandhinagar",
                                               [{"Locality": "Kudasan", "Rate (₹/Sq.Ft)": "50", "Change %": "-"}, {"Locality": "Sargasan", "Rate (₹/Sq.Ft)": "50", "Change %": "-8.3"}])}
    rs = build_rates(CANON, {}, sy_t)
    assert len([x for x in rs if x.kind == "micro_rate"]) == 1
    assert not [x for x in rs if x.kind == "rent_sqft"]


def test_no_row_names_a_source_site():
    mb = {"cards": [{"city": "Ahmedabad", "locality": "Vatva", "low": "1", "high": "2", "avg": "1.5", "qoq_pct": "9", "period": "Jul-Sep 2026", "trend_url": "https://www.magicbricks.com/x"}],
          "types": [{"city": "Ahmedabad", "locality": "Vatva", "property_type": "Multistorey Apartment", "avg": "2900", "qoq_pct": "9.0", "low": "2128", "high": "3672"}]}
    for r in build_rates(CANON, mb, {"sy_a": sy(0, "Ahmedabad Property Price Trends and Appreciation", [{"Quarter": "Sep 2026", "City Rate": "6500"}])}):
        assert not any(w in repr(r).lower() for w in FORBIDDEN)


def test_sy_rows_groups_triples_by_table_and_row():
    got = sy_rows(sy(0, "T", [{"A": "1", "B": "2"}, {"A": "3", "B": "4"}]))
    assert got == [(0, "T", {"A": "1", "B": "2"}), (0, "T", {"A": "3", "B": "4"})]


def test_listing_extracts_become_anonymous_rates_by_property_class_with_a_minimum_count():
    from atlas_platform.intake.market_rates import segment
    row = lambda v, loc="Bopal", pt="Residential", st="Apartment", city="Ahmedabad": {"city": city, "locality": loc, "property_type": pt, "sub_type": st, "price_per_sqft": str(v), "source_platform": "SomePortal", "url": "https://x/y"}
    rows = [row(v) for v in (4000, 4200, 4400, 4600, 4800)] + [row(9, pt="Plot", st="Plot / Land")] * 6 + [row(300000000)] * 6 + [row(5000, city="Nowhere")] * 6 + [row(7000, pt="Commercial", st="Office Space")] * 4
    rs = [r for r in build_rates(CANON, {}, {}, rows) if r.kind == "listing_rate"]
    a = one(rs, locality="Bopal", segment="Apartment")
    assert (a.low, a.avg, a.high, a.n) == (4200, 4400, 4600, 5) and one(rs, locality="", segment="Apartment").n == 5  # the city row counts every locality
    assert len(rs) == 2  # 9 and 300,000,000 per sq ft are not rates; Nowhere has no page; 4 offices are below the minimum
    assert segment("Residential", "3 BHK Apartment") == "Apartment" and segment("Plot", "Plot / Land") == "Plot or land" and segment("Commercial", "Shop/Showroom") == "Shop or showroom"
    assert not any(w in repr(rs).lower() for w in ("someportal", "https"))
