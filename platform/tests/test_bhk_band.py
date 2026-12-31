"""BHK carried into fact.listing from the identity's chosen row, and flat price bands by BHK (migration 0051)."""

from atlas_platform import market
from tests.test_market_build import COLS, ah, build, seeded  # noqa: F401  (fixture re-export)


def with_bhk(i, price, bhk, loc="Bopal"):
    r = ah(i, price, loc=loc)
    r[COLS.index("bhk")] = bhk
    return r


def test_bhk_is_kept_as_given_half_bedrooms_distinct_and_odd_values_unknown(seeded, tmp_path):  # noqa: F811
    build(
        seeded,
        tmp_path,
        [
            with_bhk(1, 5_000_000, "2"),
            with_bhk(2, 5_000_000, ""),
            with_bhk(3, 5_000_000, "2.5"),
            with_bhk(4, 9_000_000, "11"),
            with_bhk(5, 9_000_000, "two"),
        ],
    )
    got = {
        k: (float(v) if v is not None else None)
        for k, v in seeded.execute("SELECT identity_key, bhk FROM fact.listing")
    }
    # n2's column is blank, but staging reads "2 BHK" from its title: a real value, not a guess
    assert got == {
        "mb:sale:n1": 2.0,
        "mb:sale:n2": 2.0,
        "mb:sale:n3": 2.5,
        "mb:sale:n4": None,
        "mb:sale:n5": None,
    }


def test_half_bedroom_is_its_own_group_never_folded(seeded, tmp_path):  # noqa: F811
    build(
        seeded,
        tmp_path,
        [with_bhk(i, 5_000_000, "2") for i in range(5)]
        + [with_bhk(50 + i, 6_000_000, "2.5") for i in range(5)],
    )
    assert set(bands(seeded, "city")) == {"2", "2.5"}


def bands(conn, level):
    return {
        r[0]: r[1:]
        for r in conn.execute(
            "SELECT bhk, n_listings, low, high, typical_low IS NOT NULL FROM published.bhk_band "
            "WHERE level = %s AND listing_type = 'sale' AND ptype = 'flat' ORDER BY bhk",
            (level,),
        ).fetchall()
    }


def test_two_to_four_listings_limited_single_hidden(seeded, tmp_path):  # noqa: F811
    rows = [with_bhk(i, 4_000_000 + i * 10_000, "2") for i in range(25)] + [
        with_bhk(100 + i, 9_000_000, "3") for i in range(4)
    ]
    rows.append(with_bhk(200, 15_000_000, "4"))  # a single 4 BHK listing
    build(seeded, tmp_path, rows)
    market.build_cards(seeded)
    b = bands(seeded, "locality")
    assert set(b) == {
        "2",
        "3",
    }  # the lone 4 BHK listing is not published (its price would be exposed)
    assert b["2"][0] == 25 and b["2"][3] is True
    limited = dict(
        seeded.execute(
            "SELECT bhk, limited FROM published.bhk_band WHERE level = 'locality' AND listing_type = 'sale'"
        )
    )
    assert limited == {"2": False, "3": True}
    assert float(b["2"][1]) == 4_000_000 and float(b["2"][2]) == 4_240_000
    assert b["3"][0] == 4 and b["3"][3] is False  # limited: no typical band


def test_five_plus_bhk_is_one_group(seeded, tmp_path):  # noqa: F811
    build(seeded, tmp_path, [with_bhk(i, 20_000_000, str(5 + i % 3)) for i in range(6)])
    assert set(bands(seeded, "city")) == {"5+"}


def test_bands_are_public(seeded, tmp_path):  # noqa: F811
    build(seeded, tmp_path, [with_bhk(i, 5_000_000, "2") for i in range(6)])
    seeded.execute("SET LOCAL ROLE atlas_public")
    assert seeded.execute("SELECT count(*) FROM published.bhk_band").fetchone()[0] >= 1


