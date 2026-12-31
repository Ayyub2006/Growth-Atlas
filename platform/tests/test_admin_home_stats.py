"""Admin home figures: read from the real schema, and a figure that cannot be read is None instead of breaking the page."""

from atlas_platform.admin.home_stats import _COUNTS, home_stats


def test_every_count_reads_on_the_migrated_schema(pg):
    stats = home_stats(pg)
    assert [c["label"] for c in stats["counts"]] == list(_COUNTS)
    assert all(c["value"] == 0 for c in stats["counts"]), "an empty database counts zero, not None: the queries are valid"
    assert stats["drops"] == [] and stats["days"] == []


def test_a_missing_table_gives_none_and_later_figures_still_read(pg, monkeypatch):
    monkeypatch.setitem(_COUNTS, "asking-rate benchmarks", "SELECT count(*) FROM ext_macpc.no_such_table")
    stats = home_stats(pg)
    by = {c["label"]: c["value"] for c in stats["counts"]}
    assert by["asking-rate benchmarks"] is None
    assert by["macro and housing-finance points"] == 0, "the figure after the failed one is still read (rollback worked)"
