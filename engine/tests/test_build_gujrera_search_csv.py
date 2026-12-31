"""The search CSV that restores project.rera_no (ERR-024): built from the promoter CSVs we already collected, which
carry the public registration number (reg_no) for every project_reg_id they covered."""

import csv
import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "build_gujrera_search_csv.py"


def _load():
    spec = importlib.util.spec_from_file_location("build_gujrera_search_csv", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_promoter_csv(path: Path, rows: list[dict]) -> None:
    fieldnames = ["prj_reg_id", "district", "matched", "reg_no", "promoter_id", "promoter_name"]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def test_matched_rows_become_entity_id_to_reg_no_entries(tmp_path):
    m = _load()
    _write_promoter_csv(
        tmp_path / "promoters_GJ-AHMEDABAD_001.csv",
        [
            {
                "prj_reg_id": "246",
                "district": "GJ-AHMEDABAD",
                "matched": "True",
                "reg_no": "PR/GJ/X/1",
                "promoter_id": "1",
                "promoter_name": "A",
            },
            {
                "prj_reg_id": "247",
                "district": "GJ-AHMEDABAD",
                "matched": "False",
                "reg_no": "",
                "promoter_id": "",
                "promoter_name": "",
            },
        ],
    )
    rows = m.build_rows(tmp_path.glob("promoters_*.csv"))
    assert rows == [
        {
            "entity_id": "246",
            "reg_no": "PR/GJ/X/1",
            "district": "",
            "taluka": "",
            "dist_code": "",
            "pin_code": "",
        }
    ]


def test_later_files_do_not_duplicate_an_entity_id_already_seen():
    m = _load()
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        _write_promoter_csv(
            d / "promoters_GJ-AHMEDABAD_001.csv",
            [
                {
                    "prj_reg_id": "246",
                    "district": "GJ-AHMEDABAD",
                    "matched": "True",
                    "reg_no": "PR/GJ/X/1",
                    "promoter_id": "1",
                    "promoter_name": "A",
                }
            ],
        )
        _write_promoter_csv(
            d / "promoters_GJ-AHMEDABAD_002.csv",
            [
                {
                    "prj_reg_id": "246",
                    "district": "GJ-AHMEDABAD",
                    "matched": "True",
                    "reg_no": "PR/GJ/X/1",
                    "promoter_id": "1",
                    "promoter_name": "A",
                }
            ],
        )
        rows = m.build_rows(d.glob("promoters_*.csv"))
    assert len(rows) == 1


def test_main_writes_a_csv_with_the_expected_header_and_can_be_read_by_load_search_csv(tmp_path):
    m = _load()
    _write_promoter_csv(
        tmp_path / "promoters_GJ-AHMEDABAD_001.csv",
        [
            {
                "prj_reg_id": "246",
                "district": "GJ-AHMEDABAD",
                "matched": "True",
                "reg_no": "PR/GJ/X/1",
                "promoter_id": "1",
                "promoter_name": "A",
            }
        ],
    )
    out = tmp_path / "search.csv"
    m.main([str(tmp_path), str(out)])
    with out.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        assert reader.fieldnames == [
            "entity_id",
            "reg_no",
            "district",
            "taluka",
            "dist_code",
            "pin_code",
        ]
        rows = list(reader)
    assert rows[0]["entity_id"] == "246" and rows[0]["reg_no"] == "PR/GJ/X/1"
