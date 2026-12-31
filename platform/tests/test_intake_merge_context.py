"""Government and market context facts: name matching (exact/folded only), per-dataset reduction, state vs city scope, no invented numbers."""

from atlas_platform.intake.merge_context import build_facts

CANON = [("Delhi", "Delhi"), ("Haryana", "Gurugram"), ("Karnataka", "Bengaluru"), ("Maharashtra", "Mumbai"), ("Uttar Pradesh", "Noida")]


def pick(facts, **kw):
    return [f for f in facts if all(getattr(f, k) == v for k, v in kw.items())]


def one(facts, **kw):
    r = pick(facts, **kw)
    assert len(r) == 1, (kw, r)
    return r[0]


def test_metro_sums_km_counts_projects_and_weights_progress_by_length():
    src = {"metro": [
        {"city": "Bengaluru", "state": "Karnataka", "length_km": "72", "physical_progress_pct": "90"},
        {"city": "Bengaluru", "state": "Karnataka", "length_km": "28", "physical_progress_pct": "50"},
        {"city": "Agra", "state": "Uttar Pradesh", "length_km": "10", "physical_progress_pct": "80"}]}  # not a canon city
    f = build_facts(CANON, src)
    assert one(f, indicator="metro_km", city="Bengaluru").value == 100
    assert one(f, indicator="metro_projects", city="Bengaluru").value == 2
    assert one(f, indicator="metro_progress_pct", city="Bengaluru").value == 78.8  # (72*90 + 28*50) / 100
    assert not pick(f, city="Agra")


def test_pmay_sums_a_cities_municipal_corporations_and_ignores_other_bodies():
    row = lambda st, name, typ, sanc, done, rel: {"state": st, "city": name, "urban_body_type": typ, "houses_sanctioned": sanc,
                                                    "houses_completed": done, "central_assistance_released_cr": rel}
    src = {"pmay": [
        row("Delhi (UT)", "East Delhi Municipal Corporation", "Municipal Corporation", "2001", "2001", "30.5"),
        row("Delhi (UT)", "South Delhi Municipal Corporation", "Municipal Corporation", "10108", "10108", "150"),
        row("Delhi (UT)", "Delhi Cantonment", "Cantonment Board", "500", "400", "5"),
        row("Maharashtra", "State / City / Urban Area Central Central Greater Mumbai Municipal Corporation", "Municipal Corporation", "141515", "137793", "2000"),
        row("Haryana", "Gurugram", "Municipal Corporation", "12509", "12146", "180")]}
    f = build_facts(CANON, src)
    assert one(f, indicator="pmay_houses_sanctioned", city="Delhi").value == 12109
    assert one(f, indicator="pmay_houses_completed", city="Delhi").value == 12109
    assert one(f, indicator="pmay_houses_sanctioned", city="Mumbai").value == 141515
    assert one(f, indicator="pmay_houses_sanctioned", city="Gurugram").value == 12509


def test_rbi_hpi_gives_each_quarter_and_a_year_on_year_change_for_the_latest():
    q = lambda quarter, idx, base="2022-23": {"base_year": base, "quarter": quarter, "city": "Delhi", "index": idx}
    src = {"rbi_hpi": [q("Q4.2024-25", "110"), q("Q4.2025-26", "121"), q("Q3.2025-26", "119"), q("Q4.2024-25", "340", "2010-11")]}
    f = build_facts(CANON, src)
    assert one(f, indicator="hpi_index", city="Delhi", period="Q4 2025-26").value == 121
    assert len(pick(f, indicator="hpi_index", city="Delhi")) == 3  # the 2010-11 base series is not mixed in
    yoy = one(f, indicator="hpi_yoy_pct", city="Delhi")
    assert (yoy.period, round(float(yoy.value), 1)) == ("Q4 2025-26", 10.0)


