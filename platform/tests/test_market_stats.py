"""Count views for the charts (migration 0047): property-type mix and BHK mix per city, groups under 5 listings hidden (test-first)."""

from atlas_platform import market
from tests.test_market_build import DIRECT, ah, build, seeded  # noqa: F401  (fixture re-export)
from tests.test_stage_listings import row


def ah3(i, price):
    return row(
        "magicbricks",
        "3 BHK Flat for Sale in Bopal",
        str(price),
        f"n{i}",
        city="ahmedabad",
        loc="Bopal",
        bhk="3",
        area="1400",
        basis="carpet",
        link=DIRECT,
    )


def test_city_type_mix_counts_only_usable_listings_and_hides_groups_under_five(seeded, tmp_path):  # noqa: F811
    rows = [ah(i, 5_000_000 + i) for i in range(6)] + [ah3(100 + i, 6_000_000) for i in range(3)]
    build(seeded, tmp_path, rows)
    mix = seeded.execute(
        "SELECT city, state, listing_type, segment, ptype, n FROM published.city_listing_mix ORDER BY ptype"
    ).fetchall()
    assert mix == [("Ahmedabad", "Gujarat", "sale", "residential", "flat", 9)]


def test_bhk_mix_hides_small_groups(seeded, tmp_path):  # noqa: F811
    rows = [ah(i, 5_000_000 + i) for i in range(6)] + [ah3(100 + i, 6_000_000) for i in range(3)]
    build(seeded, tmp_path, rows)
    bhk = seeded.execute(
        "SELECT city, listing_type, bhk, n FROM published.city_bhk_mix ORDER BY bhk"
    ).fetchall()
    assert bhk == [("Ahmedabad", "sale", "2", 6)]  # the 3-BHK group (3 listings) stays hidden


def test_public_role_reads_the_views_but_not_the_fact_table(seeded, tmp_path):  # noqa: F811
    build(seeded, tmp_path, [ah(i, 5_000_000 + i) for i in range(6)])
    seeded.execute("SET LOCAL ROLE atlas_public")
    assert seeded.execute("SELECT count(*) FROM published.city_listing_mix").fetchone()[0] == 1
    seeded.execute("SELECT count(*) FROM published.gujrera_completion_year").fetchone()
    import psycopg
    import pytest

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        seeded.execute("SELECT 1 FROM fact.listing LIMIT 1")


def test_state_stats_endpoint_serves_the_mix_as_the_public_role(seeded, tmp_path):  # noqa: F811
    from atlas_platform.api.routes import state_stats

    build(seeded, tmp_path, [ah(i, 5_000_000 + i) for i in range(6)])
    seeded.execute("SET LOCAL ROLE atlas_public")
    body = state_stats("gujarat", seeded)
    assert body["type_mix"] == [
        {
            "city": "Ahmedabad",
            "listing_type": "sale",
            "segment": "residential",
            "ptype": "flat",
            "n": 6,
        }
    ]
    assert body["min_group"] == 5 and isinstance(body["completion_years"], list)


def test_budget_lens_typical_sizes_come_per_stated_basis_from_the_typical_band(seeded, tmp_path):  # noqa: F811
    from atlas_platform.api.routes import _typical_sizes

    # 25 carpet-basis Bopal flats of 1,000 sqft at Rs 50-74 lakh -> a typical per-sqft band exists (n >= 20)
    build(seeded, tmp_path, [ah(i, 5_000_000 + i * 100_000) for i in range(25)])
    market.build_cards(seeded)
    seeded.execute("SET LOCAL ROLE atlas_public")
    sizes = _typical_sizes(seeded, "bopal", "Ahmedabad", "flat", 7_500_000)
    assert [s["area_basis"] for s in sizes] == [
        "carpet"
    ]  # never a super built-up or unknown line here
    s = sizes[0]
    assert s["n_listings"] == 25
    assert 0 < s["size_sqft"]["low"] <= s["size_sqft"]["high"]
    lo, hi = s["price_typical"]["low"], s["price_typical"]["high"]
    assert (
        s["size_sqft"]["low"] <= 7_500_000 / hi + 50
        and s["size_sqft"]["high"] >= 7_500_000 / lo - 50
    )


def test_budget_lens_typical_sizes_empty_without_a_typical_band(seeded, tmp_path):  # noqa: F811
    from atlas_platform.api.routes import _typical_sizes

    build(
        seeded, tmp_path, [ah(i, 5_000_000 + i) for i in range(6)]
    )  # n < 20: full range only, no typical band
    assert _typical_sizes(seeded, "bopal", "Ahmedabad", "flat", 7_500_000) == []


