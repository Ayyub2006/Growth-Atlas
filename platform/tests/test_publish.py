import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from atlas_platform import districts, locality, publish, series
from tests.test_gujrera import AS_OF, gujrera, prow, write_rows

SEEDS = Path(__file__).parents[1] / "seeds"
BOPAL = "/gujarat/ahmedabad/bopal"


@pytest.fixture
def seeded(pg):
    series.load_sources(pg, SEEDS / "sources.yaml")
    locality.seed_gazetteer(pg, SEEDS / "gazetteer" / "ahmedabad.yaml")
    districts.seed_districts(pg, SEEDS / "gazetteer" / "gujarat_districts.yaml")
    return pg


def area_id(conn, name):
    return conn.execute(
        "SELECT id FROM area WHERE name=%s AND level='locality'", (name,)
    ).fetchone()[0]


def family(conn, fam):
    conn.execute(
        "INSERT INTO source_registry(id, origin_family, measure_type, allowed_area_levels) "
        "VALUES (%s, %s, 'asking_price', '{locality}') ON CONFLICT DO NOTHING",
        (f"pub_{fam}", fam),
    )
    return f"pub_{fam}"


def batch(conn, basis="source_observed", as_of=date(2026, 11, 20), source=None):
    return conn.execute(
        "INSERT INTO import_ledger(source_id, outcome, date_basis, as_of, evidence_note) "
        "VALUES (%s,'committed',%s,%s,%s) RETURNING batch_id",
        (source, basis, as_of, "test fixture" if basis == "source_observed" else None),
    ).fetchone()[0]


def listing(
    conn,
    batch_id,
    source,
    loc,
    key,
    price,
    as_of=date(2026, 11, 20),
    ptype="Residential Apartment",
    basis="carpet",
):
    eid = conn.execute(
        "INSERT INTO entity(source_id, source_key, area_id) VALUES (%s,%s,%s) "
        "ON CONFLICT (source_id, source_key) DO UPDATE SET area_id=EXCLUDED.area_id RETURNING id",
        (source, key, loc),
    ).fetchone()[0]
    fields = json.dumps(
        {"price": str(price * 1000), "area": "1000", "ptype": ptype, "area_basis": basis}
    )
    conn.execute(
        "INSERT INTO observation(entity_id, batch_id, as_of, fields, fields_hash) "
        "VALUES (%s,%s,%s,%s,%s)",
        (eid, batch_id, as_of, fields, f"h{eid}-{price}"),
    )
    return eid


def two_families(conn, bopal, a_price=5000, b_price=5400, basis="source_observed"):
    a, b = family(conn, "fa"), family(conn, "fb")
    bt = batch(conn, basis)
    listing(conn, bt, a, bopal, "a1", a_price)
    listing(conn, bt, b, bopal, "b1", b_price)
    return a, b


def card(conn, slug="bopal", ptype="flat", basis="carpet"):
    return conn.execute(
        "SELECT tier, low, high, figure, price_as_of, date_basis, projects_total, "
        "projects_future_completion, rera_as_of, coverage_status FROM published.locality_card "
        "WHERE slug=%s AND ptype=%s AND area_basis=%s",
        (slug, ptype, basis),
    ).fetchone()


def test_first_publish_writes_every_card_and_all_pages(seeded):
    rep = publish.publish(seeded)
    assert rep.cards == 79
    assert BOPAL in rep.changed_pages and len(rep.changed_pages) == 79
    assert card(seeded)[0] == "coming_soon"
    assert card(seeded)[1:4] == (None, None, None)


def test_second_publish_changes_nothing(seeded):
    publish.publish(seeded)
    assert publish.publish(seeded).changed_pages == []


def test_changing_one_bopal_observation_changes_only_bopal(seeded):
    bopal = area_id(seeded, "Bopal")
    a, _b = two_families(seeded, bopal)
    publish.publish(seeded)
    assert card(seeded)[0] == "range"
    listing(seeded, batch(seeded), a, bopal, "a1", 5200, as_of=date(2026, 11, 21))
    assert publish.publish(seeded).changed_pages == [BOPAL]
    low, high = card(seeded)[1:3]
    assert (
        low <= 5200 and high >= 5400 and low < high
    )  # a range that covers what the two families say


