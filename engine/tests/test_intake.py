from pathlib import Path

import pytest

from atlas_engine.formats.values.locality import load_gazetteer
from atlas_engine.intake import OUTPUT_COLUMNS, clean_file, clean_row

GZ = load_gazetteer(Path(__file__).resolve().parents[1] / "config" / "gazetteer" / "ahmedabad.yaml")
AS_OF = "2026-11-25"


def raw(**over):
    base = {
        "property_id": "MB1",
        "source_platform": "MagicBricks",
        "title": "3 BHK Flat for Sale in Aristo Avira, Aristo Avira, Chharodi, Ahmedabad",
        "project_name": "",
        "builder_name": "Private Developer / Resale",
        "property_type": "Residential",
        "sub_type": "Flat",
        "city": "Ahmedabad",
        "locality": "Ahmedabad",
        "address": "Ahmedabad, Ahmedabad",
        "price_display": "₹1.32 Cr₹5,333 per sqft",
        "price_inr": "13200000",
        "price_per_sqft": "12487",
        "area_display": "1057.0 Sq.Ft.",
        "area_sqft": "1057.0",
        "area_unit": "Sq.Ft.",
        "bedrooms": "",
        "bathrooms": "",
        "possession_status": "Ready To Move",
        "floor": "",
        "parking": "",
        "seller_name": "View Number",
        "seller_type": "Owner",
        "url": "https://www.magicbricks.comjavascript:void(0)",
        "estimated_gross_rental_yield_pct": "3.5",
        "institutional_tier": "Tier 3",
    }
    return {**base, **over}


def clean(**over):
    return clean_row(raw(**over), as_of=AS_OF, file_sha256="f" * 64, gazetteer=GZ)


def test_magicbricks_title_recovers_locality_project_and_bhk():
    row = clean()
    assert (row["locality"], row["project_name"], row["bhk"]) == ("Chharodi", "Aristo Avira", "3")
    assert row["locality_raw"] == "Ahmedabad"
    assert {"locality:from_title", "project:from_title", "bhk:from_title"} <= set(
        row["flags"].split("|")
    )


def test_area_is_repaired_from_its_own_display_and_unit():
    row = clean(area_display="100 Sq.Yd.", area_sqft="100", price_inr="900000")
    assert row["area_sqft"] == "900" and "area:repaired_from_display" in row["flags"]
    assert row["ppsf_observed"] == "1000"


def test_source_zero_and_blank_price_are_null_with_flags_never_zero():
    assert (
        clean(price_inr="0")["price_inr"] == ""
        and "price:source_zero" in clean(price_inr="0")["flags"]
    )
    assert (
        clean(price_inr="")["price_inr"] == "" and "price:missing" in clean(price_inr="")["flags"]
    )
    assert clean(price_inr="0")["usable"] == "false"


def test_junk_url_and_placeholders_are_blanked_and_modelled_columns_are_dropped():
    row = clean()
    assert row["url_listing"] == "" and "url:junk" in row["flags"]
    assert row["builder_name"] == ""
    assert set(row) == set(OUTPUT_COLUMNS)
    assert not any(k.startswith(("estimated_", "institutional_", "seller_")) for k in row)


def test_fingerprint_is_stable_and_changes_with_price():
    assert clean()["listing_fingerprint"] == clean()["listing_fingerprint"]
    assert clean()["listing_fingerprint"] != clean(price_inr="14000000")["listing_fingerprint"]


