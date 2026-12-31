"""GujRERA pipeline: district x status aggregates from the v6 projects + units; gated on both receipts; replaces nothing."""

import pytest

from atlas_platform.intake.merge_gujrera_pipeline import PROJECTS, UNITS, merge_gujrera_pipeline

PCOLS = "(prj_reg_id text, district_id text, status text, completion_date text, observed_at text, months_delayed text)"
UCOLS = "(prj_reg_id text, unit_class text, units_total text)"


def stage(
    pg,
    schema,
    drop_id,
    projects,
    units,
    *,
    p_cls="gujrera_projects",
    u_cls="gujrera_units",
    u_basis="shape",
    status="staged",
):
    pg.execute(f'CREATE SCHEMA "{schema}"')
    pg.execute(
        "INSERT INTO intake.drop (id, source, staging_schema, status) VALUES (%s, 'macpc', %s, %s)",
        (drop_id, schema, status),
    )
    pg.execute(f'CREATE TABLE "{schema}"."{PROJECTS}" {PCOLS}')
    pg.execute(f'CREATE TABLE "{schema}"."{UNITS}" {UCOLS}')
    for r in projects:
        pg.execute(f'INSERT INTO "{schema}"."{PROJECTS}" VALUES (%s,%s,%s,%s,%s,%s)', r)
    for r in units:
        pg.execute(f'INSERT INTO "{schema}"."{UNITS}" VALUES (%s,%s,%s)', r)
    for t, rows, cls, basis in (
        (PROJECTS, projects, p_cls, "shape"),
        (UNITS, units, u_cls, u_basis),
    ):
        pg.execute(
            "INSERT INTO intake.receipt (drop_id, table_name, staging_table, file_sha256, bytes, rows_expected, rows_loaded, classified_as, match_basis, pii_columns, columns, status) "
            "VALUES (%s, %s, %s, 'abc', 1, %s, %s, %s, %s, '{}', '[]', 'ok')",
            (drop_id, t, t, len(rows), len(rows), cls, basis),
        )


OBS = "2026-11-26 10:00:00+00"
P = [
    ("1", "GJ-AHMEDABAD", "new", "2029-01-01", OBS, "0"),
    (
        "2",
        "GJ-AHMEDABAD",
        "ongoing",
        "2025-06-30",
        OBS,
        "0",
    ),  # declared completion passed, not completed
    ("3", "GJ-AHMEDABAD", "ongoing", "2028-06-30", OBS, ""),
    ("4", "GJ-AHMEDABAD", "completed", "2024-01-01", OBS, "0"),  # completed: never 'passed'
    (
        "5",
        "GJ-VADODARA",
        "ongoing",
        "not a date",
        OBS,
        "0",
    ),  # unreadable date: counted, never 'passed'
    ("6", "GJ-SURAT", "weird", "2025-01-01", OBS, "0"),  # unknown status -> 'other'
]
U = [
    ("1", "residential", "100"),
    ("1", "commercial", "10"),
    ("2", "residential", "50"),
    ("2", "plot", "5"),
    ("4", "mixed", "7"),
    ("9", "residential", "999"),
    ("5", "residential", "abc"),
]


def rows(pg, drop):
    return {
        (r[0], r[1]): r
        for r in pg.execute(
            "SELECT district, status, projects, projects_with_units, completion_passed, units_residential, units_commercial, units_other, as_of, as_of_min FROM ext_macpc.gujrera_pipeline_summary WHERE drop_id = %s",
            (drop,),
        ).fetchall()
    }