def test_acquired_only_data_never_sets_the_updated_date(seeded):
    two_families(seeded, area_id(seeded, "Bopal"), basis="acquired_only")
    publish.publish(seeded)
    row = card(seeded)
    assert row[0] == "range"  # levels may seed a range
    assert row[4] is None and row[5] == "acquired_only"
    updated = seeded.execute("SELECT data_updated FROM page_state WHERE path=%s", (BOPAL,))
    assert updated.fetchone() == (None,)


def test_source_observed_data_sets_the_updated_date(seeded):
    two_families(seeded, area_id(seeded, "Bopal"))
    publish.publish(seeded)
    assert card(seeded)[4:6] == (date(2026, 11, 20), "source_observed")
    updated = seeded.execute("SELECT data_updated FROM page_state WHERE path=%s", (BOPAL,))
    assert updated.fetchone() == (date(2026, 11, 20),)


def test_switching_a_source_off_and_republishing_removes_it_from_the_card(seeded):
    a, _b = two_families(seeded, area_id(seeded, "Bopal"))
    publish.publish(seeded)
    seeded.execute("UPDATE source_registry SET enabled=false WHERE id=%s", (a,))
    rep = publish.publish(seeded)
    assert rep.changed_pages == [BOPAL]
    assert card(seeded)[0] == "range"  # the remaining family still gives an indicative range
    assert seeded.execute(
        "SELECT families_used FROM published.locality_card WHERE slug='bopal' AND ptype='flat' AND area_basis='carpet'"
    ).fetchone() == (1,)


def _gj(conn, tmp_path, rows):
    return gujrera.import_gujrera(conn, write_rows(tmp_path, rows), AS_OF)


def test_project_counts_use_the_most_specific_alias_and_never_double_count(seeded, tmp_path):
    _gj(
        seeded,
        tmp_path,
        [
            prow(
                1, "1", "2", address="Plot 5, South Bopal, Ahmedabad", completion_date="31/12/2028"
            ),
            prow(2, "1", "2", address="Near Bopal gam, Ahmedabad"),
            prow(3, "1", "2", address="Between Bopal and Shela, Ahmedabad"),  # ambiguous
            prow(4, "1", "2", address="Somewhere unnamed, Ahmedabad"),  # names no locality
        ],
    )
    review_before = seeded.execute("SELECT count(*) FROM locality_review").fetchone()[0]
    publish.publish(seeded)
    south = card(seeded, "south-bopal")
    assert (south[6], south[7], south[8], south[9]) == (1, 1, AS_OF, "matched")
    assert card(seeded, "bopal")[6:8] == (1, 0)
    assert card(seeded, "shela")[6:8] == (None, None)
    queued = seeded.execute("SELECT raw_name FROM locality_review ORDER BY raw_name").fetchall()
    assert len(queued) - review_before == 1  # only the ambiguous address, never "names none"
    assert any("Between Bopal and Shela" in q[0] for q in queued)
    publish.publish(seeded)
    assert seeded.execute("SELECT count(*) FROM locality_review").fetchone()[0] == len(queued)


def test_project_page_carries_its_locality_slug(seeded, tmp_path):
    _gj(seeded, tmp_path, [prow(1, "1", "2", address="Plot 5, South Bopal, Ahmedabad")])
    publish.publish(seeded)
    got = seeded.execute("SELECT city, locality_slug FROM published.project_public").fetchall()
    assert got == [("Ahmedabad", "south-bopal")]


def test_city_gate_is_published_and_failing_at_zero_coverage(seeded):
    publish.publish(seeded)
    row = seeded.execute(
        "SELECT city, localities_known, localities_range_or_better, share, gate_share, gate_passed "
        "FROM published.city_gate"
    ).fetchall()
    assert row == [("Ahmedabad", 79, 0, Decimal(0), Decimal("0.4"), False)]


