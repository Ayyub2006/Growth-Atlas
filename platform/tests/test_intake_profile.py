"""The intake profiler and classifier: what is this table, how should it be typed, is anything private, and which contract owns it."""

import csv

from atlas_platform.intake.contracts import Contract, classify
from atlas_platform.intake.profile import infer_type, profile_csv


def write(tmp_path, name, header, rows):
    p = tmp_path / name
    with p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    return p


def test_infer_type_from_all_values_and_falls_back_to_text():
    assert infer_type(["1", "22", "-3", ""]) == "bigint"
    assert infer_type(["1.5", "2", "3.25"]) == "numeric"
    assert infer_type(["true", "False", "t"]) == "boolean"
    assert infer_type(["2026-11-27", "2026-01-02"]) == "date"
    assert infer_type(["2026-11-27T10:00:00+00:00", "2026-11-27 10:00:00Z"]) == "timestamptz"
    assert infer_type(['{"a": 1}', "[1, 2]"]) == "jsonb"
    assert infer_type(["1", "two"]) == "text"
    assert infer_type(["", ""]) == "text"  # nothing to infer from


def test_profile_reports_rows_nulls_keys_and_join_keys(tmp_path):
    p = write(
        tmp_path,
        "gujrera_projects_x.csv",
        ["prj_reg_id", "reg_no", "district", "price"],
        [
            ["1", "PR/GJ/AHMEDABAD/A/1", "Ahmedabad", "10.5"],
            ["2", "PR/GJ/AHMEDABAD/A/2", "Ahmedabad", ""],
            ["3", "PR/GJ/GANDHINAGAR/B/3", "Gandhinagar", "7"],
        ],
    )
    pr = profile_csv(p)
    assert pr["rows"] == 3
    cols = {c["name"]: c for c in pr["columns"]}
    assert cols["prj_reg_id"]["type"] == "bigint" and cols["prj_reg_id"]["unique"] is True
    assert cols["price"]["type"] == "numeric" and round(cols["price"]["null_pct"], 1) == 33.3
    assert cols["district"]["unique"] is False
    assert "prj_reg_id" in pr["key_candidates"] and "district" not in pr["key_candidates"]
    assert pr["join_keys"] == ["reg_no"]  # values shaped like a GujRERA registration number


def test_profile_flags_private_columns_and_contacts_inside_text(tmp_path):
    p = write(
        tmp_path,
        "listings.csv",
        ["id", "seller_name", "description"],
        [
            ["1", "A Broker", "Call 9876543210 now"],
            ["2", "B", "mail me at x@y.com"],
            ["3", "C", "plain text"],
        ],
    )
    pr = profile_csv(p)
    flags = {c["name"]: c["pii"] for c in pr["columns"]}
    assert "private_column_name" in flags["seller_name"]
    assert "mobile_in_text" in flags["description"] and "email_in_text" in flags["description"]
    assert pr["pii_columns"] == ["seller_name", "description"]


def test_classify_scores_name_and_required_columns_and_leaves_unknown_unclassified():
    contracts = [
        Contract(
            id="gujrera_projects",
            title="t",
            match_table=r"^gujrera_projects",
            require=["prj_reg_id"],
            key=["prj_reg_id"],
            mode="replace",
        ),
        Contract(
            id="listings_latest",
            title="t",
            match_table=r"^listing_latest__",
            require=["listing_id"],
            key=["listing_id"],
            mode="replace",
        ),
    ]
    hit = classify("gujrera_projects_gujarat_2026-11-27", ["prj_reg_id", "district"], contracts)
    assert hit.contract == "gujrera_projects" and hit.score >= 0.8
    # right name but the required column is missing: not a match (it would be mis-typed)
    assert classify("gujrera_projects_x", ["district"], contracts).contract is None
    unknown = classify("something_new", ["a", "b"], contracts)
    assert unknown.contract is None and "no contract" in unknown.reason