def test_file_level_duplicates_and_outliers_are_flagged_and_unusable():
    rows = [
        raw(
            property_id=f"P{i}",
            price_inr=str(6_000_000 + i * 10_000),
            area_sqft="1000",
            area_display="1000 Sq.Ft.",
            title=f"2 BHK Flat for Sale in Bopal, Ahmedabad {i}",
        )
        for i in range(20)
    ]
    rows.append(rows[0] | {"property_id": "DUP"})
    rows.append(
        raw(property_id="HIGH", price_inr="900000000", area_sqft="1000", area_display="1000 Sq.Ft.")
    )
    cleaned, report = clean_file(rows, as_of=AS_OF, file_sha256="f" * 64, gazetteer=GZ)
    by_id = {r["source_row_id"]: r for r in cleaned}
    assert "duplicate_in_file" in by_id["DUP"]["flags"] and by_id["DUP"]["usable"] == "false"
    assert "ppsf:outlier" in by_id["HIGH"]["flags"] and by_id["HIGH"]["usable"] == "false"
    assert by_id["P3"]["usable"] == "true"
    assert report["rows"] == 22 and report["usable"] == 20


def test_unverified_source_is_kept_but_not_usable():
    row = clean(source_platform="OpenData-PyPI", title="x")
    assert row["source_family"] == "OpenData-PyPI" and row["usable"] == "false"
    assert "source:unverified" in row["flags"]


@pytest.mark.parametrize(
    "bad", [{"price_inr": "abc"}, {"area_sqft": "nan"}, {"area_display": "\u0000"}, {"title": None}]
)
def test_hostile_values_never_raise(bad):
    assert clean(**bad)["source_row_id"] == "MB1"


def test_whole_number_bedrooms_have_no_trailing_decimal_and_half_rooms_survive():
    assert clean(bedrooms="2.0")["bhk"] == "2"
    assert clean(bedrooms="2.5")["bhk"] == "2.5"


@pytest.mark.parametrize("value", ["1E+999999999", "1e999999", "Infinity", "NaN", "-5", "999"])
def test_exponent_and_absurd_numbers_are_rejected_not_expanded(value):
    row = clean(bedrooms=value, price_inr=value, area_sqft=value, area_display="")
    assert len(row["bhk"]) < 6 and len(row["price_inr"]) < 20 and len(row["area_sqft"]) < 20
    assert "bhk:invalid" in row["flags"] or row["bhk"] in ("", "3")  # title gives 3 BHK


@pytest.mark.parametrize("bad", ['=HYPERLINK("http://x","y")', "+cmd", "-2+3", "@SUM(A1)"])
def test_text_cells_cannot_start_a_spreadsheet_formula(bad):
    row = clean(
        title=f"3 BHK Flat for Sale in {bad}, {bad}, {bad}, Ahmedabad",
        project_name=bad, sub_type=bad, possession_status=bad, source_row_id=bad, property_id=bad,
    )  # fmt: skip
    for column in (
        "locality",
        "project_name",
        "locality_raw",
        "sub_type",
        "possession_status",
        "source_row_id",
    ):
        assert not row[column].startswith(("=", "+", "-", "@")), column
    assert row["project_name"].startswith("'")


def test_every_copied_column_is_escaped_including_platform_and_family():
    row = clean(source_platform="=cmd|' /C calc'!A0", city="@x", property_id="+1")
    for column in ("source_platform", "source_family", "city", "source_row_id"):
        assert row[column].startswith("'"), column


def test_generated_columns_stay_untouched():
    row = clean()
    assert (
        row["as_of"] == AS_OF and row["usable"] in ("true", "false") and row["listing_fingerprint"]
    )


def test_bathrooms_are_canonical_numbers_like_bhk():
    assert clean(bathrooms="2.0")["bathrooms"] == "2" and clean(bathrooms="2")["bathrooms"] == "2"
    assert clean(bathrooms="")["bathrooms"] == "" and clean(bathrooms="9999")["bathrooms"] == ""


def test_float_noise_in_the_source_does_not_move_a_rounding_boundary():
    exact = clean(price_inr="3937500", area_sqft="1000", area_display="1000 Sq.Ft.")
    noisy = clean(
        price_inr="3937499.9999999995", area_sqft="1000.0000000000001", area_display="1000 Sq.Ft."
    )
    assert exact["ppsf_observed"] == noisy["ppsf_observed"] == "3938"
    assert (
        exact["price_inr"] == noisy["price_inr"]
        and exact["listing_fingerprint"] == noisy["listing_fingerprint"]
    )
