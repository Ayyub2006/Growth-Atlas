"""Developer facts rollup: per-project unit, inventory, date and price facts keyed by the register's reg_no (plan 2026-12-12 Task 1)."""

from atlas_platform.developer_facts import build_facts, link_projects

REG = [
    {"reg_no": "PR/A/1", "name": "Alpha Heights", "start_date": "2020-01-01", "completion_date": "2024-12-31", "price_min": "4000000", "price_max": "9000000", "price_quality": "ok"},
    {"reg_no": "PR/B/2", "name": "Beta  Residency!", "start_date": "2019-05-05", "completion_date": "2023-05-05", "price_min": "", "price_max": "", "price_quality": "bad"},
    {"reg_no": "PR/C/3", "name": "Twin", "start_date": "2021-01-01", "completion_date": "2025-01-01", "price_min": "", "price_max": "", "price_quality": ""},
    {"reg_no": "PR/C/4", "name": "Twin", "start_date": "2021-01-01", "completion_date": "2025-01-01", "price_min": "", "price_max": "", "price_quality": ""},
]


def proj(prj, rera, name, s="2020-01-01", c="2024-12-31", status="ongoing", ext="[]", land="", cost=""):
    return {"prj_reg_id": prj, "rera_no": rera, "name": name, "start_date": s, "completion_date": c, "status": status,
            "extensions": ext, "land_area": land, "area_unit_src": "sqm", "estimated_cost": cost, "total_cost": cost}


def test_exact_reg_no_link_wins():
    links = link_projects(REG, [proj("1", "PR/A/1", "Different Name")])
    assert links == {"1": ("PR/A/1", "rera")}


def test_name_and_dates_link_when_rera_missing_and_unique():
    links = link_projects(REG, [proj("2", None, "BETA RESIDENCY", "2019-05-05", "2023-05-05")])
    assert links == {"2": ("PR/B/2", "name_dates")}


def test_ambiguous_name_and_dates_is_not_linked():
    assert link_projects(REG, [proj("3", None, "Twin", "2021-01-01", "2025-01-01")]) == {}


def test_two_projects_claiming_one_register_row_are_both_dropped():
    p = [proj("5", None, "Beta Residency", "2019-05-05", "2023-05-05"), proj("6", None, "Beta residency", "2019-05-05", "2023-05-05")]
    assert link_projects(REG, p) == {}


def test_block_basis_wins_and_dedupes_latest_observation():
    units = [{"prj_reg_id": "1", "unit_class": "residential", "bhk": "2 BHK", "units_total": "100", "units_booked": "", "carpet_area": "50", "label": "flat"}]
    blocks = [
        {"prj_reg_id": "1", "block_key": "A", "units_booked": "5", "units_unbooked": "5", "observed_at": "2026-12-08T10:00:00+00:00"},
        {"prj_reg_id": "1", "block_key": "A", "units_booked": "8", "units_unbooked": "2", "observed_at": "2026-12-10T10:00:00+00:00"},
        {"prj_reg_id": "1", "block_key": "B", "units_booked": "10", "units_unbooked": "20", "observed_at": "2026-12-10T10:00:00+00:00"},
    ]
    f = build_facts(REG, [proj("1", "PR/A/1", "Alpha Heights")], units, blocks)["PR/A/1"]
    assert (f["units"], f["booked"], f["unbooked"], f["basis"]) == (40, 18, 22, "block")


def test_units_table_gives_total_only_never_booked():
    units = [{"prj_reg_id": "1", "unit_class": "residential", "bhk": "2 BHK", "units_total": "30", "units_booked": "7", "carpet_area": "50", "label": "flat"}]
    f = build_facts(REG, [proj("1", "PR/A/1", "Alpha Heights")], units, [])["PR/A/1"]
    assert (f["units"], f["booked"], f["unbooked"], f["basis"]) == (30, None, None, "units")


def test_blank_and_zero_text_become_none():
    f = build_facts(REG, [proj("1", "PR/A/1", "Alpha Heights", land="", cost="")], [], [])["PR/A/1"]
    assert f["units"] is None and f["land_sqft"] is None and f["cost"] is None and f["basis"] is None


def test_bhk_sizes_use_only_plausible_per_unit_carpet_values_weighted_by_units():
    units = [
        {"prj_reg_id": "1", "unit_class": "residential", "bhk": "2.0", "units_total": "10", "units_booked": "", "carpet_area": "50", "label": "flat"},
        {"prj_reg_id": "1", "unit_class": "residential", "bhk": "2.0", "units_total": "30", "units_booked": "", "carpet_area": "60", "label": "flat"},
        {"prj_reg_id": "1", "unit_class": "residential", "bhk": "3.0", "units_total": "10", "units_booked": "", "carpet_area": "5000", "label": "flat"},
        {"prj_reg_id": "1", "unit_class": "commercial", "bhk": "", "units_total": "5", "units_booked": "", "carpet_area": "40", "label": "shop"},
    ]
    f = build_facts(REG, [proj("1", "PR/A/1", "Alpha Heights")], units, [])["PR/A/1"]
    avg_sqm = (10 * 50 + 30 * 60) / 40
    assert f["bhk_sqft"] == {"2 BHK": [round(avg_sqm * 10.7639), 40]}  # the 5,000 sqm line (a total, not per unit) is dropped
    assert f["bhk"] == {"2 BHK": 40, "3 BHK": 10}
    assert f["classes"] == {"residential": 50, "commercial": 5}
    assert "carpet_sqft_total" not in f


def test_extensions_counted_from_json_list():
    f = build_facts(REG, [proj("1", "PR/A/1", "Alpha Heights", ext='["EX1", "EX2"]')], [], [])["PR/A/1"]
    assert f["ext"] == 2


def test_never_emits_completed_units_or_months_delayed():
    f = build_facts(REG, [proj("1", "PR/A/1", "Alpha Heights")], [], [])["PR/A/1"]
    assert not {"units_completed", "months_delayed"} & set(f)


def test_price_only_when_quality_ok():
    ok = build_facts(REG, [proj("1", "PR/A/1", "Alpha Heights")], [], [])["PR/A/1"]
    bad = build_facts(REG, [proj("2", "PR/B/2", "Beta Residency")], [], [])["PR/B/2"]
    assert (ok["price_min"], ok["price_max"]) == (4000000.0, 9000000.0)
    assert (bad["price_min"], bad["price_max"]) == (None, None)