def test_profile_does_not_cry_wolf_on_hashes_urls_and_category_columns(tmp_path):
    p = write(
        tmp_path,
        "l.csv",
        ["id", "seller_type", "contact_redacted", "page_sha256", "image_url", "description"],
        [
            [
                "1",
                "Agent",
                "true",
                "a1b2c39876543210ffeeddccbbaa99887766554433221100aabbccddeeff0011",
                "https://cdn.x.com/img/9876543210.jpg",
                "2 BHK near the lake",
            ],
            [
                "2",
                "Owner",
                "false",
                "0f0e0d9876543210aabbccdd11223344556677889900aabbccddeeff00112233",
                "https://cdn.x.com/a@2x.png",
                "ready to move",
            ],
        ],
    )
    flags = {c["name"]: c["pii"] for c in profile_csv(p)["columns"]}
    assert all(not v for v in flags.values()), (
        flags
    )  # type / redaction-status columns, hashes and URLs are not private data


def test_profile_still_flags_a_real_mobile_number_and_email_in_prose(tmp_path):
    p = write(
        tmp_path,
        "l.csv",
        ["id", "description"],
        [["1", "ring 98765 43210 or 9876543210 today"], ["2", "write to me@example.org"]],
    )
    assert profile_csv(p)["columns"][1]["pii"] == ["email_in_text", "mobile_in_text"]


def test_classify_can_match_by_path_for_reference_families():
    contracts = [
        Contract(
            id="reference",
            title="t",
            match_table="",
            match_path=r"^reference/",
            require=[],
            key=[],
            mode="replace",
        )
    ]
    assert (
        classify(
            "residex_city_hpi",
            ["city", "value"],
            contracts,
            "reference/nhb/residex_city_hpi_2026-11-27.csv",
        ).contract
        == "reference"
    )
    assert classify("residex_city_hpi", ["city"], contracts, "docs/x.csv").contract is None


def test_type_inference_sees_every_row_not_a_sample(tmp_path):
    rows = [[str(i)] for i in range(1, 6001)] + [
        ["not a number"]
    ]  # the one bad value is row 6001, past any 5,000-row sample
    p = write(tmp_path, "big.csv", ["n"], rows)
    assert profile_csv(p)["columns"][0]["type"] == "text"
    ok = write(tmp_path, "ok.csv", ["n"], [[str(i)] for i in range(1, 6001)])
    assert profile_csv(ok)["columns"][0]["type"] == "bigint"


def test_profile_drop_keeps_the_relative_path_of_every_file(tmp_path):
    from atlas_platform.intake.drop import profile_drop

    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    write(tmp_path / "a", "x_2026-11-27.csv", ["v"], [["1"]])
    write(tmp_path / "b", "x_2026-11-27.csv", ["v"], [["2"], ["3"]])
    prof = {t["file"]: t["rows"] for t in profile_drop(tmp_path)}
    assert prof == {"a/x_2026-11-27.csv": 1, "b/x_2026-11-27.csv": 2}


def test_private_values_are_found_on_any_row_not_just_the_first_20000(tmp_path):
    rows = [["plain text"] for _ in range(20_000)] + [
        ["call me on 9876543210"]
    ]  # the only phone number is row 20,001
    p = write(tmp_path, "late.csv", ["note"], rows)
    pr = profile_csv(p)
    assert pr["columns"][0]["pii"] == ["mobile_in_text"] and pr["pii_columns"] == ["note"]
    clean = write(tmp_path, "clean.csv", ["note"], [["plain text"] for _ in range(20_001)])
    assert profile_csv(clean)["pii_columns"] == []


def test_a_family_route_is_labelled_routing_only_and_never_scores_as_validated():
    family = [
        Contract(
            id="reference",
            title="t",
            match_table="",
            match_path=r"^reference/",
            require=[],
            key=[],
            mode="replace",
        )
    ]
    hit = classify(
        "anything", ["totally", "arbitrary", "headers"], family, "reference/x/y_2026-11-27.csv"
    )
    assert (
        hit.contract == "reference" and hit.basis == "family" and hit.score <= 0.6
    )  # the filename alone is not shape validation
    shaped = [
        Contract(
            id="gujrera_projects",
            title="t",
            match_table=r"^gujrera_projects",
            require=["prj_reg_id"],
            key=["prj_reg_id"],
            mode="replace",
        )
    ]
    s = classify("gujrera_projects_x", ["prj_reg_id", "district"], shaped)
    assert s.basis == "shape" and s.score >= 0.8
    # a name-only contract (no required columns) is also only a family route
    named = [
        Contract(
            id="places", title="t", match_table=r"^places_", require=[], key=[], mode="replace"
        )
    ]
    assert classify("places_place", ["a"], named).basis == "family"