def test_knight_frank_ncr_row_fans_out_to_ncr_cities_and_is_labelled_a_region():
    src = {"knight_frank": [
        {"city": "NCR", "price_inr_sqft_h1_2026": "", "price_yoy_pct_h1_2026": "", "sales_h1_2026": "24862", "sales_yoy_pct_h1_2026": "-7",
         "quarters_to_sell": "7.9", "launches_h1_2026": "23877"},
        {"city": "Mumbai", "price_inr_sqft_h1_2026": "14948", "price_yoy_pct_h1_2026": "4", "sales_h1_2026": "47355", "sales_yoy_pct_h1_2026": "1",
         "quarters_to_sell": "6.5", "launches_h1_2026": "49161"}]}
    f = build_facts(CANON, src)
    n = one(f, indicator="kf_sales_h1", city="Gurugram")
    assert (n.value, n.label) == (24862, "NCR region")
    assert one(f, indicator="kf_price_psf", city="Mumbai").value == 14948
    assert not pick(f, indicator="kf_price_psf", city="Delhi")  # blank stays absent, never zero


def test_state_level_stamp_duty_prefers_accounts_then_revised_then_budget_and_says_which():
    r = lambda fy, a, rv, b: {"state": "NCT Delhi", "budget_head": "I.A.2.ii: Stamps and Registration Fees", "fiscal_year": fy,
                              "accounts_rs_crore": a, "revised_rs_crore": rv, "budget_rs_crore": b}
    src = {"stamp": [r("2023-2024", "6000", "5900", "5800"), r("2024-2025", "", "6500", "6400"), r("2025-2026", "", "", "7000")]}
    f = build_facts(CANON, src)
    assert [(x.period, x.value, x.label) for x in sorted(pick(f, indicator="stamp_duty_revenue", state="Delhi"), key=lambda x: x.period)] == [
        ("2023-2024", 6000, "accounts"), ("2024-2025", 6500, "revised estimate"), ("2025-2026", 7000, "budget estimate")]
    assert all(x.scope == "state" and x.city == "" for x in pick(f, indicator="stamp_duty_revenue"))


def test_unmatched_and_review_level_names_never_attach():
    src = {"metro": [{"city": "Gurgaon Rural", "state": "Haryana", "length_km": "9", "physical_progress_pct": "10"},
                     {"city": "Noida", "state": "Delhi", "length_km": "5", "physical_progress_pct": "10"}]}  # right city, wrong state
    assert build_facts(CANON, src) == []


# ---- the database path: gate, rebuild, accumulate -------------------------------------------------------------------------------------

from atlas_platform.intake.merge_context import merge_context


def stage_reference(pg, schema, drop_id, *, cls="reference", pii="{}", loaded=None):
    pg.execute(f'CREATE SCHEMA "{schema}"')
    pg.execute(f'CREATE TABLE "{schema}"."reference_parliament_metro_projects_status_june_2026" (serial text, project text, city text, state text, length_km text, physical_progress_pct text, sanctioned_note text)')
    pg.execute(f'INSERT INTO "{schema}"."reference_parliament_metro_projects_status_june_2026" VALUES (\'1\', \'P\', \'Delhi\', \'Delhi\', \'65.2\', \'82.2\', \'\')')
    pg.execute("INSERT INTO intake.drop (id, source, staging_schema, status) VALUES (%s, 'macpc', %s, 'staged')", (drop_id, schema))
    pg.execute("INSERT INTO intake.receipt (drop_id, table_name, staging_table, file_sha256, bytes, rows_expected, rows_loaded, classified_as, match_basis, pii_columns, columns, status) "
               "VALUES (%s, 'reference/x', 'reference_parliament_metro_projects_status_june_2026', 'abc', 1, 1, %s, %s, 'family', %s, '[]', 'ok')",
               (drop_id, 1 if loaded is None else loaded, cls, pii))


def publish_delhi_page(pg):
    from atlas_platform.intake.merge import merge_city_listings
    from tests.test_intake_merge_detail import rows_saket, stage
    stage(pg, "intake_pg0", "pg0", rows_saket())
    merge_city_listings(pg, "intake_pg0", "pg0")
    st = pg.execute("INSERT INTO area (level, name) VALUES ('state', 'Delhi') ON CONFLICT DO NOTHING RETURNING id").fetchone()
    if st:
        pg.execute("INSERT INTO area (level, name, parent_id) VALUES ('city', 'Delhi', %s) ON CONFLICT DO NOTHING", (st[0],))


