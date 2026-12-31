from datetime import UTC, date, datetime

from atlas_platform.intake.report import format_report, write_receipt

DROP = (
    "city_v2",
    "merged",
    "1",
    "1",
    "87280",
    "1",
    "0",
    "0",
    "merged city_listing_summary: 829 summary rows; published drop city_v2",
)


def test_report_shows_freshness_usable_share_and_flags_a_stale_dataset_without_blocking():
    fresh = format_report(
        [DROP],
        [("city_listing_summary", "2026-11-27", "2026-11-28", "87280", "83122")],
        date(2026, 11, 29),
    )
    assert (
        "newest capture 2026-11-27 (2 days old)" in fresh
        and "83,122 of 87,280 delivered listings usable (95.2%)" in fresh
    )
    assert "OLDER SNAPSHOT" not in fresh and "1/1 tables ok" in fresh
    stale = format_report(
        [DROP],
        [("city_listing_summary", "2026-11-01", "2026-11-02", "10", "9")],
        date(2026, 11, 29),
    )
    assert (
        "28 days old; OLDER SNAPSHOT: follow up for a fresh drop (still published)" in stale
    )  # a flag, nothing is withheld
    assert "none" in format_report([], [], date(2026, 11, 29))
    assert "receipts not all ok" in format_report(
        [("d", "staged", "2", "1", "5", "1", "0", "0", "")], [], date(2026, 11, 29)
    )


def test_coverage_belongs_to_its_own_dataset_only():
    out = format_report(
        [],
        [
            ("city_listing_summary", "2026-11-27", "2026-11-28", "87280", "83122"),
            ("other_dataset", "2026-11-27", "2026-11-28", "", ""),
        ],
        date(2026, 11, 29),
    )
    line = {ln.split(":")[0].strip(): ln for ln in out.splitlines() if "newest capture" in ln}
    assert "83,122 of 87,280" in line["city_listing_summary"]
    assert (
        "83,122" not in line["other_dataset"]
        and "no coverage receipt for this dataset" in line["other_dataset"]
    )


def test_receipts_are_never_overwritten_even_within_the_same_second(tmp_path):
    t = datetime(2026, 11, 28, 16, 30, 5, tzinfo=UTC)
    a = write_receipt(tmp_path, "first", t)
    b = write_receipt(
        tmp_path, "second", t
    )  # same second: exclusive create, so a suffix, not an overwrite
    c = write_receipt(tmp_path, "third", datetime(2026, 11, 28, 16, 31, 0, tzinfo=UTC))
    assert (a.read_text(), b.read_text(), c.read_text()) == ("first", "second", "third")
    assert (
        len({a.name, b.name, c.name}) == 3
        and a.name == "intake-report-20261128T163005Z.txt"
        and b.name.endswith("-2.txt")
    )