def test_gate_passes_in_a_fixture_where_forty_percent_are_at_range(seeded):
    a, b = family(seeded, "fa"), family(seeded, "fb")
    bt = batch(seeded)
    names = seeded.execute(
        "SELECT id FROM area WHERE level='locality' ORDER BY name LIMIT 32"
    ).fetchall()
    for n, (loc,) in enumerate(names):
        listing(seeded, bt, a, loc, f"a{n}", 5000)
        listing(seeded, bt, b, loc, f"b{n}", 5400)
    publish.publish(seeded)
    assert seeded.execute("SELECT gate_passed FROM published.city_gate").fetchone() == (True,)


def test_locality_without_a_matched_project_is_unknown_not_zero(seeded, tmp_path):
    _gj(seeded, tmp_path, [prow(1, "1", "2", address="Plot 5, South Bopal, Ahmedabad")])
    publish.publish(seeded)
    row = card(seeded, "shela")
    assert row[6:8] == (None, None) and row[9] == "no_match_in_export"
    counts = seeded.execute(
        "SELECT projects_total FROM published.locality_card WHERE projects_total = 0"
    ).fetchall()
    assert counts == []


def test_two_matched_projects_count_two(seeded, tmp_path):
    _gj(
        seeded,
        tmp_path,
        [
            prow(1, "1", "2", address="Plot 5, Shela, Ahmedabad"),
            prow(2, "1", "2", address="Near Shela lake, Ahmedabad", completion_date="31/12/2029"),
        ],
    )
    publish.publish(seeded)
    row = card(seeded, "shela")
    assert (row[6], row[7], row[9]) == (2, 1, "matched")


def test_district_without_export_rows_is_no_records_in_export(seeded):
    publish.publish(seeded)
    assert card(seeded)[9] == "no_records_in_export"
    assert card(seeded)[6:8] == (None, None)


def test_admin_qa_counts_unmatched_ambiguous_and_no_address(seeded, tmp_path):
    _gj(
        seeded,
        tmp_path,
        [
            prow(1, "1", "2", address="Plot 5, Shela, Ahmedabad"),
            prow(2, "1", "2", address="Between Bopal and Shela"),
            prow(3, "1", "2", address="Nowhere in particular"),
            prow(4, "1", "2", address=""),
            prow(5, "1", "2", address="   "),
        ],
    )
    publish.publish(seeded)
    row = seeded.execute(
        "SELECT projects_in_district, matched, unmatched_address, ambiguous_address, no_address "
        "FROM city_address_qa"
    ).fetchall()
    assert row == [(5, 1, 1, 1, 2)]