def test_status_mix_units_and_the_two_field_comparison_by_district(pg):
    stage(pg, "intake_p1", "p1", P, U)
    merge_gujrera_pipeline(pg, "intake_p1", "p1")
    s = rows(pg, "p1")
    assert s[("Ahmedabad", "new")][2:5] == (1, 1, 0)
    assert (
        s[("Ahmedabad", "ongoing")][2] == 2 and s[("Ahmedabad", "ongoing")][4] == 1
    )  # only project 2 has a passed declared date
    assert s[("Ahmedabad", "ongoing")][5:8] == (
        50,
        0,
        5,
    )  # units as declared: residential 50, plot lands in 'other'
    assert (
        s[("Ahmedabad", "completed")][4] == 0 and s[("Ahmedabad", "completed")][7] == 7
    )  # mixed -> other
    assert (
        s[("Vadodara", "ongoing")][4] == 0 and s[("Vadodara", "ongoing")][5] == 0
    )  # unreadable date and a non-numeric unit count are not counted
    assert ("Surat", "other") in s  # an unknown status is 'other', not dropped
    assert all(str(v[8]) == "2026-11-26" and str(v[9]) == "2026-11-26" for v in s.values())
    assert (
        sum(v[5] for v in s.values()) == 150
    )  # the unit line for project 9 (not in the register) is not counted anywhere


def test_coverage_and_catalog_say_what_was_and_was_not_summarised(pg):
    stage(pg, "intake_p2", "p2", P, U)
    merge_gujrera_pipeline(pg, "intake_p2", "p2")
    cov = {
        r[0]: r[1:]
        for r in pg.execute(
            "SELECT district, projects_total, projects_with_status, projects_with_units FROM published.gujrera_pipeline_coverage"
        ).fetchall()
    }
    assert cov["Ahmedabad"] == (4, 4, 3) and cov["Surat"] == (1, 0, 0)
    cat = pg.execute(
        "SELECT caveats, geo_keys, source FROM published.dataset_catalog WHERE id = 'gujrera_pipeline_summary'"
    ).fetchone()
    assert (
        "months_delayed" in cat[0]
        and "enriches, and does not replace" in cat[0]
        and "not verified late delivery" in cat[0]
    )
    assert (
        set(cat[1]) == {"state", "district"}
        and "p2" in cat[2]
        and "latest available drop per district" in cat[2]
    )


def test_idempotent_and_status_moves_to_merged(pg):
    stage(pg, "intake_p3", "p3", P, U)
    first = merge_gujrera_pipeline(pg, "intake_p3", "p3")
    assert merge_gujrera_pipeline(pg, "intake_p3", "p3") == first
    assert pg.execute("SELECT status FROM intake.drop WHERE id = 'p3'").fetchone()[0] == "merged"


@pytest.mark.parametrize(
    "kw,why",
    [
        ({"u_basis": "family"}, "not shape"),
        ({"u_cls": "reference"}, "not gujrera_units"),
        ({"p_cls": "listings_latest"}, "not gujrera_projects"),
        ({"status": "received"}, "is received"),
    ],
)
def test_gated_on_both_receipts(pg, kw, why):
    stage(pg, "intake_p4", "p4", P, U, **kw)
    with pytest.raises(ValueError, match=why):
        merge_gujrera_pipeline(pg, "intake_p4", "p4")
    assert (
        pg.execute(
            "SELECT count(*) FROM ext_macpc.gujrera_pipeline_summary WHERE drop_id = 'p4'"
        ).fetchone()[0]
        == 0
    )


def test_observation_dates_that_vary_are_shown_as_a_range_not_one_date(pg):
    mixed = [
        ("1", "GJ-AHMEDABAD", "new", "2029-01-01", "2026-11-24 09:00:00+00", "0"),
        ("2", "GJ-AHMEDABAD", "new", "2029-01-01", "2026-11-27 09:00:00+00", "0"),
    ]
    stage(pg, "intake_p5", "p5", mixed, [("1", "residential", "10")])
    merge_gujrera_pipeline(pg, "intake_p5", "p5")
    lo, hi = pg.execute(
        "SELECT as_of_min, as_of FROM published.gujrera_pipeline_summary WHERE district = 'Ahmedabad'"
    ).fetchone()
    assert (str(lo), str(hi)) == (
        "2026-11-24",
        "2026-11-27",
    )  # a single date would imply every project was observed that day
    cat = pg.execute(
        "SELECT caveats FROM published.dataset_catalog WHERE id = 'gujrera_pipeline_summary'"
    ).fetchone()[0]
    assert (
        "not construction progress" in cat
        and "not construction progress" in cat
        and "not verified late delivery" in cat
        and "oldest and newest observation" in cat
    )


