"""The developers/builders rollup (MacPc's public GujRERA promoter batches joined to Atlas's stored register on the exact reg_no)."""

from atlas_platform.promoters import rollup

PROJECTS = [  # Atlas's stored snapshot: reg_no, name, district, locality_slug, start_year, ptype
    {
        "reg_no": "R1",
        "name": "Alpha One",
        "district": "Ahmedabad",
        "locality_slug": "bopal",
        "start_year": 2020,
        "ptype": "Residential",
    },
    {
        "reg_no": "R2",
        "name": "Alpha Two",
        "district": "Ahmedabad",
        "locality_slug": "shela",
        "start_year": 2023,
        "ptype": "Residential",
    },
    {
        "reg_no": "R3",
        "name": "Beta One",
        "district": "Ahmedabad",
        "locality_slug": "bopal",
        "start_year": 2021,
        "ptype": "Commercial",
    },
    {
        "reg_no": "R4",
        "name": "Solo House",
        "district": "Ahmedabad",
        "locality_slug": None,
        "start_year": 2019,
        "ptype": "Residential",
    },
    {
        "reg_no": "R5",
        "name": "Not read yet",
        "district": "Ahmedabad",
        "locality_slug": "bopal",
        "start_year": 2024,
        "ptype": "Residential",
    },
    {
        "reg_no": "R6",
        "name": "Gift Tower",
        "district": "Gandhinagar",
        "locality_slug": "gift-city-dta",
        "start_year": 2022,
        "ptype": "Commercial",
    },
]
BATCH = [  # one row per looked-up project, as MacPc delivers it
    {
        "reg_no": "R1",
        "promoter_id": "P1",
        "promoter_name": "Alpha Builders LLP",
        "promoter_type": "LIMITED LIABILITY PARTNERSHIP FIRM",
        "name_withheld": "False",
    },
    {
        "reg_no": "R2",
        "promoter_id": "P1",
        "promoter_name": "Alpha Builders LLP",
        "promoter_type": "LIMITED LIABILITY PARTNERSHIP FIRM",
        "name_withheld": "False",
    },
    {
        "reg_no": "R3",
        "promoter_id": "P2",
        "promoter_name": "Beta Infra Private Limited",
        "promoter_type": "COMPANY",
        "name_withheld": "False",
    },
    {
        "reg_no": "R4",
        "promoter_id": "P3",
        "promoter_name": "",
        "promoter_type": "Individual/Propritorship",
        "name_withheld": "True",
    },
    {
        "reg_no": "R6",
        "promoter_id": "P4",
        "promoter_name": "Gift Developers",
        "promoter_type": "COMPANY",
        "name_withheld": "False",
    },
    {
        "reg_no": "ZZ",
        "promoter_id": "P9",
        "promoter_name": "Not in Atlas",
        "promoter_type": "COMPANY",
        "name_withheld": "False",
    },
]


def test_rollup_ranks_named_promoters_counts_withheld_and_reports_coverage_against_the_snapshot():
    out = rollup(BATCH, PROJECTS, as_of="2026-11-24")
    a = out["districts"]["Ahmedabad"]
    assert (a["total"], a["named"], a["withheld"], a["not_read"]) == (
        5,
        3,
        1,
        1,
    )  # R5 not read; ZZ is not an Atlas project
    names = [p["name"] for p in out["promoters"] if p["district"] == "Ahmedabad"]
    assert names == [
        "Alpha Builders LLP",
        "Beta Infra Private Limited",
    ]  # ranked by projects, individuals' names never listed
    alpha = out["promoters"][0]
    assert (alpha["projects"], alpha["areas"]) == (2, {"bopal": 1, "shela": 1})
    assert alpha["first_start"] == 2020 and alpha["last_start"] == 2023
    assert out["by_area"]["bopal"][0]["name"] == "Alpha Builders LLP"
    cov = out["area_coverage"]["bopal"]  # R1 + R3 named, R5 not read yet
    assert (cov["total"], cov["named"], cov["withheld"], cov["not_read"]) == (3, 2, 0, 1)
    assert "Not in Atlas" not in str(
        out
    )  # a lookup for a reg_no Atlas does not hold is dropped, never shown
    assert out["districts"]["Gandhinagar"]["named"] == 1 and out["as_of"] == "2026-11-24"


