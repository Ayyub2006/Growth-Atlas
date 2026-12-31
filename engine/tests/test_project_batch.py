from atlas_engine.formats.project_batch import load_search_csv, summarise


def test_search_csv_is_indexed_by_entity_id_and_keeps_only_needed_columns(tmp_path):
    path = tmp_path / "s.csv"
    path.write_text(
        "entity_id,reg_no,district,taluka,dist_code,pin_code,project_name,address\n"
        "17188,PR/GJ/X,Ahmedabad,Daskroi,AHME,380058,Name,Private Address\n"
    )
    rows = load_search_csv(path)
    assert set(rows["17188"]) == {"reg_no", "district", "taluka", "dist_code", "pin_code"}
    assert rows["17188"]["reg_no"] == "PR/GJ/X"


def test_summary_counts_flags_and_review():
    rows = [
        {"flags": ["pin:blank"], "needs_review": False},
        {"flags": ["pin:blank", "geo:conflict(name|rera)"], "needs_review": True},
    ]
    summary = summarise(rows)
    assert summary["projects"] == 2 and summary["needs_review"] == 1
    assert summary["flags"] == {"pin:blank": 2, "geo:conflict(name|rera)": 1}
