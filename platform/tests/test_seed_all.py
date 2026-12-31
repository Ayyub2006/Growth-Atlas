from pathlib import Path

from atlas_platform.seed import seed_all

SEEDS = Path(__file__).parents[1] / "seeds"


def test_seed_all_is_idempotent_and_complete(pg):
    first = seed_all(pg, SEEDS)
    second = seed_all(pg, SEEDS)
    assert first == second
    n_districts = pg.execute("SELECT count(*) FROM area WHERE level='district'").fetchone()[0]
    assert n_districts == 34
    assert pg.execute("SELECT count(*) FROM export_coverage_cfg").fetchone()[0] >= 1
    assert pg.execute("SELECT count(*) FROM area WHERE level='locality'").fetchone()[0] >= 80


def test_seed_check_reports_missing(pg):
    from atlas_platform.seed import seed_problems

    assert "no district areas" in seed_problems(pg) or seed_problems(pg) == []
    seed_all(pg, SEEDS)
    assert seed_problems(pg) == []


def test_reseed_never_overrides_operator_state(pg):
    import json

    seed_all(pg, SEEDS)
    pg.execute(
        "UPDATE source_registry SET enabled=false, independence='unverified', "
        "routes = jsonb_set(routes, '{mapping}', %s::jsonb) WHERE id='square_yards'",
        (json.dumps({"source_key": "my_id", "price": "my_price"}),),
    )
    seed_all(pg, SEEDS)
    seed_all(pg, SEEDS)
    enabled, indep, mapping = pg.execute(
        "SELECT enabled, independence, routes->'mapping' FROM source_registry "
        "WHERE id='square_yards'"
    ).fetchone()
    assert enabled is False and indep == "unverified"
    assert mapping == {"source_key": "my_id", "price": "my_price"}


def test_gift_city_is_a_city_under_gujarat_with_its_two_sourced_zones(pg):
    seed_all(pg, SEEDS)
    city = pg.execute(
        "SELECT a.id, p.name, p.level FROM area a JOIN area p ON p.id=a.parent_id "
        "WHERE a.level='city' AND a.name='GIFT City'"
    ).fetchone()
    assert city is not None and (city[1], city[2]) == ("Gujarat", "state")
    zones = pg.execute(
        "SELECT name FROM area WHERE level='locality' AND parent_id=%s ORDER BY name", (city[0],)
    ).fetchall()
    assert sorted(z[0] for z in zones) == [
        "GIFT City (zone not stated)",
        "GIFT City DTA",
        "GIFT City SEZ-IFSC",
    ]
    assert (
        pg.execute(
            "SELECT district_norm FROM city_district WHERE city_area_id=%s", (city[0],)
        ).fetchone()[0]
        == "gandhinagar"
    )