def _keys(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield str(k).lower()
            yield from _keys(v)
    elif isinstance(o, list):
        for v in o:
            yield from _keys(v)


def test_rollup_never_emits_a_withheld_individual_name_or_contacts():
    out = rollup(BATCH, PROJECTS, as_of="2026-11-24")
    assert out["districts"]["Ahmedabad"]["withheld"] == 1  # the individual is COUNTED, never named
    assert not {"mobile", "email", "pan", "phone", "contact"} & set(
        _keys(out)
    )  # no contact or identity fields exist in the output


def test_same_registered_name_under_several_promoter_records_is_one_developer():
    """GujRERA creates a promoter record per registration: one company appears under many promoter_id values and in different letter case.
    Developers are grouped by NORMALISED registered name + type (the data carries no PAN / company number); the merged record count is kept."""
    projects = [
        {
            "reg_no": f"R{i}",
            "name": f"P{i}",
            "district": "Ahmedabad",
            "locality_slug": "bopal",
            "start_year": 2020 + i,
            "ptype": "Residential",
        }
        for i in range(1, 6)
    ]
    batch = [
        {
            "reg_no": "R1",
            "promoter_id": "10",
            "promoter_name": "Adani Township and Real Estate Company Pvt. Ltd.",
            "promoter_type": "COMPANY",
            "name_withheld": "False",
        },
        {
            "reg_no": "R2",
            "promoter_id": "11",
            "promoter_name": "ADANI TOWNSHIP AND REAL ESTATE COMPANY PRIVATE LIMITED",
            "promoter_type": "COMPANY",
            "name_withheld": "False",
        },
        {
            "reg_no": "R3",
            "promoter_id": "12",
            "promoter_name": "adani township and real estate company private limited",
            "promoter_type": "COMPANY",
            "name_withheld": "False",
        },
        {
            "reg_no": "R4",
            "promoter_id": "13",
            "promoter_name": "Shreeji Developers",
            "promoter_type": "PARTNERSHIP FIRM",
            "name_withheld": "False",
        },
        {
            "reg_no": "R5",
            "promoter_id": "14",
            "promoter_name": "Shreeji Developers",
            "promoter_type": "LIMITED LIABILITY PARTNERSHIP FIRM",
            "name_withheld": "False",
        },
    ]
    out = rollup(batch, projects, as_of="2026-11-24")
    names = {(p["name"], p["type"]): p for p in out["promoters"]}
    adani = [p for p in out["promoters"] if "adani" in p["name"].lower()]
    assert (
        len(adani) == 1 and adani[0]["projects"] == 3 and adani[0]["records"] == 3
    )  # merged; the three records are kept as a count
    assert (
        adani[0]["name"] == "ADANI TOWNSHIP AND REAL ESTATE COMPANY PRIVATE LIMITED"
    )  # the most common spelling is displayed
    assert (
        len([p for p in out["promoters"] if p["name"].lower() == "shreeji developers"]) == 2
    )  # same name, different constitution: NOT merged
    assert len(names) == 3


def test_a_rebuild_that_reads_fewer_promoters_in_any_district_is_refused():
    from atlas_platform.promoters import coverage_regressions
    old = {"districts": {"Ahmedabad": {"named": 100, "withheld": 10}, "Surat": {"named": 50, "withheld": 5}}}
    assert coverage_regressions(old, {"districts": {"Ahmedabad": {"named": 105, "withheld": 10}, "Surat": {"named": 50, "withheld": 5}}}) == []
    bad = coverage_regressions(old, {"districts": {"Ahmedabad": {"named": 105, "withheld": 10}}})
    assert len(bad) == 1 and bad[0].startswith("Surat")


def test_overflow_lists_keep_the_full_project_list_only_for_builders_over_the_cap():
    from atlas_platform.promoters import overflow_lists

    out = rollup(BATCH, PROJECTS, as_of="2026-11-24", keep_projects=10**6)
    assert overflow_lists(out, cap=6) == {}
    alpha = overflow_lists(out, cap=1)
    key = "alpha-builders-llp|limited-liability-partnership-firm|Ahmedabad"
    assert [x["reg_no"] for x in alpha[key]] == ["R2", "R1"]  # newest start first, both projects kept
    assert all(len(v) > 1 for v in alpha.values())
