import json
from datetime import UTC, date, datetime
from decimal import Decimal as D
from pathlib import Path

import pytest

from atlas_engine.config import ConsentStatus, SourceConfig
from atlas_engine.formats.project import PARSER_VERSION, project_listing
from atlas_engine.formats.values.locality import load_gazetteer

OBSERVED = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
GAZETTEER = load_gazetteer(
    Path(__file__).resolve().parents[2] / "config" / "gazetteer" / "ahmedabad.yaml"
)
FIELD_MAP = {
    "title": "title",
    "price": "price",
    "area": "area",
    "bhk": "bhk",
    "locality": "locality",
    "listed": "posted",
    "link": "link",
}


def source(**kw) -> SourceConfig:
    base = {
        "id": "s",
        "tier": "A",
        "consent": ConsentStatus.PENDING,
        "hosts": ("e.com",),
        "adapter": "html_listing",
        "field_map": FIELD_MAP,
    }
    return SourceConfig(**{**base, **kw})


def project(fields, kind="listing_card", **kw):
    return project_listing(fields, kind, source(**kw), OBSERVED, GAZETTEER)


FULL = {
    "title": "3 BHK in Bopal",
    "price": "₹ 85 Lakh",
    "area": "1200 sq ft (carpet)",
    "bhk": "3 BHK",
    "locality": "Bopal, Ahmedabad",
    "posted": "2 days ago",
    "link": "/p/1",
    "badge": "Verified",
}


def test_a_complete_card_fills_every_typed_column():
    p = project(FULL)
    row = p.row
    assert p.usable and not p.needs_review and not p.issues
    assert row["price_inr"] == D(8500000) and row["price_basis"] == "total"
    assert row["area_sqft"] == D(1200) and row["area_kind"] == "carpet"
    assert row["bhk"] == D(3) and row["bhk_kind"] == "bhk"
    assert row["locality_key"] == "bopal" and row["locality_score"] >= 95
    assert row["listed_date"] == date(2026, 11, 18) and row["listed_granularity"] == "day"
    assert row["title"] == "3 BHK in Bopal" and row["parser_version"] == PARSER_VERSION
    assert row["extra"] == {"badge": "Verified"} and row["raw"]["price"] == "₹ 85 Lakh"
    assert row["meta"]["price"]["confidence"] == 1.0


def test_one_bad_field_nulls_only_that_field_and_is_recorded():
    p = project({**FULL, "price": "call me maybe"})
    assert p.row["price_inr"] is None and p.row["area_sqft"] == D(1200)
    assert any(i.field == "price" and i.code == "no_number" for i in p.issues)
    assert p.usable and p.needs_review


def test_a_title_only_card_is_not_usable():
    p = project({"title": "Spacious flat", "link": "/p/9"})
    assert not p.usable


def test_a_project_kind_row_is_usable_when_anything_parsed():
    p = project({"title": "Example Heights", "locality": "Bopal"}, kind="project")
    assert p.usable and p.row["locality_key"] == "bopal"


def test_personal_keys_are_dropped_with_an_issue_and_never_stored():
    p = project({**FULL, "telephone": "98250 12345", "agent": {"name": "Ramesh"}, "Contact": "x"})
    blob = json.dumps(p.row, default=str)
    assert "98250" not in blob and "Ramesh" not in blob
    assert {i.code for i in p.issues} >= {"pii_key_dropped"}
    assert not {"telephone", "agent", "Contact"} & set(p.row["extra"])


def test_contacts_in_free_text_fields_are_redacted():
    p = project({**FULL, "title": "Call 9825012345 for 3 BHK"})
    assert "9825012345" not in p.row["title"] and "[REDACTED:phone]" in p.row["title"]


def test_a_redacted_price_is_an_issue_not_a_value():
    p = project({**FULL, "price": "[REDACTED:phone]"})
    assert p.row["price_inr"] is None and any(i.code == "redacted_value" for i in p.issues)


def test_price_ranges_and_per_sqft_rates_use_their_own_columns():
    ranged = project({**FULL, "price": "85-90 Lakh"}).row
    assert ranged["price_low"] == D(8500000) and ranged["price_high"] == D(9000000)
    assert ranged["price_inr"] is None
    rate = project({**FULL, "price": "₹ 6,500/sq ft"}).row
    assert (
        rate["price_per_sqft"] == D(6500)
        and rate["price_inr"] is None
        and rate["price_basis"] == "per_sqft"
    )