def test_public_role_cannot_read_the_admin_qa(public_login_dsn):
    import psycopg

    with (
        psycopg.connect(public_login_dsn, autocommit=True) as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        conn.execute("SELECT 1 FROM city_address_qa")


def test_cards_are_per_type_and_basis_and_never_mixed(seeded):
    bopal = area_id(seeded, "Bopal")
    a, b = family(seeded, "fa"), family(seeded, "fb")
    bt = batch(seeded)
    listing(seeded, bt, a, bopal, "a1", 5000)
    listing(seeded, bt, b, bopal, "b1", 5400, basis="built_up")  # other basis: not a 2nd family
    listing(seeded, bt, b, bopal, "b2", 2000, ptype="Plot")  # other type: not a 2nd family
    listing(seeded, bt, a, bopal, "a3", 5100, basis="unknown")  # unknown basis: never counted
    publish.publish(seeded)
    fam = lambda *k: seeded.execute(
        "SELECT tier, families_used FROM published.locality_card WHERE slug='bopal' AND ptype=%s AND area_basis=%s",
        k,
    ).fetchone()
    assert fam("flat", "carpet") == ("range", 1)  # only fa's flat/carpet price
    assert fam("flat", "built_up") == (
        "range",
        1,
    )  # only fb's built-up price: not pooled with carpet
    assert fam("plot", "carpet") == ("range", 1)  # fb's plot: another type, its own card
    assert fam("flat", "unknown") == ("range", 1)  # fa's unlabelled price: its own wider bucket
    assert fam("house", "carpet") == ("coming_soon", 0)


def test_a_range_card_states_its_type_and_basis(seeded):
    two_families(seeded, area_id(seeded, "Bopal"))
    publish.publish(seeded)
    assert card(seeded, "bopal", "flat", "carpet")[0] == "range"
    assert card(seeded, "bopal", "house", "carpet")[0] == "coming_soon"


def _flags(conn):
    return conn.execute(
        "SELECT tier, low, high, figure, families_used FROM published.locality_card "
        "WHERE slug='bopal' AND ptype='flat' AND area_basis='carpet'"
    ).fetchone()


def test_suppression_hides_numbers_until_publish_recomputes(seeded):
    a, _b = two_families(seeded, area_id(seeded, "Bopal"))
    publish.publish(seeded)
    assert _flags(seeded)[0] == "range"
    publish.suppress_for_source(seeded, a)
    assert _flags(seeded) == ("updating", None, None, None, 0)
    publish.publish(seeded)
    assert _flags(seeded)[0] == "range"  # a successful refresh clears it


def test_suppressing_a_source_leaves_other_localities_alone(seeded):
    a, _b = two_families(seeded, area_id(seeded, "Bopal"))
    shela = area_id(seeded, "Shela")
    listing(seeded, batch(seeded), family(seeded, "fz"), shela, "z1", 4000)
    listing(seeded, batch(seeded), family(seeded, "fy"), shela, "z2", 4200)
    publish.publish(seeded)
    publish.suppress_for_source(seeded, a)
    assert card(seeded, "shela")[0] == "range"
    assert card(seeded, "bopal")[0] == "updating"


def test_suppressed_gate_never_reads_as_passed(seeded):
    publish.publish(seeded)
    seeded.execute("UPDATE city_gate_calc SET gate_passed=true")
    publish.suppress_areas(seeded, [area_id(seeded, "Bopal")])
    assert seeded.execute("SELECT gate_passed, updating FROM published.city_gate").fetchone() == (
        False,
        True,
    )


def test_price_date_comes_only_from_the_families_in_the_range(seeded):
    bopal = area_id(seeded, "Bopal")
    bt = batch(seeded)
    for fam, price, day in (("fa", 5000, 1), ("fb", 5100, 5), ("fc", 5200, 8)):
        listing(seeded, bt, family(seeded, fam), bopal, fam, price, as_of=date(2026, 10, day))
    listing(
        seeded, bt, family(seeded, "fz"), bopal, "fz", 9000, as_of=date(2026, 11, 20)
    )  # outlier
    publish.publish(seeded)
    row = card(seeded)
    assert row[0] == "range"
    assert row[4] == date(2026, 10, 8)  # not the outlier's 20 Nov
    updated = seeded.execute("SELECT data_updated FROM page_state WHERE path=%s", (BOPAL,))
    assert updated.fetchone() == (date(2026, 10, 8),)


def test_a_coming_soon_card_shows_no_price_date(seeded):
    publish.publish(seeded)  # no observation at all
    row = card(seeded)
    assert row[0] == "coming_soon" and row[4] is None and row[5] is None


def test_one_price_gives_a_dated_indicative_range(seeded):
    listing(seeded, batch(seeded), family(seeded, "fa"), area_id(seeded, "Bopal"), "k", 5000)
    publish.publish(seeded)
    row = card(seeded)
    assert row[0] == "range" and row[1] < 5000 < row[2] and row[3] is None and row[4] is not None


def _supply(conn, name):
    row = conn.execute(
        "SELECT s.projects_total, s.projects_future_completion FROM locality_supply_calc s "
        "JOIN area a ON a.id = s.area_id WHERE a.name = %s",
        (name,),
    ).fetchone()
    return row


def test_gift_city_projects_come_from_gandhinagar_district_and_leave_ahmedabad(seeded, tmp_path):
    locality.seed_gazetteer(seeded, SEEDS / "gazetteer" / "gift_city.yaml", city="GIFT City")
    _gj(
        seeded,
        tmp_path,
        [
            prow(
                1,
                "1",
                "2",
                district="Gandhinagar",
                address="Block 15, GIFT SEZ, GIFT CITY Gandhinagar",
            ),
            prow(
                2,
                "1",
                "2",
                district="Gandhinagar",
                address="Tower 3, GIFT City, Gandhinagar",
                completion_date="31/12/2029",
            ),
            prow(3, "1", "2", district="Gandhinagar", address="Plot 9, Randesan, Gandhinagar"),
            prow(4, "1", "2", district="Ahmedabad", address="Near Bopal gam, Ahmedabad"),
            # the two real false positives on the preview (Shree Hari Gift City near Hanspura, district Ahmedabad)
            prow(
                5,
                "1",
                "2",
                district="Ahmedabad",
                address="SHREE HARI GIFT CITY, BEHIND SARDAR PARTY PLOT, S.P. RING ROAD",
            ),
            prow(
                6,
                "1",
                "2",
                district="Ahmedabad",
                address="Nr. Devnandan Sankalp City & Shree Hari Gift City, Hanspura",
            ),
            # the same development name inside Gandhinagar district must still not become official GIFT City
            prow(7, "1", "2", district="Gandhinagar", address="Shree Hari Gift City, Randesan"),
            # a bare standalone word must not match
            prow(8, "1", "2", district="Gandhinagar", address="Gift shop lane, Gandhinagar"),
        ],
    )
    publish.publish(seeded)
    assert _supply(seeded, "GIFT City SEZ-IFSC")[0] == 1
    assert _supply(seeded, "GIFT City (zone not stated)") == (1, 1)
    assert _supply(seeded, "GIFT City DTA")[0] is None  # no project names the DTA
    assert _supply(seeded, "Bopal")[0] == 1
    placed = seeded.execute(
        "SELECT a.name FROM project_locality pl JOIN area a ON a.id = pl.area_id ORDER BY a.name"
    ).fetchall()
    # only projects 1, 2 and 4 are placed: 3 names no zone, 5 and 6 are Shree Hari (Ahmedabad), 7 is Shree Hari inside Gandhinagar, 8 says only "gift"
    assert sorted(p[0] for p in placed) == sorted(
        ["Bopal", "GIFT City (zone not stated)", "GIFT City SEZ-IFSC"]
    )
    publish.publish(seeded)
    assert seeded.execute("SELECT count(*) FROM project_locality").fetchone()[0] == 3


def test_gift_city_listing_in_gandhinagar_is_placed_in_the_new_city_and_lookalikes_are_not(seeded):
    locality.seed_gazetteer(seeded, SEEDS / "gazetteer" / "gift_city.yaml", city="GIFT City")
    sez = locality.match_locality_in_address(
        seeded, "Tower 2, GIFT SEZ, Gandhinagar", "Gandhinagar"
    )
    named = seeded.execute("SELECT name FROM area WHERE id=%s", (sez,)).fetchone()[0]
    assert named == "GIFT City SEZ-IFSC"
    bare = locality.match_locality_in_address(
        seeded, "Plot 5, Gift City, Gandhinagar", "Gandhinagar"
    )
    assert (
        seeded.execute("SELECT name FROM area WHERE id=%s", (bare,)).fetchone()[0]
        == "GIFT City (zone not stated)"
    )
    assert locality.match_locality(seeded, "Gift City", "Gandhinagar") == bare
    assert (
        locality.match_locality_in_address(seeded, "Shree Hari Gift City, Randesan", "Gandhinagar")
        is None
    )
    assert (
        locality.match_locality_in_address(seeded, "Gift shop, Gandhinagar", "Gandhinagar") is None
    )


def test_migration_0042_unplaces_old_ahmedabad_gift_city_and_is_reversible(seeded):
    sql = (
        Path(__file__).parents[1] / "migrations" / "0042_retire_ahmedabad_gift_city_aliases.sql"
    ).read_text()
    city = seeded.execute("SELECT id FROM area WHERE level='city' AND name='Ahmedabad'").fetchone()[
        0
    ]
    old = locality._area(seeded, "locality", "GIFT City", city)
    seeded.execute(
        "INSERT INTO locality_alias(city_area_id, alias_spaced, alias_norm, area_id) VALUES (%s,'gift city','giftcity',%s)",
        (city, old),
    )
    seeded.execute(sql)
    assert (
        seeded.execute("SELECT count(*) FROM locality_alias WHERE area_id=%s", (old,)).fetchone()[0]
        == 0
    )
    assert (
        seeded.execute(
            "SELECT count(*) FROM retired_gift_city_backup WHERE kind='alias' AND area_id=%s",
            (old,),
        ).fetchone()[0]
        == 1
    )
    assert seeded.execute("SELECT count(*) FROM area WHERE id=%s", (old,)).fetchone()[0] == 1
    seeded.execute(sql)  # re-running changes nothing further
    assert seeded.execute("SELECT count(*) FROM retired_gift_city_backup").fetchone()[0] == 1


def test_retired_old_gift_city_locality_leaves_ahmedabad_and_every_list(seeded):
    city = seeded.execute("SELECT id FROM area WHERE level='city' AND name='Ahmedabad'").fetchone()[
        0
    ]
    old = locality._area(seeded, "locality", "GIFT City", city)
    publish.publish(seeded)
    sql = (
        Path(__file__).parents[1] / "migrations" / "0042_retire_ahmedabad_gift_city_aliases.sql"
    ).read_text()
    seeded.execute(sql)
    assert (
        seeded.execute(
            "SELECT moved_to_path FROM retired_locality WHERE area_id=%s", (old,)
        ).fetchone()[0]
        == "/gujarat/gift-city"
    )
    publish.publish(seeded)
    assert (
        seeded.execute(
            "SELECT count(*) FROM locality_card_calc WHERE area_id=%s", (old,)
        ).fetchone()[0]
        == 0
    )
    assert (
        seeded.execute(
            "SELECT count(*) FROM locality_supply_calc WHERE area_id=%s", (old,)
        ).fetchone()[0]
        == 0
    )
    gate = seeded.execute(
        "SELECT localities_known FROM published.city_gate WHERE city='Ahmedabad'"
    ).fetchone()[0]
    assert gate == 79
    assert (
        seeded.execute(
            "SELECT count(*) FROM published.locality_card WHERE city='Ahmedabad' AND name='GIFT City'"
        ).fetchone()[0]
        == 0
    )


def test_gift_city_roads_and_pointers_are_not_inside_gift_city_and_dta_wording_is_understood(
    seeded,
):
    locality.seed_gazetteer(seeded, SEEDS / "gazetteer" / "gift_city.yaml", city="GIFT City")

    def where(address):
        got = locality.match_locality_in_address(seeded, address, "Gandhinagar")
        return (
            None
            if got is None
            else seeded.execute("SELECT name FROM area WHERE id=%s", (got,)).fetchone()[0]
        )

    for road in (
        "F.P.95, T.P.no.5 (GUDA), GIFT CITY ROAD, RANDESAN",
        "Spacelink, Opp. GNLU College, PDPU Gift City Road, Koba",
        "Aurelia, GIFT CITY-PDPU Road, Nr. GNLU Koba",
        "Shivansh Skytrack, Airport to Gift City Road, Karai",
        "The Palace, Nr. GIFT CITY, PDPU Road Koba",
    ):
        assert where(road) is None, road
    assert (
        where("Regalia, Plot No. 56C, Behind GIFT Tower-2, DTA Zone, GIFT City, Gandhinagar")
        == "GIFT City DTA"
    )
    assert (
        where("Block 35, Zone-3 in the Non-SEZ Area of GIFT City, Gandhinagar") == "GIFT City DTA"
    )
    assert where("Block No.41G, Zone-04, Road 4A, GIFT City") == "GIFT City (zone not stated)"
    assert where("Plot 26D, GIFT SEZ, GIFT City") == "GIFT City SEZ-IFSC"


def test_unit_lines_changing_mark_only_their_area_page_changed(seeded, tmp_path):
    from tests.test_unit_supply import line, load

    _gj(seeded, tmp_path, [prow(1, "1", "2", address="Plot 5, South Bopal, Ahmedabad")])
    load(
        seeded,
        "gujrera_projects_gujarat_2026-11-26.csv",
        [{"prj_reg_id": "1", "rera_no": "PR/GJ/1"}],
    )
    load(seeded, "gujrera_units_gujarat_2026-11-26.csv", [line(1, total=40)])
    publish.publish(seeded)
    assert publish.publish(seeded).changed_pages == []  # stable when nothing moved
    load(seeded, "gujrera_units_gujarat_2026-11-27.csv", [line(1, total=44)])
    assert publish.publish(seeded).changed_pages == ["/gujarat/ahmedabad/south-bopal"]


def test_same_unit_lines_with_a_later_collection_date_mark_the_page_changed(seeded, tmp_path):
    from atlas_platform import unit_supply
    from tests.test_unit_supply import line, load

    _gj(seeded, tmp_path, [prow(1, "1", "2", address="Plot 5, South Bopal, Ahmedabad")])
    load(
        seeded,
        "gujrera_projects_gujarat_2026-11-26.csv",
        [{"prj_reg_id": "1", "rera_no": "PR/GJ/1"}],
    )
    load(seeded, "gujrera_units_gujarat_2026-11-26.csv", [line(1, total=40)])
    publish.publish(seeded)
    bid = load(seeded, "gujrera_units_gujarat_2026-12-03.csv", [line(1, total=40)])
    seeded.execute(
        "UPDATE raw.file_batch SET collection_finished='2026-12-03T10:00:00+00:00' WHERE id=%s",
        (bid,),
    )
    unit_supply.refresh(seeded)
    assert publish.publish(seeded).changed_pages == ["/gujarat/ahmedabad/south-bopal"]
    got = seeded.execute(
        "SELECT data_updated FROM page_state WHERE path='/gujarat/ahmedabad/south-bopal'"
    ).fetchone()
    assert got == (date(2026, 12, 3),)


def test_units_only_change_advances_the_cards_changed_date_not_its_source_date(seeded, tmp_path):
    from fastapi.testclient import TestClient

    from atlas_platform.api.app import create_app
    from tests.test_unit_supply import line, load

    _gj(seeded, tmp_path, [prow(1, "1", "2", address="Plot 5, South Bopal, Ahmedabad")])
    load(
        seeded,
        "gujrera_projects_gujarat_2026-11-26.csv",
        [{"prj_reg_id": "1", "rera_no": "PR/GJ/1"}],
    )
    load(seeded, "gujrera_units_gujarat_2026-11-26.csv", [line(1, total=40)])
    publish.publish(seeded)
    path = "/gujarat/ahmedabad/south-bopal"
    seeded.execute("UPDATE page_state SET changed_at='2026-01-01' WHERE path=%s", (path,))
    before = seeded.execute(
        "SELECT data_updated FROM page_state WHERE path=%s", (path,)
    ).fetchone()[0]
    load(
        seeded, "gujrera_units_gujarat_2026-11-26b.csv", [line(1, total=44)]
    )  # same collection date
    assert publish.publish(seeded).changed_pages == [path]

    def factory():
        seeded.execute("SET LOCAL ROLE atlas_public")
        try:
            yield seeded
        finally:
            seeded.execute("RESET ROLE")

    body = (
        TestClient(create_app(conn_factory=factory))
        .get("/api/v1/cities/ahmedabad/localities")
        .json()
    )
    card = next(c for c in body["localities"] if c["slug"] == "south-bopal")
    assert (
        card["changed"] > "2026-01-02"
    )  # the sitemap's lastmod: when the page's content last changed
    assert card["updated"] == (
        before.isoformat() if before else None
    )  # the source date did not move


def test_gift_city_source_cited_project_zone_and_case_joined_addresses(seeded, tmp_path):
    # Third Eye 2026-11-27: 21281 Janaadhar Mangala is in the DTA per GIFTCL's own building list (B-DMOList.pdf row 7,
    # "Janadhar Mangla (DTA)") and the NIUA case study; its address names no zone, so a reg_no override (in the YAML,
    # source-cited) places it. 22450 "GIFT City RoadNr Dholakuva" is a road pointer (Randesan), never inside.
    locality.seed_gazetteer(seeded, SEEDS / "gazetteer" / "gift_city.yaml", city="GIFT City")
    _gj(
        seeded,
        tmp_path,
        [
            prow(
                21281,
                "1",
                "2",
                district="Gandhinagar",
                reg_no="PR/GJ/GANDHINAGAR/GANDHINAGAR/Others/MAA01206/EX1/180219",
                address="Janaadhar Mangala, Block No. 45, Shram MargGIFT City, Near IOC Petrol Pump, Near East Gate",
            ),
            prow(
                22450,
                "1",
                "2",
                district="Gandhinagar",
                reg_no="PR/GJ/GANDHINAGAR/GANDHINAGAR/Others/MAA02184/270318",
                address="Landmark Living, GIFT City RoadNr Dholakuva Cross Road, TP Scheme No. 5 at Village",
            ),
            prow(
                9,
                "1",
                "2",
                district="Gandhinagar",
                address="Tower 9, Shram MargGIFT City, Gandhinagar",
            ),
        ],
    )
    publish.publish(seeded)
    placed = dict(
        seeded.execute(
            "SELECT g.fields->>'reg_no', a.name FROM project_locality pl "
            "JOIN area a ON a.id=pl.area_id JOIN gujrera_latest g ON g.entity_id=pl.entity_id"
        ).fetchall()
    )
    jan = "PR/GJ/GANDHINAGAR/GANDHINAGAR/Others/MAA01206/EX1/180219"
    land = "PR/GJ/GANDHINAGAR/GANDHINAGAR/Others/MAA02184/270318"
    assert placed.get(jan) == "GIFT City DTA"  # source-cited override
    assert land not in placed  # outside pointer
    assert placed.get("PR/GJ/9") == "GIFT City (zone not stated)"  # no zone, no override


def test_gift_city_override_never_beats_an_explicit_zone_or_an_exclusion(seeded, tmp_path):
    # Third Eye review: the override refines only "zone not stated"; a contradiction keeps the matcher's result + review.
    locality.seed_gazetteer(seeded, SEEDS / "gazetteer" / "gift_city.yaml", city="GIFT City")
    city = seeded.execute("SELECT id FROM area WHERE level='city' AND name='GIFT City'").fetchone()[
        0
    ]
    dta = seeded.execute(
        "SELECT id FROM area WHERE parent_id=%s AND name='GIFT City DTA'", (city,)
    ).fetchone()[0]
    for reg in ("PR/GJ/71", "PR/GJ/72"):
        seeded.execute(
            "INSERT INTO project_area_override(reg_no, city_area_id, area_id, sources) VALUES (%s,%s,%s,%s)",
            (reg, city, dta, ["https://example.org/test"]),
        )
    _gj(
        seeded,
        tmp_path,
        [
            prow(
                71, "1", "2", district="Gandhinagar", address="Tower 1, GIFT City SEZ, Gandhinagar"
            ),
            prow(72, "1", "2", district="Gandhinagar", address="Plot 4, GIFT City Road, Randesan"),
        ],
    )
    publish.publish(seeded)
    placed = dict(
        seeded.execute(
            "SELECT g.fields->>'reg_no', a.name FROM project_locality pl "
            "JOIN area a ON a.id=pl.area_id JOIN gujrera_latest g ON g.entity_id=pl.entity_id"
        ).fetchall()
    )
    assert placed.get("PR/GJ/71") == "GIFT City SEZ-IFSC"  # explicit zone wins over the override
    assert "PR/GJ/72" not in placed  # an outside pointer is never placed by an override
    reviewed = {r[0] for r in seeded.execute("SELECT raw_name FROM locality_review").fetchall()}
    assert {"Tower 1, GIFT City SEZ, Gandhinagar", "Plot 4, GIFT City Road, Randesan"} <= reviewed
