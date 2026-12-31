import pytest

from atlas_engine.jantri import next_district, record_children
from atlas_engine.jantri_rank import base_name, refresh_scores, score_villages


@pytest.mark.parametrize(
    ("raw", "base"),
    [
        ("SOLA - GOTA - CHANDLODIA - DRAFT SUBMITTED T.P.S. NO.-29", "SOLA"),
        ("ODHAV - DRAFT SUBMITTED T.P.S. NO.-104", "ODHAV"),
        ("MUTHIA - 2- DRAFT SUBMITTED T.P.S NO - 71", "MUTHIA"),
        ("Jagatpur", "JAGATPUR"),
        ("  NARANPURA  ", "NARANPURA"),
        ("", ""),
    ],
)
def test_base_name_strips_town_planning_suffixes(raw, base):
    assert base_name(raw) == base


def test_a_village_scores_by_how_many_project_addresses_mention_it_as_whole_words():
    addresses = [
        "Opp Navrang School, Nr Godrej Garden City, JAGATPUR",
        "Jagatpur, Ahmedabad",
        "Sola Road, near Science City",
        "Naranpura Cross Road, Ahmedabad",
        "Nr Jagatpurana gate",  # not a whole-word match
    ]
    scores = score_villages(
        {"v:12:2:1": "JAGATPUR", "v:12:2:2": "SOLA - DRAFT T.P.S. NO.-9", "v:12:2:3": "VEJALKA"},
        addresses,
    )
    assert scores == {"v:12:2:1": 2, "v:12:2:2": 1, "v:12:2:3": 0}


def test_multiword_names_match_as_phrases_and_hostile_input_never_raises():
    scores = score_villages(
        {"v:1:1:1": "SATELLITE ROAD", "v:1:1:2": "X" * 5000},
        ["Opp Satellite Road bus stop", None, "", "\x00junk"],
    )
    assert scores["v:1:1:1"] == 1 and scores["v:1:1:2"] == 0


@pytest.mark.asyncio
async def test_next_district_prefers_the_district_holding_the_most_valuable_pending_village(db):
    await record_children(db, "district", "d:1", "1", [("10", "A")])
    await record_children(db, "district", "d:2", "2", [("20", "B")])
    await record_children(db, "taluka", "t:1:10", "10", [("100", "V1")])
    await record_children(db, "taluka", "t:2:20", "20", [("200", "V2")])
    async with db.connection() as conn:
        await conn.execute("UPDATE jantri_node SET value_score = 5 WHERE node_id = 'v:1:10:100'")
        await conn.execute("UPDATE jantri_node SET value_score = 40 WHERE node_id = 'v:2:20:200'")
    assert await next_district(db) == "2"


@pytest.mark.asyncio
async def test_refresh_scores_writes_scores_from_project_addresses(db):
    await record_children(db, "district", "d:12", "12", [("101", "AMC")])
    await record_children(
        db, "taluka", "t:12:101", "101", [("10155", "ODHAV - DRAFT SUBMITTED T.P.S. NO.-104")]
    )
    async with db.connection() as conn:
        await conn.execute(
            "INSERT INTO project (prj_reg_id, source_id, address, snapshot_sha256, observed_at, parser_version, usable, confidence, projected_at) "
            "VALUES (1, 'gujrera', 'Plot 4, Odhav, Ahmedabad', 'x', now(), 1, true, 1.0, now())"
        )
    assert await refresh_scores(db) == 1
    async with db.connection() as conn:
        cur = await conn.execute(
            "SELECT value_score FROM jantri_node WHERE node_id = 'v:12:101:10155'"
        )
        assert await cur.fetchone() == (1,)


def test_a_village_only_counts_projects_of_its_own_district():
    from atlas_engine.jantri_rank import score_villages_by_district

    villages = {
        "v:12:1:1": ("NARODA", "AHMEDABAD"),
        "v:36:1:1": (
            "NARODA",
            "PANCHMAHAL",
        ),  # a rural village that shares the name of an Ahmedabad locality
        "v:11:1:1": ("ADALAJ", "GANDHINAGAR"),
        "v:12:1:2": ("ADALAJ", "AHMEDABAD"),
    }
    projects = [
        ("AHMEDABAD", "Naroda Road, Ahmedabad"),
        ("AHMEDABAD", "Opp Naroda GIDC"),
        ("GANDHINAGAR", "Adalaj, Gandhinagar"),
        (None, "Naroda Patiya"),  # unknown district: counts for every district, as before
    ]
    assert score_villages_by_district(villages, projects) == {
        "v:12:1:1": 3,
        "v:36:1:1": 1,
        "v:11:1:1": 1,
        "v:12:1:2": 0,
    }


async def test_refresh_scores_does_not_credit_a_village_with_another_districts_projects(db):
    await record_children(db, "district", "d:12", "12", [("101", "AMC")], parent_name="AHMEDABAD")
    await record_children(
        db, "district", "d:36", "36", [("301", "RURAL")], parent_name="PANCHMAHAL"
    )
    await record_children(db, "taluka", "t:12:101", "101", [("10155", "ODHAV")])
    await record_children(db, "taluka", "t:36:301", "301", [("30155", "ODHAV")])
    async with db.connection() as conn:
        await conn.execute(
            "INSERT INTO project (prj_reg_id, source_id, address, district_id, snapshot_sha256, observed_at, parser_version, usable, confidence, projected_at) "
            "VALUES (1, 'gujrera', 'Plot 4, Odhav, Ahmedabad', 'GJ-AHMEDABAD', 'x', now(), 1, true, 1.0, now())"
        )
    await refresh_scores(db)
    async with db.connection() as conn:
        cur = await conn.execute(
            "SELECT node_id, value_score FROM jantri_node WHERE level = 'village' ORDER BY node_id"
        )
        scores = dict(await cur.fetchall())
    assert scores["v:12:101:10155"] == 1 and scores["v:36:301:30155"] == 0