def test_state_stats_counts_published_ranges_and_typical_bands(seeded, tmp_path):  # noqa: F811
    from atlas_platform.api.routes import state_stats

    build(seeded, tmp_path, [ah(i, 5_000_000 + i * 100_000) for i in range(25)])
    market.build_cards(seeded)
    want = seeded.execute(
        "SELECT count(*), count(typical_low), count(*) FILTER (WHERE level = 'city'), "
        "count(*) FILTER (WHERE level = 'locality'), count(DISTINCT city) FILTER (WHERE level = 'city') "
        "FROM published.market_card WHERE state = 'Gujarat'"
    ).fetchone()
    seeded.execute("SET LOCAL ROLE atlas_public")
    body = state_stats("gujarat", seeded)
    assert (
        want[2] > 0 and want[3] > 0 and want[2] + want[3] == want[0]
    )  # both levels present, never conflated
    assert body["ranges"] == dict(
        zip(("total", "typical", "city", "area", "cities"), want, strict=True)
    )


def test_state_listing_totals_count_every_identity_and_the_usable_share(seeded, tmp_path):  # noqa: F811
    from atlas_platform.api.routes import state_stats

    rows = [ah(i, 5_000_000 + i) for i in range(6)] + [
        ah(50 + i, 9_900_000_000) for i in range(2)
    ]  # 2 absurd -> tier X
    build(seeded, tmp_path, rows)
    seeded.execute("SET LOCAL ROLE atlas_public")
    body = state_stats("gujarat", seeded)
    assert body["listings"] == [
        {"listing_type": "sale", "segment": "residential", "n": 8, "usable": 6}
    ]


def test_jantri_coverage_reads_the_latest_rates_file_only(seeded):  # noqa: F811
    import hashlib
    import json

    from atlas_platform.api.routes import state_stats

    def load(name, rows):
        bid = seeded.execute(
            "INSERT INTO raw.file_batch (file_name, file_sha256, bytes, rows_declared, rows_loaded, manifest, loaded_by) "
            "VALUES (%s, %s, 1, %s, %s, '{}', 't') RETURNING id",
            (name, hashlib.sha256(name.encode()).hexdigest(), len(rows), len(rows)),
        ).fetchone()[0]
        for i, r in enumerate(rows):
            seeded.execute(
                "INSERT INTO raw.row (batch_id, row_number, data) VALUES (%s, %s, %s)",
                (bid, i + 1, json.dumps(r)),
            )

    v = lambda node, d, vil: {
        "node_id": node,
        "district_name": d,
        "taluka_name": "T" + node.split(":")[2],
        "village_name": vil,
    }
    load("jantri_rates_gujarat_2026-11-25.csv", [v("v:1:1:1", "A", "x")] * 9)
    # the same village name in two talukas of district A is two villages
    load(
        "jantri_rates_gujarat_2026-11-26.csv",
        [
            v("v:1:1:1", "A", "x"),
            v("v:1:2:7", "A", "x"),
            v("v:1:1:2", "A", "y"),
            v("v:2:1:1", "B", "x"),
        ],
    )
    seeded.execute("SET LOCAL ROLE atlas_public")
    j = state_stats("gujarat", seeded)["jantri"]
    assert (j["rows"], j["villages"], j["districts"]) == (4, 4, 2)


def test_city_total_counts_listings_in_groups_the_mix_view_hides(seeded, tmp_path):  # noqa: F811
    from atlas_platform.api.routes import state_stats

    rows = [ah(i, 5_000_000 + i) for i in range(6)] + [ah3(100 + i, 6_000_000) for i in range(3)]
    rows += [
        row(
            "magicbricks",
            "Villa for Sale in Bopal",
            str(9_000_000 + i),
            f"h{i}",
            city="ahmedabad",
            loc="Bopal",
            pt="house",
            link=DIRECT,
        )
        for i in range(3)
    ]  # 3 houses: a group under 5 that city_listing_mix hides
    build(seeded, tmp_path, rows)
    seeded.execute("SET LOCAL ROLE atlas_public")
    body = state_stats("gujarat", seeded)
    mix_sum = sum(m["n"] for m in body["type_mix"] if m["city"] == "Ahmedabad")
    (amd,) = [c for c in body["city_totals"] if c["city"] == "Ahmedabad"]
    assert amd["usable"] == 12 and mix_sum < amd["usable"]
