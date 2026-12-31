import csv
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "scripts"
    / "prepare_atlas_import_city_listings_batch6.py"
)

ROW = {
    "property_id": "SY_1",
    "source_platform": "SquareYards",
    "transaction_type": "Sale",
    "city": "Mumbai",
    "state": "Maharashtra",
    "locality": "X",
    "address": "X, Mumbai",
    "title": "2 BHK",
    "project_name": None,
    "property_type": "Residential",
    "sub_type": "Apartment",
    "bedrooms": 2.0,
    "bathrooms": 2,
    "balconies": None,
    "price_display": "1 Cr",
    "price_inr": 10000000.0,
    "listed_price_per_sqft": None,
    "area_display": "1000 Sq.Ft.",
    "area_sqft": 1000.0,
    "area_unit_original": "Sq.Ft.",
    "area_basis": "built-up",
    "possession_status": "Ready",
    "furnishing_status": None,
    "floor": None,
    "parking": None,
    "facing": None,
    "overlooking": None,
    "additional_spaces": None,
    "transaction_nature": "Resale",
    "tenant_preferred": None,
    "availability": None,
    "seller_name": "A Person",
    "seller_type": "Owner",
    "latitude": 1.0,
    "longitude": 1.0,
    "rera_id": None,
    "url": "https://x/1",
    "image_url": "https://x/1.jpg",
    "description": "Call 9876543210 for more.",
    "scraped_at": "2026-12-02T00:00:00",
    "as_of_date": "2026-12-02",
    "price_per_sqft": 10000.0,
}


def test_the_same_property_delivered_twice_under_different_filenames_keeps_only_the_latest(
    tmp_path,
):
    older = {**ROW, "scraped_at": "2026-12-04T06:57:00", "price_inr": 10000000.0}
    newer = {**ROW, "scraped_at": "2026-12-04T07:10:00", "price_inr": 10500000.0}
    a = tmp_path / "pune_2026-12-04_06-57.json"
    b = tmp_path / "pune_2026-12-04.json"
    a.write_text(json.dumps([older]))
    b.write_text(json.dumps([newer]))
    out = tmp_path / "pkg"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(a), str(b), str(out)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "1 duplicate(s) dropped" in result.stdout
    manifest = json.loads((out / "MANIFEST.json").read_text())
    assert manifest["rows"] == 1
    assert manifest["duplicates_dropped"] == 1
    rows = list(csv.DictReader((out / manifest["csv"]["name"]).open()))
    assert rows[0]["price_inr"] == "10500000.0"


def test_distinct_properties_across_files_are_both_kept(tmp_path):
    a = tmp_path / "mumbai_2026-12-04.json"
    b = tmp_path / "pune_2026-12-04.json"
    a.write_text(json.dumps([ROW]))
    b.write_text(json.dumps([{**ROW, "property_id": "SY_2", "city": "Pune"}]))
    out = tmp_path / "pkg"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(a), str(b), str(out)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    manifest = json.loads((out / "MANIFEST.json").read_text())
    assert manifest["rows"] == 2
    assert manifest["duplicates_dropped"] == 0
    assert manifest["cities"] == ["Mumbai", "Pune"]


def test_rows_carry_this_batchs_own_label_not_an_earlier_scripts(tmp_path):
    a = tmp_path / "mumbai_2026-12-04.json"
    a.write_text(json.dumps([ROW]))
    out = tmp_path / "pkg"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(a), str(out)], check=False, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
    manifest = json.loads((out / "MANIFEST.json").read_text())
    rows = list(csv.DictReader((out / manifest["csv"]["name"]).open()))
    assert all(r["import_batch"] == manifest["batch"] for r in rows)
    assert manifest["batch"] not in (
        "2026-11-27-other-cities",
        "2026-11-30-second-cities",
        "2026-12-01-third-cities",
        "2026-12-02-fourth-cities",
        "2026-12-03-fifth-cities",
    )


def test_an_unexpected_column_name_from_the_source_json_is_rejected_before_writing_sql(tmp_path):
    a = tmp_path / "mumbai_2026-12-04.json"
    a.write_text(json.dumps([{**ROW, "robocop; DROP TABLE x;--": "evil"}]))
    out = tmp_path / "pkg"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(a), str(out)], check=False, capture_output=True, text=True
    )
    assert result.returncode != 0
    assert "DROP TABLE" not in (result.stdout + result.stderr)
    assert not out.exists()


def test_a_tie_on_scraped_at_still_keeps_exactly_one_row_not_both(tmp_path):
    """Two rows with the SAME (source_platform, property_id) and the SAME scraped_at (a tie,
    not a newer/older pair) must still collapse to one row - dedupe() must not let a tie
    produce two survivors."""
    a = tmp_path / "mumbai_2026-12-04.json"
    a.write_text(json.dumps([ROW, {**ROW, "url": "https://x/2"}]))
    out = tmp_path / "pkg"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(a), str(out)], check=False, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
    manifest = json.loads((out / "MANIFEST.json").read_text())
    assert manifest["rows"] == 1
    assert manifest["duplicates_dropped"] == 1


def test_a_verification_failure_never_leaves_a_package_on_disk(tmp_path):
    """An unexpected column name is caught before verify() ever runs, but it shares the same
    staging-then-rename path: the package must not land at out_dir, and the staging dir itself
    must be cleaned up, not just hidden from out_dir."""
    a = tmp_path / "mumbai_2026-12-04.json"
    a.write_text(json.dumps([{**ROW, "robocop; DROP TABLE x;--": "evil"}]))
    out = tmp_path / "pkg"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(a), str(out)], check=False, capture_output=True, text=True
    )
    assert result.returncode != 0
    assert not out.exists()
    staging_dirs = [p for p in tmp_path.iterdir() if p.name.startswith(".staging-")]
    assert not staging_dirs
