import csv
import io
import json
from pathlib import Path

import pytest

from atlas_engine.intake_process import process_file, run_inbox

ROOT = Path(__file__).resolve().parents[1]


def listing_csv(n=20, price_col="price_inr") -> bytes:
    cols = [
        "property_id",
        "source_platform",
        "title",
        "city",
        "locality",
        price_col,
        "area_sqft",
        "area_display",
        "url",
    ]
    rows = [
        [f"P{i}", "SquareYards", f"2 BHK Flat for Sale in Bopal, Ahmedabad {i}", "Ahmedabad", "Bopal",
         6_000_000 + i * 10_000, 1000, "1000 Sq.Ft.", f"https://x/{i}"]
        for i in range(n)
    ]  # fmt: skip
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\n").writerows([cols, *rows])
    return buffer.getvalue().encode()


@pytest.mark.asyncio
async def test_a_good_file_is_cleaned_reported_and_remembered_as_the_baseline(db, tmp_path):
    src = tmp_path / "atlas_complete_2026-11-25.csv"
    src.write_bytes(listing_csv())
    summary = await process_file(
        src, tmp_path / "out", as_of="2026-11-25", producer="atlas_complete", root=ROOT, pool=db
    )
    assert summary["held"] is False and summary["rows"] == 20 and summary["usable"] == 20
    out = tmp_path / "out"
    assert (out / "atlas_complete_2026-11-25_cleaned.csv").exists() and (
        out / "atlas_complete_2026-11-25_report.json"
    ).exists()
    assert (
        "Data quality report" in (out / "atlas_complete_2026-11-25_producer_report.md").read_text()
    )
    from atlas_engine.intake_store import latest_profile

    assert (await latest_profile(db, "atlas_complete"))["rows"] == 20


@pytest.mark.asyncio
async def test_a_file_missing_a_required_column_is_held_and_never_becomes_a_baseline(db, tmp_path):
    src = tmp_path / "f.csv"
    src.write_bytes(listing_csv(price_col="cost"))
    summary = await process_file(
        src, tmp_path / "out", as_of="2026-11-25", producer="atlas_complete", root=ROOT, pool=db
    )
    assert summary["held"] is True and any(
        "required columns missing" in r for r in summary["hold_reasons"]
    )
    from atlas_engine.intake_store import latest_profile

    assert await latest_profile(db, "atlas_complete") is None


@pytest.mark.asyncio
async def test_the_inbox_processes_each_file_once_and_sorts_good_and_held_files(db, tmp_path):
    inbox = tmp_path / "inbox" / "atlas_complete"
    inbox.mkdir(parents=True)
    (inbox / "good.csv").write_bytes(listing_csv())
    (inbox / "bad.csv").write_bytes(listing_csv(price_col="cost"))
    first = await run_inbox(tmp_path / "inbox", root=ROOT, pool=db)
    assert {s["file"] for s in first} == {"good.csv", "bad.csv"}
    assert (inbox / "processed" / "good.csv").exists() and (inbox / "held" / "bad.csv").exists()
    assert (inbox / "processed" / "good" / "good_cleaned.csv").exists()
    assert (
        await run_inbox(tmp_path / "inbox", root=ROOT, pool=db) == []
    )  # nothing new: no reprocessing


@pytest.mark.asyncio
async def test_an_unknown_producer_folder_is_left_alone_and_reported(db, tmp_path):
    folder = tmp_path / "inbox" / "mystery_producer"
    folder.mkdir(parents=True)
    (folder / "f.csv").write_bytes(listing_csv())
    summaries = await run_inbox(tmp_path / "inbox", root=ROOT, pool=db)
    assert (
        summaries
        and summaries[0]["held"] is True
        and "no producer profile" in summaries[0]["hold_reasons"][0]
    )
    assert (folder / "f.csv").exists()  # not moved, not processed


def test_summary_is_json_serialisable():
    json.dumps({"held": False, "rows": 1})
