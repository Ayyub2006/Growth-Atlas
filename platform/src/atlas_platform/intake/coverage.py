"""The data-coverage ledger: every staged table has a recorded disposition, so no delivered data is silently left untouched.

A table is `read` (a merge reads it: see merge_context.SOURCES, market_rates, the city/gujrera/jantri/promoter merges), `planned` (a block is
designed, with the block named), or `not_a_block` (internal plumbing, with the reason). `atlas_intake.py coverage` compares this ledger with the
tables recorded in intake.receipt and exits non-zero for any table that has no disposition: a new delivery cannot arrive and be forgotten."""

from __future__ import annotations

from fnmatch import fnmatch

# group -> (status, where it shows or the plan, [staged table names (a prefix ending in * covers a family)])
LEDGER: dict[str, tuple[str, str, list[str]]] = {
    "city listings, newest capture": ("read", "city summaries, coverage, size, locality, facets (merge_city_listings)", ["listings_other_cities", "listings_second_cities", "listings_third_cities", "listings_fourth_cities", "listings_fifth_cities", "listings_sixth_cities"]),
    "portal listings (Gujarat)": ("read", "listing places and per-portal asking detail (merge_gujarat_listings)", ["listings_*_gujarat_latest", "listings_*_gujarat_observations", "listings_*_gujarat_ob_*", "places_*"]),
    "GujRERA register": ("read", "project and unit blocks (merge_gujrera_pipeline)", ["gujrera_projects_gujarat", "gujrera_units_gujarat"]),
    "GujRERA block inventory (booked/unbooked, MacPc 2026-12-08)": ("read", "booked and unbooked units per project block, rolled up by district and status into the pipeline summary (merge_gujrera_pipeline); shown in the Project pipeline block on city pages", ["gujrera_block_inventory_gujarat"]),
    "GujRERA promoters": ("read", "Developers and builders block (web/data/promoters.json now; ext_macpc path planned)", ["gujrera_promoters_gujarat"]),
    "Jantri": ("read", "statutory land rates (merge_jantri)", ["jantri_rates_gujarat", "jantri_catalogue_gujarat"]),
    "context facts": ("read", "city context group (merge_context)", [
        "reference_parliament_metro_projects_status_june_2026", "reference_parliament_smart_cities_projects_by_city", "reference_pmay_pmay_u_city_wise_progress",
        "reference_rbi_house_price_index_city_quarterly", "reference_nhb_residex_city_hpi_assessment_prices", "reference_knightfrank_residential_market_summary_h1_2026",
        "reference_rbi_state_finances_property_revenue", "reference_nhb_tp_state_ihl_outstanding", "reference_rbi_urban_population_census",
        "reference_rbi_per_capita_nsdp_constant_prices", "reference_rbi_construction_gsva_current_prices",
        "reference_garvi_dashboard_cumulative_since_2024_04_01", "reference_census_hl01_*", "reference_gift_city_official_headline_figures", "reference_garvi_sro_office_village_map",
        "reference_parliament_metro_projects_approved_since_2024", "reference_wikidata_gujarat_settlements", "reference_parliament_metro_network_facts",
        "reference_cag_gujarat_stamp_duty_audit_chapter", "reference_wikipedia_ahmedabad_metro_article"]),
    "housing finance and economy (2026-12-03 drop)": ("read", "India housing finance page: HPI release, developer sentiment survey, current RBI rates (macro)", [
        "reference_rbi_current_rates_snapshot_2026_11", "reference_rbi_hpi_press_release_q1_2026_27", "reference_rbi_hpi_press_release_q1_2026_27_*", "reference_credai_developer_sentiment_survey_2026_answers"]),
    "asking-rate benchmarks": ("read", "Asking rates group on city pages (market_rates)", [
        "reference_magicbricks_rates_*", "reference_squareyards_rates_*", "reference_provided_atlas_complete_gujarat_listings", "reference_provided_new_platforms_gujarat_listings"]),
    "housing finance and economy": ("read", "India housing finance and economy page (macro)", [
        "reference_rbi_policy_rates_history", "reference_rbi_current_rates_snapshot_2026_11", "reference_rbi_structure_of_interest_rates", "reference_rbi_sectoral_bank_credit_outstanding",
        "reference_rbi_sibc_sectoral_credit_mar_2026", "reference_mospi_cpi_press_release_*", "reference_mospi_gdp_gva_by_sector_q1_2026_27",
        "reference_nhb_credit_ihl_outstanding_monthly_by_lender", "reference_nhb_credit_state_ihl_outstanding_2024_09_30", "reference_nhb_tp_hfc_key_indicators",
        "reference_nhb_tp_ihl_disbursement_by_region_lender", "reference_nhb_tp_ihl_outstanding_by_region_lender", "reference_nhb_tp_scb_housing_loans_by_bank_type",
        "reference_nhb_tp_state_hfc_disbursement_urban_rural", "reference_nhb_tp_state_ihl_disbursement", "reference_rbi_state_finances_full_data",
        "reference_bis_*", "reference_market_reports_anarock_propequity_quarterly", "reference_nhb_residex_press_release_headline", "reference_knightfrank_affordability_index_h1_2026",
        "reference_knightfrank_office_market_summary_h1_2026", "reference_cushman_office_net_absorption_and_leasing_q3_2026", "reference_cushman_logistics_industrial_leasing_h1_2026",
        "reference_cushman_ahmedabad_marketbeat_facts", "reference_hexahome_property_rate_trends_cities", "reference_city_listings_asking_price_levels_5_cities"]),
    "not_a_block: report narrative": ("not_a_block", "full report text whose tables are already read from their own dedicated tables (Knight Frank market summaries; NHB Trend and Progress state, lender and HFC tables); the narrative is not charted", [
        "reference_knightfrank_india_office_residential_h1_2026_*", "reference_nhb_tp_report_text_by_page",
        "reference_credai_developer_sentiment_survey_2026_text"]),
    "not_a_block: no figures": ("not_a_block", "document text with no market figures: a procurement RFP and a web-page boilerplate", [
        "reference_nhb_residex_rfp_unsold_properties", "reference_cushman_ahmedabad_marketbeat_page"]),
    "not_a_block: legal text": ("not_a_block", "Gujarat e-stamping rules (2014) and a rules notification: legal wording with no market figures; cited as a source, not charted", ["reference_garvi_rules_*"]),
    "not_a_block: geometry reference": ("not_a_block", "district bounding boxes: Atlas ships its own verified boundary files", ["reference_datameet_gujarat_districts_census2011_table"]),
    "not_a_block: plumbing": ("not_a_block", "name crosswalk used by the matchers, not a figure to show", ["reference_crosswalk_state_names"]),
    "Delhi civic reference (2026-12-04 drop)": ("read", "staged intake_delhi1204; ward population, colony to ward to AC map and DMRC stations; merged by `atlas_intake merge --dataset delhi-civic` (migration 0070) and shown on the Delhi city page and on Delhi area pages whose name matches a colony", ["delhi_wards_2022_delimitation", "delhi_colonies_2022_delimitation", "dmrc_stations", "reference_delhi_ward_*"]),
    "not_a_block: file manifest": ("not_a_block", "`index` is the drop's own file listing (name, size, source URL), written by the stager for document-only drops such as the Delhi DDA zonal-plan PDFs; it holds no figures", ["index", "reference_delhi_dda_index"]),
    "developer research (MacPc, 2026-12-12)": ("planned", "Developer profile pages (/gujarat/developers/{slug}): website and group, past and planned projects, dated and linked mentions; tables ext_macpc.developer_web, developer_project_ext, developer_mention (migration 0090), served by GET /api/v1/developers/research; the merge is built when the first delivery arrives; spec docs/platform/MACPC_DEVELOPER_INTAKE_SPEC_20261212.md", ["developer_web*", "developer_project_ext*", "developer_mention*"]),
    "context pages (Gujarat)": ("read", "planning notices (context routes)", ["context_*_gujarat"]),
}


def _covers(pattern: str, table: str) -> bool:
    return fnmatch(table, pattern)


def disposition(table: str) -> tuple[str, str, str] | None:
    """(group, status, where) for a staged table name, or None when no group covers it."""
    for group, (status, where, pats) in LEDGER.items():
        if any(_covers(p, table) for p in pats):
            return group, status, where
    return None


def uncovered(tables: list[str]) -> list[str]:
    return sorted(t for t in tables if disposition(t) is None)


def summary(tables: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for t in sorted(tables):
        d = disposition(t)
        out.setdefault(f"{d[1]}: {d[0]}" if d else "NO DISPOSITION", []).append(t)
    return out
