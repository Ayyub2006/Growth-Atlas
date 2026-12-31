import csv
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "scripts"
    / "prepare_atlas_import_city_listings_batch4.py"
)

ROW = {
    "property_id": "SY_1",
    "source_platform": "SquareYards",
    "transaction_type": "Sale",
    "city": "Delhi",
    "state": "Delhi",
    "locality": "X",
    "address": "X, Delhi",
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


def test_many_flat_city_lists_are_merged_cleaned_and_pass_verification(tmp_path):
    a = tmp_path / "delhi.json"
    b = tmp_path / "pune.json"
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
    assert "VERIFICATION: identical to the source" in result.stdout
    manifest = json.loads((out / "MANIFEST.json").read_text())
    assert manifest["rows"] == 2 and manifest["rows_with_contact_removed"] == 2
    assert manifest["cities"] == ["Delhi", "Pune"]
    assert "seller_name" not in manifest["columns"]
    csv_text = (out / manifest["csv"]["name"]).read_text()
    assert "A Person" not in csv_text and "9876543210" not in csv_text
    assert (out / "schema.sql").read_text().count("external_listing_snapshot_4") >= 2


def test_rows_carry_this_batchs_own_label_not_an_earlier_scripts(tmp_path):
    a = tmp_path / "delhi.json"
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
    )


def test_an_unexpected_column_name_from_the_source_json_is_rejected_before_writing_sql(tmp_path):
    a = tmp_path / "delhi.json"
    a.write_text(json.dumps([{**ROW, "robocop; DROP TABLE x;--": "evil"}]))
    out = tmp_path / "pkg"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(a), str(out)], check=False, capture_output=True, text=True
    )
    assert result.returncode != 0
    assert "DROP TABLE" not in (result.stdout + result.stderr)
    assert not out.exists()


def test_a_verification_failure_never_leaves_a_package_on_disk(tmp_path):
    """A duplicate (source_platform, property_id) trips verify()'s own duplicate-key check; the package must
    not land at out_dir on that failure (fail-open packaging would otherwise leave an unverified drop looking
    like a finished, safe-to-ship one)."""
    a = tmp_path / "delhi.json"
    a.write_text(
        json.dumps([ROW, {**ROW, "city": "Pune"}])
    )  # same source_platform+property_id, twice
    out = tmp_path / "pkg"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(a), str(out)], check=False, capture_output=True, text=True
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "duplicate" in (result.stdout + result.stderr)
    assert not out.exists()
    staging_dirs = [p for p in tmp_path.iterdir() if p.name.startswith(".staging-")]
    assert (
        not staging_dirs
    )  # the temp staging directory is cleaned up too, not just hidden from out_dir