def test_api_bhk_bands_by_city_and_area_with_limited_flag(seeded, tmp_path):  # noqa: F811
    from fastapi.testclient import TestClient

    from atlas_platform.api.app import create_app

    build(
        seeded,
        tmp_path,
        [with_bhk(i, 4_000_000 + i, "2") for i in range(6)]
        + [with_bhk(50 + i, 9_000_000, "3") for i in range(3)],
    )

    def factory():
        seeded.execute("SET LOCAL ROLE atlas_public")
        try:
            yield seeded
        finally:
            seeded.execute("RESET ROLE")

    api = TestClient(create_app(conn_factory=factory))
    area = api.get("/api/v1/bhk/locality/gujarat/ahmedabad/bopal").json()
    assert [(r["bhk"], r["n_listings"], r["limited"]) for r in area["sale"]["flat"]] == [
        ("2", 6, False),
        ("3", 3, True),
    ]
    assert area["rent"] == {} and area["as_of"]
    assert api.get("/api/v1/bhk/city/gujarat/ahmedabad").json()["sale"]["flat"][0]["bhk"] == "2"
    assert api.get("/api/v1/bhk/locality/surat/vesu").json() == {
        "level": "locality",
        "scope": "surat/vesu",
        "as_of": None,
        "sale": {},
        "rent": {},
    }


def test_same_city_name_in_two_states_stays_two_markets(seeded, tmp_path):  # noqa: F811
    from fastapi.testclient import TestClient

    from atlas_platform.api.app import create_app

    build(seeded, tmp_path, [with_bhk(i, 4_000_000 + i, "2") for i in range(6)])
    other_state = seeded.execute(
        "INSERT INTO area(level, name) VALUES ('state', 'Testland') RETURNING id"
    ).fetchone()[0]
    other_city = seeded.execute(
        "INSERT INTO area(level, name, parent_id) VALUES ('city', 'Ahmedabad', %s) RETURNING id",
        (other_state,),
    ).fetchone()[0]
    seeded.execute(
        "INSERT INTO fact.listing SELECT 'tl:' || identity_key, family, listing_type, segment, ptype, city, %s, locality_text, "
        "NULL, tier, x_reason, price_inr * 3, price_unit, area_card_sqft, area_basis, n_sightings, first_seen, last_seen, "
        "link_quality, stage_flags, rule_version, built_at, bhk FROM fact.listing",
        (other_city,),
    )

    def factory():
        seeded.execute("SET LOCAL ROLE atlas_public")
        try:
            yield seeded
        finally:
            seeded.execute("RESET ROLE")

    api = TestClient(create_app(conn_factory=factory))
    guj = api.get("/api/v1/bhk/city/gujarat/ahmedabad").json()["sale"]["flat"][0]
    tl = api.get("/api/v1/bhk/city/testland/ahmedabad").json()["sale"]["flat"][0]
    assert guj["n_listings"] == 6 and tl["n_listings"] == 6
    assert guj["high"] < 5_000_000 < tl["low"]  # never merged


def test_each_group_carries_its_own_collection_date(seeded, tmp_path):  # noqa: F811
    from fastapi.testclient import TestClient

    from atlas_platform.api.app import create_app

    two = [with_bhk(i, 4_000_000 + i, "2") for i in range(5)]
    three = [with_bhk(50 + i, 9_000_000 + i, "3") for i in range(5)]
    for r in two:
        r[COLS.index("observed_at")] = "2026-11-25T10:00:00"
    for r in three:
        r[COLS.index("observed_at")] = "2026-11-26T10:00:00"
    build(seeded, tmp_path, two + three)

    def factory():
        seeded.execute("SET LOCAL ROLE atlas_public")
        try:
            yield seeded
        finally:
            seeded.execute("RESET ROLE")

    body = (
        TestClient(create_app(conn_factory=factory))
        .get("/api/v1/bhk/city/gujarat/ahmedabad")
        .json()
    )
    dates = {r["bhk"]: r["price_as_of"] for r in body["sale"]["flat"]}
    assert dates == {"2": "2026-11-25", "3": "2026-11-26"}  # never the page-wide max
    assert body["as_of"] == "2026-11-26"  # page context only
