from atlas_engine.places.resolver import Alias, Link, Place
from atlas_engine.places.store import (
    load_index,
    replace_listing_places,
    save_places,
    unresolved_report,
)

PLACES = [
    Place("gj", "Gujarat", "state", None),
    Place("gj/ahmedabad", "Ahmedabad", "city", "gj"),
    Place("gj/gandhinagar", "Gandhinagar", "city", "gj"),
    Place("gj/gandhinagar/gift-city", "GIFT City", "area", "gj/gandhinagar"),
]
ALIASES = [
    Alias("gift city", "gj/gandhinagar/gift-city"),
    Alias("ahmedabad", "gj/ahmedabad"),
    Alias("gandhinagar", "gj/gandhinagar"),
]
LINKS = [Link("gj/gandhinagar/gift-city", "gj/ahmedabad", "listed_under")]


async def test_places_round_trip_through_the_database_and_saving_twice_changes_nothing(db):
    await save_places(db, PLACES, ALIASES, LINKS, origin="curated")
    await save_places(db, PLACES, ALIASES, LINKS, origin="curated")
    index = await load_index(db)
    result = index.resolve(["GIFT City"], city_hint="gj/ahmedabad")
    assert result.place_id == "gj/gandhinagar/gift-city" and result.claimed_ids == ("gj/ahmedabad",)
    assert "listed_under_expected" in result.notes
    async with db.connection() as conn:
        count = (await (await conn.execute("SELECT count(*) FROM place")).fetchone())[0]
    assert count == 4


async def test_listing_places_are_replaced_per_listing_so_a_rerun_never_duplicates(db):
    await save_places(db, PLACES, ALIASES, LINKS, origin="curated")
    rows = [
        ("gj/gandhinagar/gift-city", "canonical"),
        ("gj/gandhinagar", "ancestor"),
        ("gj/ahmedabad", "claimed"),
    ]
    for _ in range(2):
        await replace_listing_places(
            db,
            "magicbricks",
            "L1",
            rows,
            method="exact",
            score=100.0,
            raw_locality="GIFT City",
            claimed_city="ahmedabad",
        )
    async with db.connection() as conn:
        found = await (
            await conn.execute(
                "SELECT place_id, role FROM listing_place WHERE listing_key = 'L1' ORDER BY role, place_id"
            )
        ).fetchall()
    assert found == [
        ("gj/gandhinagar", "ancestor"),
        ("gj/gandhinagar/gift-city", "canonical"),
        ("gj/ahmedabad", "claimed"),
    ]


async def test_unmatched_names_are_counted_for_review_and_ranked_by_how_often_they_occur(db):
    from atlas_engine.places.store import record_unresolved

    for _ in range(3):
        await record_unresolved(db, "magicbricks", "Mystery Nagar", "gj/gandhinagar")
    await record_unresolved(db, "houssed", "Other Colony", "gj/ahmedabad")
    report = await unresolved_report(db, limit=5)
    assert (
        report[0][:3] == ("mystery nagar", "gj/gandhinagar", 3) and report[1][0] == "other colony"
    )


async def test_a_child_is_saved_after_its_parent_even_when_its_id_sorts_first(db):
    places = [
        Place("gj/aaa", "Aaa", "city", "gj/zzz"),
        Place("gj/zzz", "Zzz", "district", "gj"),
        Place("gj", "Gujarat", "state", None),
    ]
    await save_places(db, places, [], [], origin="curated")
    async with db.connection() as conn:
        found = await (await conn.execute("SELECT id, parent_id FROM place ORDER BY id")).fetchall()
    assert found == [("gj", None), ("gj/aaa", "gj/zzz"), ("gj/zzz", "gj")]


async def test_a_failed_rebuild_leaves_the_previous_registry_untouched(db):
    import pytest

    from atlas_engine.places.store import rebuild_places

    await save_places(db, PLACES, ALIASES, LINKS, origin="curated")
    good = {
        "places": [Place("gj", "Gujarat", "state", None)],
        "aliases": [],
        "links": [],
        "origin": "curated",
        "verified": True,
    }
    broken = {
        "places": [Place("gj/x", "X", "city", "gj/missing")],
        "aliases": [],
        "links": [],
        "origin": "discovered",
        "verified": False,
    }
    with pytest.raises(Exception):  # noqa: B017 - a foreign-key violation from the driver
        await rebuild_places(db, [good, broken])
    async with db.connection() as conn:
        count = (await (await conn.execute("SELECT count(*) FROM place")).fetchone())[0]
    assert count == 4  # the TRUNCATE rolled back with the failed inserts


async def test_a_successful_rebuild_replaces_everything_in_one_step(db):
    from atlas_engine.places.store import rebuild_places

    await save_places(db, PLACES, ALIASES, LINKS, origin="curated")
    await rebuild_places(
        db,
        [
            {
                "places": [Place("gj", "Gujarat", "state", None)],
                "aliases": [],
                "links": [],
                "origin": "curated",
                "verified": True,
            }
        ],
    )
    async with db.connection() as conn:
        found = await (await conn.execute("SELECT id FROM place")).fetchall()
    assert found == [("gj",)]


async def test_a_discovered_place_never_overwrites_a_verified_curated_one(db):
    curated = [
        Place("gj", "Gujarat", "state", None),
        Place("gj/gandhinagar", "Gandhinagar", "city", "gj"),
        Place("gj/ahmedabad", "Ahmedabad", "city", "gj"),
        Place("gj/gandhinagar/sargasan", "Sargasan", "area", "gj/gandhinagar"),
    ]
    await save_places(db, curated, [], [], origin="curated", verified=True)
    await save_places(
        db,
        [Place("gj/gandhinagar/sargasan", "SARGASAN", "area", "gj/ahmedabad")],
        [],
        [],
        origin="discovered",
        verified=False,
    )
    async with db.connection() as conn:
        row = await (
            await conn.execute(
                "SELECT name, parent_id, verified FROM place WHERE id = 'gj/gandhinagar/sargasan'"
            )
        ).fetchone()
    assert row == ("Sargasan", "gj/gandhinagar", True)
