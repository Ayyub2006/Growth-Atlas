import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "fetch_promoters.py"


def _load():
    spec = importlib.util.spec_from_file_location("fetch_promoters", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PAYLOAD = {
    "data": {
        "projRegId": 246,
        "projRegNo": "PR/GJ/GANDHINAGAR/GANDHINAGAR/Others/CAA01006/131217",
        "projectName": "PRAGYA",
        "projectType": "Commercial",
        "promoterId": 398,
        "promoterName": "ATS SAVVY DEVELOPERS LLP",
        "promoterType": "LIMITED LIABILITY PARTNERSHIP FIRM",
        "promoterEmailId": "info@example.invalid",
        "promoterMobileNo": "9876543210",
        "certificateUid": "SECRETDOCUMENTID",
    }
}


def test_only_the_allowed_fields_are_kept_and_no_contact_survives():
    row = _load().extract_promoter(PAYLOAD)
    assert row == {
        "reg_no": "PR/GJ/GANDHINAGAR/GANDHINAGAR/Others/CAA01006/131217",
        "promoter_id": "398",
        "promoter_name": "ATS SAVVY DEVELOPERS LLP",
        "promoter_type": "LIMITED LIABILITY PARTNERSHIP FIRM",
        "project_name": "PRAGYA",
        "project_type": "Commercial",
        "name_withheld": False,
    }
    flat = " ".join(str(v) for v in row.values())
    assert (
        "example.invalid" not in flat
        and "9876543210" not in flat
        and "SECRETDOCUMENTID" not in flat
    )


def test_an_individual_or_proprietor_promoter_keeps_the_type_but_not_the_name():
    m = _load()
    for kind in ("INDIVIDUAL", "Proprietorship Firm", "PROPRIETOR"):
        payload = {
            "data": {**PAYLOAD["data"], "promoterType": kind, "promoterName": "A PERSON NAME"}
        }
        row = m.extract_promoter(payload)
        assert (
            row["promoter_name"] == ""
            and row["name_withheld"] is True
            and row["promoter_type"] == kind
            and row["reg_no"]
        )


def test_a_contact_hidden_in_a_name_is_removed_and_missing_fields_do_not_crash():
    m = _load()
    payload = {
        "data": {
            "projRegNo": "PR/X/1",
            "promoterName": "Builders Call 9876543210 or a@b.in",
            "promoterType": "COMPANY",
        }
    }
    row = m.extract_promoter(payload)
    assert "9876543210" not in row["promoter_name"] and "a@b.in" not in row["promoter_name"]
    assert m.extract_promoter({"data": None}) is None and m.extract_promoter({}) is None


def test_a_challenge_or_html_body_stops_the_run():
    m = _load()
    assert m.is_challenge(200, "<html><title>captcha</title>")
    assert m.is_challenge(403, "{}") and m.is_challenge(429, "{}")
    assert not m.is_challenge(200, '{"data": {"projRegNo": "PR/X/1"}}')


def test_the_search_hit_is_matched_on_the_exact_registration_number_and_returns_its_entity_id():
    m = _load()
    reg = "PR/GJ/AHMEDABAD/SANAND/AUDA/RAA00135/120917"
    response = {
        "data": [
            {"regNo": reg[:-1], "entityId": "1", "entityType": "PROJECT"},
            {"regNo": reg, "entityId": "328", "entityType": "PROJECT"},
        ]
    }
    assert m.find_project_id(response, reg) == 328
    assert m.find_project_id({"data": []}, reg) is None


def test_ids_are_cut_into_batches_and_finished_ids_are_skipped(tmp_path):
    m = _load()
    assert list(m.batches([1, 2, 3, 4, 5], 2)) == [[1, 2], [3, 4], [5]]
    (tmp_path / "promoters_AHMEDABAD_001.csv").write_text("prj_reg_id,reg_no\n7,PR/X\n8,PR/Y\n")
    assert m.done_ids(tmp_path) == {7, 8}


def test_all_districts_are_in_scope_ordered_by_project_count_descending():
    m = _load()

    class FakeConn:
        def execute(self, sql):
            assert "GROUP BY district_id ORDER BY count(*) DESC" in sql
            return self

        def fetchall(self):
            return [("GJ-AHMEDABAD",), ("GJ-VADODARA",), ("GJ-SMALL",)]

    order = m.district_order(FakeConn())
    assert order == ["GJ-AHMEDABAD", "GJ-VADODARA", "GJ-SMALL"]
    assert m.DISTRICT_ORDER == order
