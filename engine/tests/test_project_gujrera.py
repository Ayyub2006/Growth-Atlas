from datetime import UTC, date, datetime
from decimal import Decimal as D
from pathlib import Path

import pytest

from atlas_engine.formats.project_gujrera import PARSER_VERSION, ProjectContext, project_from_detail
from atlas_engine.formats.values.vocab import load_vocab
from atlas_engine.geo.resolve import load_geo

ROOT = Path(__file__).resolve().parents[1]
CTX = ProjectContext(
    geo=load_geo([ROOT / "config/geo/gujarat.yaml"]),
    project_type=load_vocab(ROOT / "config/vocab/gujrera.yaml", "project_type"),
    status=load_vocab(ROOT / "config/vocab/gujrera.yaml", "status"),
    today=date(2026, 11, 24),
)
SEEN = datetime(2026, 11, 24, 22, 0, tzinfo=UTC)


def detail(**over):
    base = {
        "prjRegId": 17188,
        "projectName": "SUN ASPIRE Phase 2",
        "projectType": "Mixed Development",
        "projectStatus": "Ongoing",
        "startDate": "2022-02-07T00:00:00.000+0530",
        "completionDate": "2025-12-31T00:00:00.000+0530",
        "noOfMonthDelayed": 0,
        "reasonForDelayed": "",
        "estimatedCost": 185500000,
        "totalProjectCost": 269583801,
        "distName": "Ahmedabad",
        "subDistName": "Daskroi",
        "pinCode": None,
        "totAreaOfLand": 12243.0,
        "projectAddress": "Plot 15, Bopal",
        "projectAddress2": "Shela",
    }
    return {
        "projectDetail": {**base, **over},
        "dev": [
            {
                "internalDev": [
                    {
                        "typeOfInventory": "2 BHK",
                        "noOfInventory": 34,
                        "noOfInventoryBooked": None,
                        "noOfInventoryCompleted": 0,
                        "carpetArea": 2106.74,
                    }
                ]
            }
        ],
        "englist": [{"name": "SECRET ENGINEER", "structuEnggPanNo": "ABCDE1234F"}],
    }


SEARCH = {
    "reg_no": "PR/GJ/AHMEDABAD/DASKROI/AUDA/MAA05889/140819",
    "dist_code": "AHME",
    "pin_code": "380058",
}


def run(doc, search=SEARCH, **kw):
    return project_from_detail(
        doc, snapshot_sha256="sha", observed_at=SEEN, ctx=CTX, search=search, **kw
    )


def test_full_row_is_normalised():
    row = run(detail())
    assert row["prj_reg_id"] == 17188 and row["parser_version"] == PARSER_VERSION
    assert (row["name_norm"], row["name_key"], row["phase"]) == (
        "sunaspirephase2",
        "sun aspire",
        "2",
    )
    assert (row["project_class"], row["status"]) == ("mixed", "ongoing")
    assert row["estimated_cost"] == D(185500000) and row["total_cost"] == D(269583801)
    assert row["start_date"] == date(2022, 2, 7) and row["completion_date"] == date(2025, 12, 31)
    assert (
        row["district_id"] == "GJ-AHMEDABAD"
        and row["pin"] == "380058"
        and row["rera_serial"] == "MAA05889"
    )
    assert row["months_delayed"] == 0 and row["usable"] and not row["needs_review"]


def test_units_keep_blank_blank_and_label_the_area_unit():
    unit = run(detail())["units"][0]
    assert unit["class"] == "residential" and unit["bhk"] == 2 and unit["count"] == 34
    assert unit["booked"] is None and unit["completed"] == 0
    assert (
        unit["carpet_area"] == 2106.74
        and unit["area_unit_src"] == "sqm"
        and unit["area_basis"] == "carpet"
    )
    row = run(detail())
    assert row["area_unit_src"] == "sqm" and "area:unit_inferred" in row["flags"]


def test_source_zero_cost_is_null_with_a_flag_and_total_below_estimated_is_flagged_not_swapped():
    row = run(detail(estimatedCost=0))
    assert row["estimated_cost"] is None and "cost:source_zero" in row["flags"]
    row = run(detail(estimatedCost=500, totalProjectCost=100))
    assert (row["estimated_cost"], row["total_cost"]) == (
        D(500),
        D(100),
    ) and "cost:inverted" in row["flags"]


def test_missing_search_context_and_blank_pin_are_flags_not_failures():
    row = run(detail(), search=None)
    assert row["rera_no"] is None and "rera:missing" in row["flags"] and "pin:blank" in row["flags"]
    assert row["usable"]


def test_unmapped_vocab_and_bad_dates_set_review_flags():
    row = run(
        detail(
            projectType="Warehouse Park",
            projectStatus="Frozen",
            completionDate="2020-01-01T00:00:00",
        )
    )
    assert {"type:unmapped", "status:unmapped", "date:order"} <= set(row["flags"]) and row[
        "needs_review"
    ]
    assert row["project_class"] is None and row["status"] is None


def test_free_text_is_contact_redacted_and_professionals_never_stored():
    row = run(detail(reasonForDelayed="call 9825012345 or a@b.com PAN ABCDE1234F"))
    for secret in ("9825012345", "a@b.com", "ABCDE1234F", "SECRET ENGINEER"):
        assert secret not in repr(row)


def test_no_project_id_means_no_row():
    assert run({"projectDetail": {"projectName": "x"}}) is None
    assert run({"projectDetail": None}) is None


def test_repaired_json_is_suspect():
    row = run(detail(), repaired=True)
    assert "json:repaired" in row["flags"] and row["confidence"] <= 0.3 and row["needs_review"]


def test_geo_conflict_marks_review():
    row = run(detail(distName="Vadodara"))
    assert any(f.startswith("geo:conflict") for f in row["flags"]) and row["needs_review"]


def test_missing_cost_is_flagged_missing_not_zero():
    row = run(detail(estimatedCost=None, totalProjectCost=""))
    assert (
        row["estimated_cost"] is None
        and row["total_cost"] is None
        and "cost:missing" in row["flags"]
    )


@pytest.mark.parametrize(
    "over",
    [
        {"estimatedCost": "5", "totalProjectCost": "NaN"},
        {"estimatedCost": "Infinity"},
        {"estimatedCost": "1E+999999999"},
        {"estimatedCost": -5},
        {"noOfMonthDelayed": "3 months"},
        {"noOfMonthDelayed": 2.5},
        {"totAreaOfLand": "abc"},
    ],
)
def test_hostile_numbers_never_raise_and_become_null_with_a_flag(over):
    row = run(detail(**over))
    assert row is not None
    bad = [f for f in row["flags"] if f.endswith(":invalid")]
    assert bad, row["flags"]


def test_non_numeric_project_id_yields_no_row():
    assert run({"projectDetail": {"prjRegId": "abc", "projectName": "x"}}) is None


def test_unit_rows_keep_half_rooms_null_zero_area_and_redact_raw_text():
    doc = detail()
    doc["dev"] = [
        {
            "internalDev": [
                {"typeOfInventory": "2.5 BHK call 9825012345", "noOfInventory": 3, "carpetArea": 0},
            ]
        }
    ]
    unit = run(doc)["units"][0]
    assert unit["bhk"] == 2.5 and unit["carpet_area"] is None
    assert "9825012345" not in unit["raw"] and unit["count"] == 3