def test_two_dated_snapshots_of_one_table_in_a_drop_keep_distinct_identities(tmp_path):
    from atlas_platform.intake.drop import profile_drop
    from atlas_platform.intake.stage import staging_table_name

    write(tmp_path, "x_2026-11-27.csv", ["v"], [["1"]])
    write(tmp_path, "x_2026-11-28.csv", ["v"], [["2"], ["3"]])
    write(tmp_path, "solo_2026-11-28.csv", ["v"], [["9"]])
    prof = {t["file"]: t["table"] for t in profile_drop(tmp_path)}
    assert (
        prof["x_2026-11-27.csv"] == "x_2026-11-27" and prof["x_2026-11-28.csv"] == "x_2026-11-28"
    )  # colliding names keep their date
    assert prof["solo_2026-11-28.csv"] == "solo"  # a unique table keeps the stable name
    assert len({staging_table_name(v) for v in prof.values()}) == 3


def test_a_standalone_mobile_shaped_number_is_flagged_for_review_but_a_reviewed_id_column_can_be_cleared(
    tmp_path,
):
    from atlas_platform.intake.drop import profile_drop

    p = write(
        tmp_path,
        "misc_2026-11-27.csv",
        ["misc", "listing_id"],
        [["9876543210", "7000000001"], ["123", "7000000002"]],
    )
    pr = profile_csv(p)
    assert pr["columns"][0]["pii"] == ["possible_mobile_numeric"] and pr["pii_columns"] == [
        "misc",
        "listing_id",
    ]  # advisory: staging stays open
    c = Contract(
        id="misc",
        title="t",
        match_table=r"^misc",
        require=["misc"],
        key=[],
        mode="replace",
        pii_reviewed=["listing_id"],
    )
    prof = profile_drop(tmp_path, contracts=[c])[0]
    assert prof["pii_columns"] == [
        "misc"
    ]  # listing_id was reviewed and cleared by the contract; misc still needs a reviewer
    assert [(x["column"], x["flag"]) for x in prof["pii_cleared"]] == [
        ("listing_id", "possible_mobile_numeric")
    ]
    assert prof["pii_cleared"][0]["reason"].startswith("reviewed in contract misc")
    plain = write(tmp_path, "ids.csv", ["order_no"], [["12345678901234"], ["12"]])
    assert profile_csv(plain)["pii_columns"] == []  # not a mobile shape (14 digits)


def test_a_reviewed_column_only_loses_the_advisory_mobile_flag_every_other_privacy_flag_stays(
    tmp_path,
):
    from atlas_platform.intake.drop import profile_drop

    p = write(
        tmp_path,
        "mix_2026-11-27.csv",
        ["price_inr", "seller_name"],
        [["9876543210", "A Broker"], ["write to x@y.com", "B"]],
    )
    c = Contract(
        id="mix",
        title="t",
        match_table=r"^mix",
        require=["price_inr"],
        key=[],
        mode="replace",
        pii_reviewed=["price_inr", "seller_name"],
    )
    prof = profile_drop(p.parent, contracts=[c])[0]
    flags = {col["name"]: col["pii"] for col in prof["columns"]}
    assert flags["price_inr"] == ["email_in_text"]  # the e-mail in the same column is still flagged
    assert (
        "private_column_name" in flags["seller_name"]
    )  # whitelisting a column never clears a name-based or text-based flag
    assert prof["pii_columns"] == ["price_inr", "seller_name"]
    assert [(x["column"], x["flag"]) for x in prof["pii_cleared"]] == [
        ("price_inr", "possible_mobile_numeric")
    ]