def test_merge_context_writes_facts_for_pages_that_exist_and_is_idempotent(pg):
    stage_reference(pg, "intake_c1", "c1")
    publish_delhi_page(pg)
    assert merge_context(pg, "intake_c1", "c1") == 3
    assert merge_context(pg, "intake_c1", "c1") == 3
    rows = pg.execute("SELECT indicator, value FROM published.context_fact ORDER BY indicator").fetchall()
    assert [(r[0], float(r[1])) for r in rows] == [("metro_km", 65.2), ("metro_progress_pct", 82.2), ("metro_projects", 1.0)]


def test_merge_context_refuses_a_receipt_that_is_not_a_clean_reference(pg):
    import pytest
    stage_reference(pg, "intake_c2", "c2", cls="city_listings")
    with pytest.raises(ValueError, match="classified"):
        merge_context(pg, "intake_c2", "c2")
    stage_reference(pg, "intake_c3", "c3", loaded=7)
    with pytest.raises(ValueError, match="rows differ"):
        merge_context(pg, "intake_c3", "c3")


def test_ndmc_row_for_delhi_attaches_to_the_delhi_page():
    src = {"smart_cities": [{"city": "NDMC", "state": "Delhi", "projects": "127", "cost_rs_crore": "997", "completed_projects": "121", "completed_cost_rs_crore": "884"}]}
    assert one(build_facts(CANON, src), indicator="sc_projects", city="Delhi").value == 127


def test_state_series_use_one_price_base_convert_lakh_to_crore_and_skip_all_india():
    src = {"gsva_construction": [
        {"state": "Delhi", "price_base": "2011-12", "period": "2022-23", "construction_gsva_rs_lakh": "4758359"},
        {"state": "Delhi", "price_base": "2004-05", "period": "2022-23", "construction_gsva_rs_lakh": "1"},  # other base: never mixed
        {"state": "ALL INDIA", "price_base": "2011-12", "period": "2022-23", "construction_gsva_rs_lakh": "9"}],
        "urban_pop": [{"state": "Delhi", "period": "2011", "urban_population_thousands": "16369"}, {"state": "Delhi", "period": "2001", "urban_population_thousands": "12906"}]}
    f = build_facts(CANON, src)
    assert one(f, indicator="construction_gsva", state="Delhi").value == 47583.59
    assert one(f, indicator="urban_population", period="2011").value == 16369
    assert not pick(f, state="ALL INDIA")


def test_near_misses_name_rows_in_a_page_state_whose_city_matched_nothing():
    from atlas_platform.intake.merge_context import near_misses
    src = {"smart_cities": [{"city": "Lutyens Zone", "state": "Delhi"}, {"city": "NDMC", "state": "Delhi"}, {"city": "Surat", "state": "Gujarat"}]}
    assert near_misses(CANON, src) == [("smart_cities", "Delhi", "Lutyens Zone")]


GU = [("Gujarat", "Ahmedabad"), ("Gujarat", "GIFT City"), ("Gujarat", "Surat")]


def test_registration_reads_times_as_hours_and_attaches_to_the_state():
    f = build_facts(GU, {"registration": [{"property_type": "Property Registration", "applications_received": "5132800", "applications_processed": "5098621",
                                           "avg_time_to_approval": "1 Day 1 Hour 12 Minute", "median_time": "1 Hour 01 Minute", "avg_fee_inr": "11480.71"}]})
    assert one(f, indicator="reg_hours_avg:Property Registration").value == 25.2 and one(f, indicator="reg_hours_avg:Property Registration").scope == "state"
    assert one(f, indicator="reg_fee_avg:Property Registration").value == 11480.71


def test_census_households_split_total_rural_urban_per_district_and_sum_to_the_total():
    row = lambda kind, t, g, l, d: {"area_name": "District - Ahmedabad", "total_rural_urban": kind, "number_of_households_with_condition_of_census_house_as": t, "col_9": g, "col_10": l, "col_11": d}
    f = build_facts(GU, {"census_hh": [row("Total", "100", "70", "25", "5"), row("Rural", "40", "20", "18", "2"),
                                        {"area_name": "STATE - GUJARAT", "total_rural_urban": "Total", "number_of_households_with_condition_of_census_house_as": "1000", "col_9": "800", "col_10": "150", "col_11": "50"}]})
    assert one(f, indicator="hh_good_total", city="Ahmedabad").value + one(f, indicator="hh_livable_total", city="Ahmedabad").value + one(f, indicator="hh_dilapidated_total", city="Ahmedabad").value == 100
    assert one(f, indicator="hh_total_rural", city="Ahmedabad").value == 40 and one(f, indicator="hh_total_total", scope="state").value == 1000


