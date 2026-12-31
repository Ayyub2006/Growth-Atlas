"""The coverage ledger: every staged table has a disposition; a table nobody mapped is reported, never silently left."""

from atlas_platform.intake.coverage import LEDGER, disposition, uncovered
from atlas_platform.intake.market_rates import _MB_TABLES
from atlas_platform.intake.merge_context import SOURCES


def test_every_context_and_rate_source_is_read():
    for t, _ in [*SOURCES.values(), *_MB_TABLES.values()]:
        d = disposition(t)
        assert d and d[1] == "read", t


def test_an_unmapped_table_is_reported_and_a_family_pattern_covers_its_members():
    assert uncovered(["reference_new_unmapped_thing", "reference_cushman_ahmedabad_marketbeat_page"]) == ["reference_new_unmapped_thing"]
    assert disposition("reference_squareyards_rates_property_rates_gift_city_g_652ac9a6")[0] == "asking-rate benchmarks"


def test_statuses_are_known_and_every_group_names_where_it_shows():
    for g, (status, where, pats) in LEDGER.items():
        assert status in ("read", "planned", "not_a_block") and where and pats, g