def test_a_partial_later_drop_improves_its_own_district_and_never_removes_the_others(pg):
    old = [
        (f"{i}", d, "ongoing", "2029-01-01", "2026-11-24 09:00:00+00", "0")
        for i, d in enumerate(["GJ-AHMEDABAD", "GJ-VADODARA", "GJ-GANDHINAGAR", "GJ-SURAT"], 1)
    ]
    new = [
        ("101", "GJ-AHMEDABAD", "new", "2029-01-01", "2026-11-27 09:00:00+00", "0"),
        ("102", "GJ-AHMEDABAD", "new", "2029-01-01", "2026-11-27 09:00:00+00", "0"),
    ]
    stage(pg, "intake_q1", "q1_full", old, [("1", "residential", "10")])
    stage(pg, "intake_q2", "q2_ahd", new, [("101", "residential", "20")])
    merge_gujrera_pipeline(pg, "intake_q1", "q1_full")
    merge_gujrera_pipeline(pg, "intake_q2", "q2_ahd")
    pub = {
        (r[0], r[1]): r[2:]
        for r in pg.execute(
            "SELECT district, status, projects, as_of::text, drop_id FROM published.gujrera_pipeline_summary"
        ).fetchall()
    }
    assert {d for d, _ in pub} == {
        "Ahmedabad",
        "Vadodara",
        "Gandhinagar",
        "Surat",
    }  # all four districts stay public
    assert (
        pub[("Ahmedabad", "new")] == (2, "2026-11-27", "q2_ahd")
        and ("Ahmedabad", "ongoing") not in pub
    )  # Ahmedabad now comes from the newer drop only
    assert pub[("Vadodara", "ongoing")] == (
        1,
        "2026-11-24",
        "q1_full",
    )  # the others keep their own last valid rows and dates
    cov = {
        r[0]: r[1]
        for r in pg.execute(
            "SELECT district, drop_id FROM published.gujrera_pipeline_coverage"
        ).fetchall()
    }
    assert cov == {
        "Ahmedabad": "q2_ahd",
        "Vadodara": "q1_full",
        "Gandhinagar": "q1_full",
        "Surat": "q1_full",
    }
    merge_gujrera_pipeline(
        pg, "intake_q1", "q1_full"
    )  # replaying the older full drop does not change what is public
    assert {
        r[0]
        for r in pg.execute(
            "SELECT drop_id FROM published.gujrera_pipeline_summary WHERE district = 'Ahmedabad'"
        ).fetchall()
    } == {"q2_ahd"}
    cat = pg.execute(
        "SELECT as_of::text, source FROM published.dataset_catalog WHERE id = 'gujrera_pipeline_summary'"
    ).fetchone()
    assert (
        cat[0] == "2026-11-27" and "q1_full" in cat[1] and "q2_ahd" in cat[1]
    )  # catalog as_of = the newest date across the published rows
    assert (
        "latest available drop per district" in cat[1] and "drop_id and as_of" in cat[1]
    )  # not one global capture


BCOLS = "(prj_reg_id text, block text, block_key text, units_booked text, units_unbooked text, observed_at text)"
INV = "gujrera_block_inventory_gujarat"


def stage_inventory(pg, schema, drop_id, rows, *, cls="gujrera_block_inventory"):
    pg.execute(f'CREATE TABLE "{schema}"."{INV}" {BCOLS}')
    for r in rows:
        pg.execute(f'INSERT INTO "{schema}"."{INV}" VALUES (%s,%s,%s,%s,%s,%s)', r)
    pg.execute(
        "INSERT INTO intake.receipt (drop_id, table_name, staging_table, file_sha256, bytes, rows_expected, rows_loaded, classified_as, match_basis, pii_columns, columns, status) "
        "VALUES (%s, %s, %s, 'abc', 1, %s, %s, %s, 'shape', '{}', '[]', 'ok')",
        (drop_id, INV, INV, len(rows), len(rows), cls),
    )