def test_sro_maps_gujarati_districts_counts_offices_and_villages_once_and_reports_the_unmapped():
    from atlas_platform.intake.merge_context import unmapped_sro
    r = lambda d, a, v: {"district_gu": d, "sro_office_gu": a, "sro_address_en": a, "village_or_ward_en": v}
    rows = [r("સુરત", "Athwa office", "ADAJAN"), r("સુરત", "Athwa office", "ADAJAN"), r("સુરત", "Athwa office", "PAL"), r("સુરત", "Udhna office", "UDHNA"), r("VZJ<,L", "x", "y")]
    f = build_facts(GU, {"sro": rows})
    assert one(f, indicator="sro_offices", city="Surat").value == 2 and one(f, indicator="sro_villages:Athwa office", city="Surat").value == 2
    assert unmapped_sro(rows) == ["VZJ<,L"]


def test_gift_headlines_attach_to_gift_city_and_metro_approved_sums_a_city():
    f = build_facts(GU + [("Delhi", "Delhi")], {"gift": [{"metric": "area_allotted_lower_bound", "value": "29", "unit": "million sq ft", "as_of": "undated", "verification": "verified"}],
                                                 "metro_approved": [{"city": "Delhi", "state": "Delhi", "length_km": "20.7", "cost_rs_crore": "8400"}, {"city": "Delhi", "state": "Delhi", "length_km": "10", "cost_rs_crore": "100"}]})
    assert one(f, indicator="area_allotted_lower_bound", city="GIFT City").label == "verified"
    assert one(f, indicator="metro_approved_km", city="Delhi").value == 30.7 and one(f, indicator="metro_approved_projects", city="Delhi").value == 2


def test_settlement_population_attaches_only_where_stated_and_says_the_year_is_not():
    f = build_facts(GU, {"settlements": [{"name": "Surat", "population": "4467797", "type": "big city"}, {"name": "Ahmedabad", "population": "", "type": "big city"}, {"name": "Nowhere", "population": "5", "type": "town"}]})
    assert one(f, indicator="population", city="Surat").value == 4467797 and "not stated" in one(f, indicator="population", city="Surat").period
    assert len(f) == 1


# ---- the same database path for the asking-rate and housing-finance merges (a merge that only ran on production once had a use-before-assign bug) ----------------

def stage_table(pg, schema, drop_id, table, cols, rows, *, receipt=True):
    pg.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
    pg.execute(f'CREATE TABLE "{schema}"."{table}" ({", ".join(c + " text" for c in cols)})')
    for r in rows:
        pg.execute(f'INSERT INTO "{schema}"."{table}" VALUES ({", ".join(["%s"] * len(cols))})', r)
    pg.execute("INSERT INTO intake.drop (id, source, staging_schema, status) VALUES (%s, 'macpc', %s, 'staged') ON CONFLICT DO NOTHING", (drop_id, schema))
    pg.execute("INSERT INTO intake.receipt (drop_id, table_name, staging_table, file_sha256, bytes, rows_expected, rows_loaded, classified_as, match_basis, pii_columns, columns, status) "
               "VALUES (%s, %s, %s, 'abc', 1, %s, %s, 'reference', 'family', '{}', '[]', 'ok')", (drop_id, "reference/" + table, table, len(rows), len(rows)))


