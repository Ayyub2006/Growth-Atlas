import csv
import io

from atlas_engine.gujrera_export import COLUMNS, project_rows, write_daily_csv

DOC = {
    "projectDetail": {
        "prjRegId": 17188,
        "projectStatus": "New",
        "startDate": "2022-02-07T00:00:00.000+0530",
        "completionDate": "2025-12-31T00:00:00.000+0530",
        "noOfMonthDelayed": 0,
        "reasonForDelayed": "",
        "estimatedCost": 185500000,
        "totalProjectCost": None,
        "garageSoldout": 0,
        "projectType": "Residential/Group Housing",
        "distName": "Ahmedabad",
        "subDistName": "Daskroi",
        "pinCode": None,
        "projectAddress": "Plot 15, private address line",
    },
    "dev": [
        {
            "internalDev": [
                {
                    "typeOfInventory": "2 BHK",
                    "noOfInventory": 34,
                    "noOfInventoryBooked": None,
                    "noOfInventoryCompleted": 0,
                    "carpetArea": 2106.74,
                },
                {"typeOfInventory": "Shop", "noOfInventory": 8},
            ]
        }
    ],
    "englist": [{"name": "SECRET ENGINEER", "structuEnggPanNo": "ABCDE1234F"}],
    "acrchlist": [{"name": "SECRET ARCHITECT", "address": "Memnagar"}],
    "agentlist": [{"name": "SECRET AGENT"}],
    "calist": [{"name": "SECRET CA"}],
    "contr": [{"contractortName": "SECRET CONTRACTOR"}],
}


def as_dicts(rows):
    return [dict(zip(COLUMNS, row, strict=True)) for row in rows]


def test_one_project_row_and_one_row_per_inventory_item():
    rows = as_dicts(project_rows(DOC))
    assert [r["row_type"] for r in rows] == ["project", "inventory", "inventory"]
    assert rows[0]["prjRegId"] == "17188" and rows[0]["distName"] == "Ahmedabad"
    assert rows[1]["typeOfInventory"] == "2 BHK" and rows[1]["prjRegId"] == "17188"


def test_blank_stays_blank_and_real_zero_is_kept():
    project, first, second = as_dicts(project_rows(DOC))
    assert project["totalProjectCost"] == "" and project["pinCode"] == ""
    assert project["reasonForDelayed"] == "" and project["noOfMonthDelayed"] == "0"
    assert first["noOfInventoryBooked"] == "" and first["noOfInventoryCompleted"] == "0"
    assert second["noOfInventoryCompleted"] == "" and second["carpetArea"] == ""


def test_professional_lists_and_address_never_appear(tmp_path):
    out = tmp_path / "d.csv"
    write_daily_csv([DOC], out)
    text = out.read_text()
    for secret in ("SECRET", "ABCDE1234F", "Memnagar", "private address"):
        assert secret not in text
    assert "projectAddress" not in COLUMNS


def test_csv_is_valid_and_has_the_documented_header(tmp_path):
    out = tmp_path / "d.csv"
    write_daily_csv([DOC], out)
    parsed = list(csv.reader(io.StringIO(out.read_text())))
    assert tuple(parsed[0]) == COLUMNS and len(parsed) == 4


def test_missing_project_detail_yields_no_rows():
    assert list(project_rows({"projectDetail": None})) == []


def test_free_text_cells_cannot_start_a_spreadsheet_formula():
    doc = {
        "projectDetail": {
            "prjRegId": 1,
            "reasonForDelayed": '=HYPERLINK("http://evil","x")',
            "projectType": "+cmd",
            "estimatedCost": -5,
        },
        "dev": [{"internalDev": [{"typeOfInventory": "@SUM(A1)"}]}],
    }
    project, inventory = as_dicts(project_rows(doc))
    assert project["reasonForDelayed"].startswith("'=")
    assert project["projectType"] == "'+cmd"
    assert project["estimatedCost"] == "-5"  # numbers are untouched
    assert inventory["typeOfInventory"] == "'@SUM(A1)"


def test_unparseable_and_repaired_documents_are_skipped_and_counted_not_fatal():
    from atlas_engine.gujrera_export import docs_from_payloads

    good = '{"data": {"projectDetail": {"prjRegId": 1}}}'
    truncated = '{"data": {"projectDetail": {"prjRegId": 2'
    not_a_project = '{"data": null}'
    docs, skipped = docs_from_payloads([good, truncated, not_a_project, "not json at all"])
    assert [d["projectDetail"]["prjRegId"] for d in docs] == [1]
    assert skipped == 3


def test_free_text_cells_are_contact_redacted():
    doc = {
        "projectDetail": {
            "prjRegId": 1,
            "reasonForDelayed": "call Ramesh 98250 12345 / ABCDE1234F a@b.com",
        },
        "dev": [{"internalDev": [{"typeOfInventory": "shop 9825012345"}]}],
    }
    project, inventory = as_dicts(project_rows(doc))
    for cell in (project["reasonForDelayed"], inventory["typeOfInventory"]):
        for secret in ("98250", "ABCDE1234F", "a@b.com", "9825012345"):
            assert secret not in cell
