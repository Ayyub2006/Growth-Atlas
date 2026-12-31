import pytest

from atlas_engine.intake_gates import (
    Gates,
    build_anomalies,
    evaluate_gates,
    file_profile,
    producer_report,
)


def row(**over):
    base = {
        "source_family": "SquareYards", "city": "Ahmedabad", "locality": "Bopal", "locality_raw": "Bopal",
        "locality_id": "bopal", "project_name": "P", "bhk": "2", "price_inr": "6000000", "area_sqft": "1000",
        "url_listing": "https://x/1", "flags": "", "usable": "true", "property_type": "Residential",
        "title": "2 BHK Flat for Sale in Bopal, Ahmedabad",
    }  # fmt: skip
    return {**base, **over}


def good_rows(n=100):
    return [row() for _ in range(n)]


def test_a_clean_file_has_a_profile_and_passes_the_default_gates():
    profile = file_profile(good_rows(), columns={"price_inr", "area_sqft", "locality", "title"})
    assert profile["rows"] == 100 and profile["usable_rate"] == 1.0
    assert evaluate_gates(profile, None, Gates()).hold is False


def test_missing_required_columns_hold_the_file():
    profile = file_profile(good_rows(), columns={"price_inr"})
    result = evaluate_gates(profile, None, Gates(required_columns=("price_inr", "area_sqft")))
    assert result.hold and any(
        "required columns missing: area_sqft" in v.text for v in result.violations
    )


def test_a_low_usable_rate_holds_the_file():
    rows = [row(usable="false", flags="ppsf:outlier") for _ in range(70)] + good_rows(30)
    result = evaluate_gates(file_profile(rows, columns=set()), None, Gates(min_usable_rate=0.5))
    assert result.hold and any("usable rate" in v.text for v in result.violations)


def test_a_big_row_count_swing_against_the_previous_file_holds_the_file():
    previous = file_profile(good_rows(100), columns=set())
    result = evaluate_gates(
        file_profile(good_rows(20), columns=set()), previous, Gates(max_row_swing=0.5)
    )
    assert result.hold and any("row count" in v.text for v in result.violations)


def test_a_drop_in_a_fill_rate_is_a_warning_and_new_or_missing_columns_are_reported_not_fatal():
    previous = file_profile(good_rows(100), columns={"a", "b"})
    degraded = [row(locality_id="") for _ in range(100)]
    result = evaluate_gates(
        file_profile(degraded, columns={"a", "c"}), previous, Gates(max_fill_drop=0.2)
    )
    texts = " | ".join(v.text for v in result.violations)
    assert (
        not result.hold
        and "locality_id fill" in texts
        and "new columns: c" in texts
        and "columns gone: b" in texts
    )


def test_anomalies_group_defect_classes_with_counts_and_examples():
    rows = good_rows(3) + [
        row(
            source_family="MagicBricks",
            locality_id="",
            locality="Chharodi",
            flags="locality:unmatched",
            title="t1",
        ),
        row(
            source_family="MagicBricks",
            locality_id="",
            locality="Chharodi",
            flags="locality:unmatched",
            title="t2",
        ),
        row(url_listing="", flags="url:junk", title="t3"),
        row(flags="price:invalid", price_inr="", title="t4"),
    ]
    anomalies = {
        a["kind"]: a for a in build_anomalies(rows, unknown_tables=["Mystery"], new_columns=["z"])
    }
    assert anomalies["locality:unmatched"]["count"] == 2 and anomalies["locality:unmatched"]["top"][
        0
    ] == ("Chharodi", 2)
    assert anomalies["url:junk"]["count"] == 1 and anomalies["price:invalid"]["examples"] == ["t4"]
    assert anomalies["unknown_tables"]["count"] == 1 and anomalies["new_columns"]["examples"] == [
        "z"
    ]


def test_the_producer_report_names_each_defect_and_what_to_fix_at_the_source():
    report = producer_report("atlas_complete", "2026-11-25", build_anomalies(
        [row(url_listing="", flags="url:junk", title="x") for _ in range(5)], unknown_tables=[], new_columns=[]), rows=5)  # fmt: skip
    assert (
        "atlas_complete" in report
        and "url:junk" in report
        and "5" in report
        and "listing" in report.lower()
    )


@pytest.mark.parametrize("rows", [[], [row(price_inr="x")]])
def test_degenerate_files_do_not_raise(rows):
    profile = file_profile(rows, columns=set())
    assert evaluate_gates(profile, None, Gates()).hold in (True, False)


def test_anomaly_examples_fall_back_to_the_source_row_id_when_there_is_no_title():
    rows = [{"flags": "url:junk", "source_row_id": f"MB_{i}", "usable": "true"} for i in range(5)]
    [entry] = build_anomalies(rows, unknown_tables=[], new_columns=[])
    assert entry["examples"] == ["MB_0", "MB_1", "MB_2"]