def test_merge_market_rates_and_macro_write_their_tables_and_are_idempotent(pg):
    from atlas_platform.intake.macro import merge_macro
    from atlas_platform.intake.market_rates import merge_market_rates
    publish_delhi_page(pg)
    stage_table(pg, "intake_mr1", "mr1", "reference_provided_atlas_complete_gujarat_listings", ("city", "locality", "property_type", "sub_type", "price_per_sqft"),
                [("Delhi", "Saket", "Residential", "Apartment", str(9000 + i * 100)) for i in range(6)])
    assert merge_market_rates(pg, "intake_mr1", "mr1") == merge_market_rates(pg, "intake_mr1", "mr1") == 2  # Saket and the city row, one apartment class
    assert pg.execute("SELECT count(*) FROM published.market_rate WHERE kind = 'listing_rate'").fetchone()[0] == 2
    stage_table(pg, "intake_mc1", "mc1", "reference_rbi_policy_rates_history", ("effective_date", "bank_rate", "repo", "reverse_repo", "sdf", "msf", "crr", "slr"),
                [("2026-06-06", "5.75", "5.5", "", "", "5.75", "3", "18")])
    assert merge_macro(pg, "intake_mc1", "mc1") == merge_macro(pg, "intake_mc1", "mc1") == 5
    assert pg.execute("SELECT value FROM published.macro_point WHERE series = 'Repo rate'").fetchone()[0] == 5.5


CAG = ("CHAPTER-V STAMP DUTY ... Sl. No. Category No. of Amount cases (` in crore) 1. Performance Audit of “IT Audit of gARVI- System 1 - of registration of documents” "
       "2. Follow-up Audit of “Performance Audit of Levy and Collection of Stamp Duty and Registration Fees” 1 81.32 3. Misclassification of documents 36 5.03 "
       "4. Undervaluation of property 48 15.82 5. Short levy of stamp duty and registration fees 15 4.52 6. Other irregularities 64 7.24 Total 165 113.93 During the course")


def test_audit_table_is_read_from_the_chapter_wording_and_totals_match():
    f = build_facts(GU, {"audit": [{"section": "page 1", "text": CAG}]})
    cases = {x.indicator.split(":", 1)[1]: x.value for x in pick(f, indicator="audit_cases:Total") + [y for y in f if y.indicator.startswith("audit_cases:") and not y.indicator.endswith("Total")]}
    crore = {y.indicator.split(":", 1)[1]: y.value for y in f if y.indicator.startswith("audit_crore:")}
    assert crore["Undervaluation of property"] == 15.82 and cases["Misclassification of documents"] == 36
    assert round(sum(v for k, v in crore.items() if k != "Total"), 2) == crore["Total"] == 113.93  # the categories add up to the chapter's total
    assert all(x.scope == "state" for x in f)


def test_metro_article_sentence_gives_network_length_and_stations_only_when_present():
    ok = {"metro_article": [{"section": "p", "text": "The Ahmedabad Metro is arapid transit system. Currently the network is68.23km (42.396mi)long and has53operational stations.[6] The"}]}
    f = build_facts(GU, ok)
    assert one(f, indicator="metro_network_km", city="Ahmedabad").value == 68.23 and one(f, indicator="metro_stations", city="Ahmedabad").value == 53
    assert build_facts(GU, {"metro_article": [{"section": "p", "text": "no figures here"}]}) == []


def test_pmay_development_authorities_attach_to_noida_and_greater_noida_separately():
    canon = [("Uttar Pradesh", "Noida"), ("Uttar Pradesh", "Greater Noida")]
    row = lambda n, sanc: {"state": "Uttar Pradesh", "city": n, "urban_body_type": "Development Authority", "houses_sanctioned": sanc, "houses_completed": "1", "central_assistance_released_cr": "2"}
    f = build_facts(canon, {"pmay": [row("NOIDA DEVELOPMENT AUTHORITY", "4797"), row("GREATER NOIDA DEVELOPMENT AUTHORITY", "12068")]})
    assert one(f, indicator="pmay_houses_sanctioned", city="Noida").value == 4797
    g = one(f, indicator="pmay_houses_sanctioned", city="Greater Noida")
    assert (g.value, g.label) == (12068, "1 development authority")


def test_stamp_duty_zero_is_not_reported_and_becomes_no_fact():
    r = lambda fy, a, rv, b: {"state": "NCT Delhi", "budget_head": "I.A.2.ii: Stamps and Registration Fees", "fiscal_year": fy, "accounts_rs_crore": a, "revised_rs_crore": rv, "budget_rs_crore": b}
    f = build_facts(CANON, {"stamp": [r("1990-1991", "0.0", "", ""), r("2023-2024", "6000", "", "")]})
    assert [x.period for x in pick(f, indicator="stamp_duty_revenue")] == ["2023-2024"]
