from atlas_engine.reference.pmay import parse_city_progress

TEXT = """City / Urban Area wise details of PMAY-U
Sr. State / City / Urban Area Central Central
A&N Island (UT)
1 Port Blair, Municipality 95.83 5.84 2.93 376 376 151
Gujarat
1 Ahmedabad, Municipal Corporation 12,345.67 2,000.10 1,500.20 1,23,456 1,00,000 98,765
2 Anand, Municipality 10.00 1.00 0.50 100 90 80
Goa
1 Panaji, Municipal Corporation 110.57 10.65 10.65 454 454 454
"""


def test_each_city_row_carries_its_state_type_and_indian_grouped_numbers():
    rows = parse_city_progress(TEXT)
    assert [(r["state"], r["city"]) for r in rows] == [
        ("A&N Island (UT)", "Port Blair"),
        ("Gujarat", "Ahmedabad"),
        ("Gujarat", "Anand"),
        ("Goa", "Panaji"),
    ]
    a = rows[1]
    assert (
        a["urban_body_type"] == "Municipal Corporation"
        and a["houses_sanctioned"] == 123456
        and a["houses_grounded"] == 100000
        and a["houses_completed"] == 98765
    )
    assert (
        a["investment_cr"] == 12345.67
        and a["central_assistance_sanctioned_cr"] == 2000.10
        and a["central_assistance_released_cr"] == 1500.20
    )


WRAPPED = """Gujarat
AHMEDABAD DEVELOPMENT
1 1,092.91 277.34 208.19 18,466 16,225 14,699
AUTHROITY
2 Ahmedabad Municipal Corporation 25,327.17 4,349.10 4,035.68 2,07,593 2,05,196 1,94,423
3 ALANG DEVELOPMENT AUTHORITY 1.40 0.21 0.21 9 9 9
7 Amreli, Municipality 242.18 59.40 58.14 2,607 2,541 2,530
"""


def test_names_wrapped_around_the_numbers_and_untyped_names_are_rebuilt():
    rows = parse_city_progress(WRAPPED)
    assert [(r["state"], r["city"]) for r in rows] == [
        ("Gujarat", "AHMEDABAD DEVELOPMENT AUTHROITY"),
        ("Gujarat", "Ahmedabad Municipal Corporation"),
        ("Gujarat", "ALANG DEVELOPMENT AUTHORITY"),
        ("Gujarat", "Amreli"),
    ]
    assert (
        rows[0]["houses_sanctioned"] == 18466
        and rows[0]["urban_body_type"] == "Development Authority"
    )
    assert rows[3]["urban_body_type"] == "Municipality"


def test_only_known_states_start_a_state_section():
    rows = parse_city_progress("Gujarat\nAUTHORITY\n1 Foo, Municipality 1.0 1.0 1.0 1 1 1\n")
    assert rows[0]["state"] == "Gujarat"
