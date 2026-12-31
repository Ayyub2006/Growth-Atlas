import io
import json
from pathlib import Path

import openpyxl
import pytest

from atlas_engine.formats.values.locality import load_gazetteer
from atlas_engine.intake_run import assign_roles, load_profile, run_intake
from atlas_engine.intake_tables import LoadedTables

ROOT = Path(__file__).resolve().parents[1]
GZ = load_gazetteer(ROOT / "config" / "gazetteer" / "ahmedabad.yaml")
PROFILE = load_profile(ROOT / "config" / "intake" / "atlas_complete.yaml")


def listing(i: int) -> dict:
    return {
        "property_id": f"MB{i}", "source_platform": "MagicBricks",
        "title": f"3 BHK Flat for Sale in Proj {i}, Bopal, Ahmedabad", "project_name": "",
        "builder_name": "Private Developer / Resale", "property_type": "Residential", "sub_type": "Flat",
        "city": "Ahmedabad", "locality": "Ahmedabad", "address": "Ahmedabad", "price_display": "x",
        "price_inr": 6_000_000.0 + i * 20_000, "price_per_sqft": 1.0, "area_display": "1000 Sq.Ft.",
        "area_sqft": 1000.0, "area_unit": "Sq.Ft.", "bedrooms": None, "bathrooms": None,
        "possession_status": "Ready To Move", "floor": None, "parking": None, "seller_name": "View Number",
        "seller_type": "Owner", "url": "https://www.magicbricks.comjavascript:void(0)",
    }  # fmt: skip


LISTINGS = [listing(i) for i in range(20)]
BENCH = [{"city": "Ahmedabad", "data_type": "Quarterly City Trend", "locality": "Bopal", "rate_inr_sqft": 6500.0,
          "change_pct": "N/A", "period": "Sep 2026", "source": "SquareYards Research"}]  # fmt: skip


def as_csv() -> bytes:
    cols = list(LISTINGS[0])
    return "\n".join(
        [",".join(cols)]
        + [",".join('"' + str("" if r[c] is None else r[c]) + '"' for c in cols) for r in LISTINGS]
    ).encode()


def as_json() -> bytes:
    return json.dumps(
        {"metadata": {"t": 1}, "properties": LISTINGS, "micro_market_benchmarks": BENCH,
         "city_summaries": {"Ahmedabad": {"n": 20}}}
    ).encode()  # fmt: skip


def as_xlsx() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Master Properties"
    ws.append(list(LISTINGS[0]))
    for row in LISTINGS:
        ws.append(list(row.values()))
    for title, rows in (
        ("Benchmark Rates", BENCH),
        ("City Summaries", [{"city": "Ahmedabad", "n": 20}]),
    ):
        sheet = wb.create_sheet(title)
        sheet.append(list(rows[0]))
        sheet.append(list(rows[0].values()))
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


async def run(body: bytes, name: str, profile=PROFILE):
    return await run_intake(body, name, as_of="2026-11-25", profile=profile, gazetteer=GZ)


def comparable(rows):
    return [{k: v for k, v in r.items() if k != "file_sha256"} for r in rows]


@pytest.mark.asyncio
async def test_the_same_export_gives_the_same_cleaned_listings_in_every_format():
    results = [
        await run(as_csv(), "x.csv"),
        await run(as_json(), "x.json"),
        await run(as_xlsx(), "x.xlsx"),
    ]
    base = comparable(results[0].listings)
    assert len(base) == 20 and base[0]["locality"] == "Bopal"
    for other in results[1:]:
        assert comparable(other.listings) == base


@pytest.mark.asyncio
async def test_published_rates_come_out_with_a_parsed_period_in_json_and_excel():
    for body, name in ((as_json(), "x.json"), (as_xlsx(), "x.xlsx")):
        result = await run(body, name)
        [rate] = result.published_rates
        assert (rate["locality"], rate["rate_inr_sqft"], rate["period_label"]) == (
            "Bopal",
            "6500",
            "2026-09",
        )
        assert (
            rate["period_start"] == "2026-09-01"
            and rate["measure_type"] == "context"
            and rate["as_of"] == "2026-11-25"
        )


