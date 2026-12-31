import csv
import io

import pytest

from atlas_engine.jantri_export import COLUMNS, export_rates_csv, value_statuses


def test_statuses_follow_the_contract_ok_no_data_source_zero_not_applicable():
    assert value_statuses("ok", "Residential - Flat / Apartment", "28000", "54500", "28000") == (
        "ok",
        "ok",
        "ok",
    )
    assert value_statuses("ok", "Non-Agriculture Land (Open Plot)", "54500", "54500", "0") == (
        "ok",
        "ok",
        "not_applicable",
    )
    assert value_statuses("no_data", "Gamtal", "", "", "") == ("no_data", "no_data", "no_data")
    # the site shows 0 (its 0/Others entries): the source reported zero, which is not the same as missing
    assert (
        value_statuses("ok", "Residential - Flat / Apartment", "0", "0", "0")
        == ("source_zero",) * 3
    )
    assert value_statuses("ok", "Residential - Flat / Apartment", "", "7", "9") == (
        "no_data",
        "ok",
        "ok",
    )
    assert value_statuses("ok", "Non-Agriculture Land (Open Plot)", "0", "0", "0") == (
        "source_zero",
        "source_zero",
        "not_applicable",
    )


def test_rows_without_a_page_hash_are_marked_lineage_incomplete():
    from atlas_engine.jantri_export import lineage_status

    assert lineage_status("a" * 64) == "complete"
    assert (
        lineage_status("") == "lineage_incomplete" and lineage_status(None) == "lineage_incomplete"
    )


@pytest.mark.asyncio
async def test_export_has_names_statuses_hashes_and_the_inferred_unit(db, tmp_path):
    from atlas_engine.jantri import record_children

    await record_children(db, "district", "d:12", "12", [("101", "AMC")], "AHMEDABAD")
    await record_children(
        db, "taluka", "t:12:101", "101", [("10173", "THALTEJ - FINAL T.P.S. NO.- 1")], "AMC"
    )
    async with db.connection() as conn:
        for lt, text, j1, j2, c1, status in (
            ("52", "Residential - Flat / Apartment", "28000", "54500", "28000", "ok"),
            ("51", "Non-Agriculture Land (Open Plot)", "54500", "54500", "0", "ok"),
            ("101", "Gamtal", "", "", "", "no_data"),
        ):
            await conn.execute(
                "INSERT INTO jantri_rate (node_id, type_code, type_text, landtype_code, landtype_text, survey_code, "
                "survey_count, j1, j2, c1, article_code, observed_at, status, page_sha256) VALUES "
                "('v:12:101:10173', '1', 'T.P/F.P-URBAN', %s, %s, %s, 76, %s, %s, %s, '74-5', '2026-11-25T10:00:00Z', %s, %s)",
                (lt, text, "1" if status == "ok" else "*", j1, j2, c1, status, "a" * 64),
            )
    out = tmp_path / "r.csv"
    count = await export_rates_csv(db, __import__("datetime").date(2026, 11, 25), out)
    rows = list(csv.DictReader(io.StringIO(out.read_text())))
    assert count == 3 and tuple(rows[0]) == COLUMNS
    flat = next(r for r in rows if r["landtype_code"] == "52")
    assert (flat["district_name"], flat["taluka_name"], flat["village_name"]) == (
        "AHMEDABAD",
        "AMC",
        "THALTEJ - FINAL T.P.S. NO.- 1",
    )
    assert (flat["j1_status"], flat["c1_status"], flat["unit"]) == (
        "ok",
        "ok",
        "inr_per_sqm_inferred",
    )
    assert flat["article_text"].startswith("20(a)") and flat["page_sha256"] == "a" * 64
    assert flat["lineage_status"] == "complete"
    plot = next(r for r in rows if r["landtype_code"] == "51")
    assert plot["c1_status"] == "not_applicable"
    assert next(r for r in rows if r["landtype_code"] == "101")["j1_status"] == "no_data"
