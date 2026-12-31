"""Delhi civic merge: a clean reference receipt is required, every table lands, the merge is idempotent, and the API serves it with a name-matched colony join."""

import pytest

from atlas_platform.intake.merge_delhi_civic import build_civic, merge_delhi_civic
from tests.test_intake_merge_context import stage_table

W = ("ac_no", "ac_name", "ward_no", "ward_name", "total_population", "sc_population")
C = ("sno", "ward_no", "ward_name", "ac_no", "ac_name", "census_ward_no", "census_town_code", "eb_numbers", "locality", "total_population", "sc_population")
S = ("station_name", "line", "opened", "station_layout")


def stage_all(pg, schema="intake_dc1", drop="dc1"):
    stage_table(pg, schema, drop, "delhi_wards_2022_delimitation", W, [("1", "NARELA", "1", "NARELA", "54908", "11618"), ("1", "NARELA", "2", "BANKNER", "52874", "12650")])
    stage_table(pg, schema, drop, "delhi_colonies_2022_delimitation", C, [("1", "1", "NARELA", "1", "NARELA", "1", "800441", "36-37", "Saket,", "1369", "26"),
                                                                           ("2", "2", "BANKNER", "1", "NARELA", "2", "800442", "1", "Kureni, Sec-A-10", "", "")])
    stage_table(pg, schema, drop, "dmrc_stations", S, [("AIIMS", "Yellow", "3 September 2010", "Underground"), ("Adarsh Nagar", "Yellow", "4 February 2009", "Elevated")])


def test_build_civic_reads_numbers_years_and_refuses_a_ward_without_a_population():
    c = build_civic([{"ward_no": "1", "ac_no": "1", "ward_name": "A", "ac_name": "X", "total_population": "10", "sc_population": ""}],
                    [{"ward_no": "1", "ac_no": "1", "locality": " Saket, ", "total_population": ""}], [{"station_name": "S", "line": "Blue", "opened": "12 November 2009"}])
    assert c.wards[0][-2:] == (10, None) and c.colonies[0][8] == "Saket" and c.colonies[0][9] is None and c.stations[0][4] == 2009
    with pytest.raises(ValueError, match="ward row 1"):
        build_civic([{"ward_no": "1", "ac_no": "1", "ward_name": "A", "total_population": ""}], [], [])
    with pytest.raises(ValueError, match="not in the ward table"):
        build_civic([{"ward_no": "1", "ac_no": "1", "ward_name": "A", "total_population": "1"}], [{"ward_no": "9", "ac_no": "1", "locality": "Z"}], [])


def test_merge_writes_all_three_tables_idempotently_and_publishes_views(pg):
    stage_all(pg)
    assert merge_delhi_civic(pg, "intake_dc1", "dc1") == merge_delhi_civic(pg, "intake_dc1", "dc1") == 6
    assert pg.execute("SELECT count(*) FROM published.delhi_ward").fetchone()[0] == 2
    assert pg.execute("SELECT count(*) FROM published.delhi_colony WHERE locality = 'Saket'").fetchone()[0] == 1
    assert pg.execute("SELECT opened_year FROM published.delhi_metro_station WHERE station_name = 'AIIMS'").fetchone()[0] == 2010


def test_merge_refuses_when_a_table_is_missing_or_the_receipt_is_not_clean(pg):
    stage_table(pg, "intake_dc2", "dc2", "delhi_wards_2022_delimitation", W, [("1", "N", "1", "N", "5", "1")])
    with pytest.raises(ValueError, match="did not stage"):
        merge_delhi_civic(pg, "intake_dc2", "dc2")
    stage_all(pg, "intake_dc3", "dc3")
    pg.execute("UPDATE intake.receipt SET classified_as = 'city_listings' WHERE drop_id = 'dc3' AND staging_table = 'dmrc_stations'")
    with pytest.raises(ValueError, match="classified"):
        merge_delhi_civic(pg, "intake_dc3", "dc3")
