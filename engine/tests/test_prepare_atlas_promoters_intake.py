import csv
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "prepare_atlas_promoters_intake.py"

ROW = {
    "prj_reg_id": "PR/GJ/AHMEDABAD/1",
    "district": "AHMEDABAD",
    "matched": "true",
    "reg_no": "PR/GJ/AHMEDABAD/0001",
    "promoter_id": "P1",
    "promoter_name": "Example Developers",
    "promoter_type": "Company",
    "project_name": "Example Towers",
    "project_type": "Residential",
    "name_withheld": "false",
    "source_url": "https://gujrera.gujarat.gov.in/x",
    "fetched_at": "2026-12-01T00:00:00",
}


def write_batch(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(ROW.keys()))
        writer.writeheader()
        writer.writerows(rows)


def test_two_project_rows_for_the_same_promoter_collapse_to_one(tmp_path):
    batch_dir = tmp_path / "promoters"
    batch_dir.mkdir()
    write_batch(
        batch_dir / "promoters_GJ-AHMEDABAD_001.csv",
        [ROW, {**ROW, "project_name": "Example Heights", "fetched_at": "2026-12-02T00:00:00"}],
    )
    out = tmp_path / "pkg"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(batch_dir), str(out)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    manifest = json.loads((out / "MANIFEST.json").read_text())
    assert manifest["rows"] == 1
    rows = list(csv.DictReader((out / manifest["csv"]["name"]).open()))
    assert rows[0]["fetched_at"] == "2026-12-02T00:00:00"
    assert set(rows[0].keys()) == set(manifest["columns"])
    assert "project_name" not in rows[0]


def test_distinct_promoters_from_different_batches_are_both_kept(tmp_path):
    batch_dir = tmp_path / "promoters"
    batch_dir.mkdir()
    write_batch(batch_dir / "promoters_GJ-AHMEDABAD_001.csv", [ROW])
    write_batch(
        batch_dir / "promoters_GJ-SURAT_001.csv",
        [{**ROW, "reg_no": "PR/GJ/SURAT/0002", "promoter_id": "P2", "district": "SURAT"}],
    )
    out = tmp_path / "pkg"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(batch_dir), str(out)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    manifest = json.loads((out / "MANIFEST.json").read_text())
    assert manifest["rows"] == 2
    assert manifest["distinct_promoters"] == 2