@pytest.mark.asyncio
async def test_every_table_gets_a_role_and_nothing_is_dropped_silently():
    result = await run(as_json(), "x.json")
    roles = {r["table"]: r["role"] for r in result.report["tables"]}
    assert roles["properties"] == "listing" and roles["micro_market_benchmarks"] == "published_rate"
    assert roles["city_summaries"] == "derived_ignore" and roles["metadata"] == "context_ignore"
    assert result.report["held"] is False


@pytest.mark.asyncio
async def test_without_a_profile_a_listing_table_is_proposed_by_signature_but_the_file_is_held():
    result = await run(as_csv(), "x.csv", profile=None)
    assert result.report["held"] is True and "roles_unconfirmed" in result.report["hold_reasons"]
    assert (
        result.report["tables"][0]["role"] == "listing"
        and result.report["tables"][0]["how"] == "signature"
    )


def test_assign_roles_marks_unknown_tables_and_reports_how():
    loaded = LoadedTables(
        "json",
        {
            "properties": [{"price_inr": "1", "area_sqft": "2", "locality": "x"}],
            "mystery": [{"a": "1"}],
        },
    )
    roles = {r.table: (r.role, r.how) for r in assign_roles(loaded, PROFILE)}
    assert roles["properties"] == ("listing", "profile") and roles["mystery"] == ("unknown", "none")


@pytest.mark.asyncio
async def test_hostile_files_return_a_held_report_not_an_exception():
    result = await run(b"\x00\x01garbage", "x.bin")
    assert result.report["held"] is True and result.listings == []


@pytest.mark.asyncio
async def test_a_skipped_section_can_never_be_a_listing_even_if_the_profile_says_so():
    profile = {**PROFILE, "metadata": "listing", "hexahome_index": "published_rate"}
    body = json.dumps(
        {"metadata": {"a": 1}, "hexahome_index": {"x": 1}, "properties": LISTINGS}
    ).encode()
    result = await run(body, "x.json", profile=profile)
    roles = {r["table"]: r["role"] for r in result.report["tables"]}
    assert roles["metadata"] == "unknown" and roles["hexahome_index"] == "unknown"
    assert roles["properties"] == "listing" and len(result.listings) == 20


@pytest.mark.asyncio
async def test_any_internal_error_returns_a_held_report_not_an_exception(monkeypatch):
    import atlas_engine.intake_run as module

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(module, "clean_file", boom)
    result = await run(as_json(), "x.json")
    assert result.report["held"] is True and "internal_error" in result.report["hold_reasons"]
    assert result.listings == [] and result.published_rates == []


@pytest.mark.asyncio
async def test_gates_hold_a_file_missing_a_required_column_and_the_report_carries_anomalies_and_a_producer_report():
    from atlas_engine.intake_gates import Gates

    result = await run_intake(
        as_json(), "x.json", as_of="2026-11-25", profile=PROFILE, gazetteer=GZ,
        gates=Gates(required_columns=("price_inr", "listing_url_that_is_not_there")), previous=None,
    )  # fmt: skip
    assert result.report["held"] is True
    assert any("required columns missing" in reason for reason in result.report["hold_reasons"])
    assert result.report["profile"]["rows"] == 20
    assert any(a["kind"] == "url:junk" for a in result.report["anomalies"])
    assert "url:junk" in result.report["producer_report"]


@pytest.mark.asyncio
async def test_gates_pass_a_normal_file_and_compare_with_the_previous_profile():
    first = await run_intake(as_json(), "x.json", as_of="2026-11-25", profile=PROFILE, gazetteer=GZ)
    assert first.report["held"] is False
    shrunk = {**first.report["profile"], "rows": 1000}
    second = await run_intake(
        as_json(), "x.json", as_of="2026-11-26", profile=PROFILE, gazetteer=GZ, previous=shrunk
    )
    assert second.report["held"] is True and any(
        "row count" in r for r in second.report["hold_reasons"]
    )


def test_a_producer_config_gives_name_roles_and_gates():
    from atlas_engine.intake_run import load_producer

    producer = load_producer(ROOT / "config" / "intake" / "atlas_complete.yaml")
    assert producer.name == "atlas_complete" and producer.roles["properties"] == "listing"
    assert "price_inr" in producer.gates.required_columns and 0 < producer.gates.min_usable_rate < 1
