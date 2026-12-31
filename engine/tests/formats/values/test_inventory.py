from decimal import Decimal as D

import pytest

from atlas_engine.formats.values.inventory import parse_inventory


@pytest.mark.parametrize(
    ("text", "unit_class", "label"),
    [
        ("2 BHK", "residential", "flat"),
        ("1 BHK APARTMENTS", "residential", "flat"),
        ("RESIDENTIAL FLATS", "residential", "flat"),
        ("Tenement", "residential", "tenement"),
        ("Bungalow", "residential", "bungalow"),
        ("Row House", "residential", "row_house"),
        ("Duplex", "residential", "duplex"),
        ("Penthouse", "residential", "penthouse"),
        ("Farm House", "residential", "farm_house"),
        ("Shop", "commercial", "shop"),
        ("Showrooms", "commercial", "showroom"),
        ("Office", "commercial", "office"),
        ("Godown", "commercial", "godown"),
        ("Shed", "commercial", "shed"),
        ("Plot", "plot", "plot"),
        ("Residential Plots", "plot", "plot"),
        ("Parking", "other", "parking"),
        ("દુકાન", "commercial", "shop"),
        ("ફ્લેટ", "residential", "flat"),
        ("दुकान", "commercial", "shop"),
    ],
)
def test_unit_class_and_label(text, unit_class, label):
    result = parse_inventory(text)
    assert (result.unit_class, result.label, result.ok) == (unit_class, label, True)


def test_bhk_count_is_extracted_for_residential():
    assert parse_inventory("2 BHK").bhk == D(2)
    assert parse_inventory("Shop").bhk is None


def test_text_naming_both_classes_is_mixed():
    result = parse_inventory("RESIDENTIAL & SHOPS")
    assert result.unit_class == "mixed" and result.ok and "mixed_classes" in result.notes


def test_unknown_text_is_other_and_flagged_not_dropped():
    result = parse_inventory("Amenity block")
    assert result.unit_class == "other" and not result.ok and "unmapped" in result.notes
    assert result.raw == "Amenity block"


@pytest.mark.parametrize("value", ["", None, 0, "x" * 5000])
def test_hostile_input_never_raises(value):
    assert parse_inventory(value).raw is not None