def test_booked_and_unbooked_units_roll_up_by_district_with_a_coverage_count(pg):
    stage(pg, "intake_b1", "b1", P, U)
    stage_inventory(
        pg,
        "intake_b1",
        "b1",
        [
            ("1", "A", "a", "60", "40", OBS),
            ("1", "B", "b", "10", "0", OBS),  # two blocks of one project
            ("2", "A", "a", "5", "15", OBS),
            ("5", "A", "a", "x", "3", OBS),  # unreadable count: the line is not counted
            ("77", "A", "a", "9", "9", OBS),  # not in the register: not counted anywhere
        ],
    )
    merge_gujrera_pipeline(pg, "intake_b1", "b1")
    r = {
        (a, b): (c, d, e)
        for a, b, c, d, e in pg.execute(
            "SELECT district, status, units_booked, units_unbooked, projects_with_booking FROM ext_macpc.gujrera_pipeline_summary WHERE drop_id = 'b1'"
        ).fetchall()
    }
    assert r[("Ahmedabad", "new")] == (70, 40, 1)
    assert r[("Ahmedabad", "ongoing")] == (5, 15, 1)
    assert r[("Vadodara", "ongoing")] == (0, 0, 0)
    cov = pg.execute(
        "SELECT projects_with_booking FROM published.gujrera_pipeline_coverage WHERE district = 'Ahmedabad'"
    ).fetchone()[0]
    assert cov == 2


def test_a_drop_without_the_booking_table_still_merges_with_zero_booking(pg):
    stage(pg, "intake_b2", "b2", P, U)
    merge_gujrera_pipeline(pg, "intake_b2", "b2")
    assert pg.execute(
        "SELECT sum(units_booked + units_unbooked + projects_with_booking) FROM ext_macpc.gujrera_pipeline_summary WHERE drop_id = 'b2'"
    ).fetchone()[0] == 0


def test_a_misclassified_booking_table_is_refused(pg):
    stage(pg, "intake_b3", "b3", P, U)
    stage_inventory(pg, "intake_b3", "b3", [("1", "A", "a", "1", "1", OBS)], cls="reference")
    with pytest.raises(ValueError, match="not gujrera_block_inventory"):
        merge_gujrera_pipeline(pg, "intake_b3", "b3")


def test_equal_observation_dates_prefer_the_drop_received_last_not_the_larger_drop_id(pg):
    same = [("1", "GJ-SURAT", "new", "2029-01-01", OBS, "0")]
    stage(pg, "intake_z1", "z_old", same, [("1", "residential", "10")])
    merge_gujrera_pipeline(pg, "intake_z1", "z_old")
    pg.execute("UPDATE intake.drop SET received_at = now() - interval '1 day' WHERE id = 'z_old'")  # one transaction: now() is constant
    stage(pg, "intake_a1", "a_new", same, [("1", "residential", "10")])
    stage_inventory(pg, "intake_a1", "a_new", [("1", "A", "a", "6", "4", OBS)])
    merge_gujrera_pipeline(pg, "intake_a1", "a_new")  # same dates, received later, smaller drop id
    row = pg.execute(
        "SELECT drop_id, units_booked FROM published.gujrera_pipeline_summary WHERE district = 'Surat'"
    ).fetchone()
    assert row == ("a_new", 6)
    merge_gujrera_pipeline(pg, "intake_z1", "z_old")  # replaying the older drop changes nothing public
    assert pg.execute(
        "SELECT drop_id FROM published.gujrera_pipeline_summary WHERE district = 'Surat'"
    ).fetchone()[0] == "a_new"