def test_low_confidence_or_implausible_values_flag_review_but_keep_the_value():
    p = project({**FULL, "price": "₹ 9999 Cr"})
    assert p.row["price_inr"] == D(99990000000) and p.needs_review


def test_a_numeric_price_is_treated_as_rupees_at_inferred_confidence():
    p = project({**FULL, "price": 8500000})
    assert p.row["price_inr"] == D(8500000) and p.row["meta"]["price"]["confidence"] == 0.6
    assert p.needs_review


def test_repaired_json_caps_confidence_and_demands_review():
    p = project({**FULL, "_repaired": True})
    assert p.row["meta"]["price"]["confidence"] <= 0.5 and p.needs_review


def test_the_source_default_unit_and_bigha_size_are_applied():
    p = project(
        {**FULL, "price": "85", "area": "2 bigha"}, price_unit_default="lakh", bigha_sqft=D(1000)
    )
    assert p.row["price_inr"] == D(8500000) and p.row["area_sqft"] == D(2000)


def test_unconfigured_bigha_leaves_area_null_with_an_issue():
    p = project({**FULL, "area": "2 bigha"})
    assert p.row["area_sqft"] is None and any(i.code == "bigha_unconfigured" for i in p.issues)


def test_the_area_column_prefers_carpet_then_built_up_then_super():
    p = project({**FULL, "area": "1500 sq ft (super built-up) 1200 sq ft (carpet)"})
    assert p.row["area_sqft"] == D(1200) and p.row["area_kind"] == "carpet"
    assert len(p.row["areas"]) == 2 and p.row["areas"][0]["sqft"] == "1500"


def test_locality_ambiguity_and_unknown_places_are_issues():
    assert any(
        i.code == "locality_ambiguous" for i in project({**FULL, "locality": "Sola Gota"}).issues
    )
    assert any(
        i.code == "locality_unmatched" for i in project({**FULL, "locality": "Mumbai"}).issues
    )


def test_selector_bookkeeping_keys_never_leak_into_extra_and_are_reported():
    p = project({**FULL, "_selector_index": {"price": 1}})
    assert "_selector_index" not in p.row["extra"] and p.winners == {"price": 1}


def test_values_are_json_safe_and_long_text_is_capped():
    p = project({**FULL, "title": "x" * 900, "weird": [1, {"a": D("1.5")}]})
    json.dumps(p.row, default=str)
    assert len(p.row["title"]) <= 500


def test_unmapped_sources_fall_back_to_canonical_field_names():
    p = project_listing(
        {"title": "t", "price": "85 Lakh", "bhk": "2 BHK"},
        "listing_card",
        source(field_map={}),
        OBSERVED,
        GAZETTEER,
    )
    assert p.row["price_inr"] == D(8500000) and p.row["bhk"] == D(2)


def test_issue_details_never_echo_contacts():
    p = project({**FULL, "price": "9825012345 maybe", "area": "call 9825012345"})
    assert "9825012345" not in json.dumps([i.__dict__ for i in p.issues])


@pytest.mark.parametrize(
    "key",
    [
        "posted_by",
        "listedBy",
        "broker_name",
        "dealerName",
        "agent_name",
        "username",
        "Advertiser",
        "landlord",
    ],
)
def test_more_personal_key_names_are_dropped(key):
    p = project({**FULL, key: "Rajesh Patel"})
    assert "Rajesh" not in json.dumps(p.row, default=str) and any(
        i.code == "pii_key_dropped" for i in p.issues
    )


def test_a_posted_date_key_is_not_mistaken_for_personal_data():
    p = project({**FULL, "posted_on": "2 days ago"})
    assert p.row["extra"].get("posted_on") == "2 days ago"


def test_a_numeric_price_honours_the_source_default_unit():
    p = project({**FULL, "price": 85}, price_unit_default="lakh")
    assert p.row["price_inr"] == D(8500000)


def test_records_that_came_from_the_embedded_fallback_are_marked_for_review():
    p = project({**FULL, "_source": "json-ld"})
    assert p.needs_review and any(i.code == "embedded_fallback" for i in p.issues)
