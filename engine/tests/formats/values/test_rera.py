from datetime import date

import pytest

from atlas_engine.formats.values.rera import parse_rera

TODAY = date(2026, 11, 24)


def test_plain_gujarat_number_is_parsed_into_parts():
    r = parse_rera("PR/GJ/AHMEDABAD/AHMEDABAD CITY/Others/MAA05889/140819", today=TODAY)
    assert (r.state_code, r.kind, r.serial) == ("GJ", "PR", "MAA05889")
    assert (r.district, r.taluka, r.authority) == ("AHMEDABAD", "AHMEDABAD CITY", "OTHERS")
    assert r.registered_on == date(2019, 8, 14) and r.extended_to is None and r.ok


def test_amendment_and_extension_tail_is_kept_separately():
    r = parse_rera("PR/GJ/SURAT/OLPAD/SUDA/MAA00107/A1M/EX3/040825/290626", today=TODAY)
    assert r.serial == "MAA00107" and r.amendments == ("A1M",) and r.extensions == ("EX3",)
    assert r.registered_on == date(2025, 8, 4) and r.extended_to == date(2026, 6, 29)


def test_case_spacing_and_unicode_digits_are_tolerated():
    r = parse_rera(
        "  pr/gj/surat/olpad/suda/maa00107/\u0966\u096a\u0966\u096e\u0968\u096b ", today=TODAY
    )
    assert r.ok and r.serial == "MAA00107" and r.registered_on == date(2025, 8, 4)


def test_date_outside_plausible_years_is_flagged_but_number_still_parses():
    r = parse_rera("PR/GJ/SURAT/OLPAD/SUDA/MAA00107/010199", today=TODAY)
    assert r.serial == "MAA00107" and r.registered_on is None and "date_out_of_range" in r.notes


def test_unknown_tail_token_is_kept_in_notes():
    r = parse_rera("PR/GJ/SURAT/OLPAD/SUDA/MAA00107/ZZ9/040825", today=TODAY)
    assert r.ok and any(n.startswith("unknown_tail:") for n in r.notes)


@pytest.mark.parametrize("text", ["", None, 0, "garbage", "PR/GJ/", "P51800000001", "x/" * 400])
def test_unparseable_input_is_not_ok_and_never_raises(text):
    r = parse_rera(text, today=TODAY)
    assert not r.ok and r.raw is not None


def test_municipal_serial_form_is_parsed():
    r = parse_rera("PR/GJ/NAVSARI/JALALPORE/Vijalpor Municipality/MN28AA09928/120522", today=TODAY)
    assert r.ok and r.serial == "MN28AA09928" and r.authority == "VIJALPOR MUNICIPALITY"
    assert r.registered_on == date(2022, 5, 12)


def test_three_digit_municipal_serial_with_extensions():
    r = parse_rera(
        "PR/GJ/AHMEDABAD/DASKROI/Ahmedabad Urban Development Authority/RN272AA10172/EX1/EX2/200325/310325",
        today=TODAY,
    )
    assert r.ok and r.serial == "RN272AA10172" and r.extensions == ("EX1", "EX2")
