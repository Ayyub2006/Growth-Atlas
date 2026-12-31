import json
from decimal import Decimal as D

import pytest

from atlas_platform.blend import (
    FamilyInput,
    blend,
    blend_area,
    blend_inputs,
    blend_inputs_result,
    family_span,
    reduce_family,
)
from atlas_platform.normalise import canonical_ptype


def fi(fam, value, weight="1"):
    return FamilyInput(fam, D(str(value)), D(str(weight)))


def test_outlier_fixture_gives_a_range_from_the_agreeing_families_not_9280():
    r = blend([fi("a", 4000, "0.4"), fi("b", 4200, "0.4"), fi("c", 30000, "0.2")])
    assert r.tier == "range"
    assert (r.low, r.high) == (
        D(3400),
        D(4900),
    )  # min 4000 - 15% .. max 4200 + 15%; the 30,000 family is left out
    assert r.outliers == ["c"]
    assert r.insufficient_consensus is True
    assert r.figure is None


def test_agreeing_families_give_min_minus_15_to_max_plus_15_never_a_figure():
    r = blend([fi("a", 5000), fi("b", 5100), fi("c", 5200)])
    assert r.tier == "range" and r.figure is None and r.families_used == 3
    assert (r.low, r.high) == (D(4200), D(6000))  # 5000*0.85=4250 -> 4200, 5200*1.15=5980 -> 6000


def test_two_families_range():
    r = blend([fi("a", 5400), fi("b", 6200)])
    assert r.tier == "range" and (r.low, r.high) == (D(4500), D(7200)) and r.families_used == 2


def test_even_one_price_gives_the_15_percent_window():
    r = blend([fi("a", 5400)])
    assert r.tier == "range" and r.figure is None and r.families_used == 1
    assert (r.low, r.high) == (D(4500), D(6300))
    assert r.low < D(5400) < r.high


def test_a_lone_price_of_2000_gives_roughly_1700_to_2300():
    r = blend([fi("a", 2000)])
    assert (r.low, r.high) == (D(1700), D(2300))


def test_a_non_round_price_is_covered_outward_by_the_full_15_percent():
    r = blend([fi("a", 2030)])
    assert (r.low, r.high) == (
        D(1700),
        D(2400),
    )  # 2030*0.85=1725.5 -> down to 1700; 2030*1.15=2334.5 -> UP to 2400 (never inside)
    assert r.low <= D("1725.5") and r.high >= D("2334.5")


def _listing(family, price, area=1000, ptype="flat", basis="carpet"):
    return {
        "origin_family": family,
        "price": str(price * area),
        "area_sqft": str(area),
        "ptype": ptype,
        "area_basis": basis,
    }


def test_one_family_with_many_listings_uses_its_observed_min_and_max_not_just_the_median():
    rows = [_listing("mb", p) for p in (3000, 5000, 9000)]
    r = blend_inputs_result(rows, "flat", "carpet")
    assert r.families_used == 1
    assert (r.low, r.high) == (
        D(2500),
        D(10400),
    )  # 3000*0.85=2550 -> 2500 .. 9000*1.15=10350 -> 10400; the median 5000 would give 4200..5800


def test_twenty_listings_keep_everything_even_two_extreme_values():
    vals = [D(100)] + [D(5000 + 100 * i) for i in range(18)] + [D(90000)]
    assert family_span(vals) == (
        D(100),
        D(90000),
    )  # no filter, no trim: the sanity ceiling (1,000,000/sqft) is the only guard upstream


def test_unlike_types_and_bases_are_never_pooled_when_spans_are_built():
    rows = [
        _listing("mb", 5000),
        _listing("mb", 7000),
        _listing("mb", 2000, ptype="plot"),
        _listing("mb", 9000, basis="built_up"),
    ]
    r = blend_inputs_result(rows, "flat", "carpet")
    assert (r.low, r.high) == (
        D(4200),
        D(8100),
    )  # only the two flat/carpet listings: 5000*0.85 .. 7000*1.15


def test_a_range_never_has_a_zero_or_sub_step_low_edge():
    r = blend([fi("a", 100)])  # 100*0.85 = 85 would floor to 0
    assert r.low >= D(100) and r.low < r.high


def test_a_cheap_but_real_listing_still_gets_a_range_and_a_tiny_edge_never_reaches_zero():
    plot = blend_inputs_result(
        [_listing("mb", 389, ptype="plot")], "plot", "carpet"
    )  # a real Dholka plot: about 389/sqft
    assert plot.tier == "range" and (plot.low, plot.high) == (
        D(300),
        D(500),
    )  # no low floor: it is shown
    rows = [_listing("mb", p) for p in (100, 5000, 90000)]  # the Fable repo case
    r = blend_inputs_result(rows, "flat", "carpet")
    assert r.low >= D(100) and (r.low, r.high) == (
        D(100),
        D(103500),
    )  # 85 would floor to 0: clamped to the 100 step


def test_only_non_prices_and_unit_errors_are_dropped_before_a_range():
    unit_error = _listing("mb", 27_500_000, ptype="plot")  # an acre read as a sqft
    assert (
        blend_inputs_result([unit_error], "plot", "carpet").tier == "coming_soon"
    )  # nothing usable: no price, never a range of garbage
    mixed = blend_inputs_result([unit_error, _listing("mb", 400, ptype="plot")], "plot", "carpet")
    assert mixed.tier == "range" and mixed.high < D(
        1000
    )  # the unit error did not set the high edge
    assert (
        blend_inputs_result([_listing("mb", 0, ptype="plot")], "plot", "carpet").tier
        == "coming_soon"
    )  # zero is not a price


def test_five_prices_keep_their_observed_edges():
    rows = [_listing("mb", p) for p in (1000, 2000, 3000, 4000, 5000)]
    r = blend_inputs_result(rows, "flat", "carpet")
    assert (r.low, r.high) == (
        D(800),
        D(5800),
    )  # 1000*0.85 -> 800 .. 5000*1.15 -> 5800: the true min and max, nothing trimmed
    assert family_span([D(x) for x in (1000, 2000, 3000, 4000, 5000)]) == (D(1000), D(5000))


def test_no_ratio_or_rank_exclusion_every_usable_price_counts_and_wide_spread_is_flagged():
    five = [
        _listing("mb", p) for p in (1000, 2000, 3000, 4000, 50000)
    ]  # a high price is kept, never silently dropped
    r = blend_inputs_result(five, "flat", "carpet")
    assert (r.low, r.high) == (
        D(800),
        D(57500),
    ) and r.insufficient_consensus is True  # shown as a wide range and flagged
    assert family_span([D(x) for x in (100, 5000, 5100, 5200, 5300)]) == (
        D(100),
        D(5300),
    )  # a low price is kept too
    # the real Sanand plot family (10 listings, 328..8889 per sqft): the cheap large-area plots are valid, so they stay
    sanand = [
        _listing("sy", p, ptype="plot", basis="unknown")
        for p in (328, 337, 549, 1667, 2198, 3090, 4109, 4167, 6670, 8889)
    ]
    r = blend_inputs_result(sanand, "plot", "unknown")
    assert (r.low, r.high) == (D(200), D(10300)) and r.insufficient_consensus is True


def test_twenty_or_more_listings_keep_their_observed_min_and_max_no_percentile_trim():
    vals = [D(5000 + 50 * i) for i in range(20)]  # 5000 .. 5950, no outliers
    assert family_span(vals) == (D(5000), D(5950))  # nothing trimmed at n = 20
    big = (
        [D(2700), D(3199)] + [D(6000 + 100 * i) for i in range(34)] + [D(11626), D(12315)]
    )  # 38 listings like Bopal's real family
    assert family_span(big) == (
        D(2700),
        D(12315),
    )  # the genuine edge prices stay (nothing is removed by ratio or rank)


def test_below_five_listings_nothing_is_filtered_or_trimmed():
    assert family_span([D(100), D(5000), D(90000)]) == (D(100), D(90000))
    assert family_span([D(1000), D(1100), D(50000), D(60000)]) == (D(1000), D(60000))
    r = blend_inputs_result([_listing("mb", p) for p in (100, 5000, 90000)], "flat", "carpet")
    assert (r.low, r.high) == (
        D(100),
        D(103500),
    )  # 3 listings: the true min and max (low clamped to the 100 step)


def test_no_inputs_coming_soon():
    r = blend([])
    assert r.tier == "coming_soon" and r.low is None and r.high is None


def test_two_widely_divergent_families_still_give_a_range_but_are_flagged():
    r = blend([fi("a", 5000), fi("b", 50000)])
    assert r.tier == "range" and (r.low, r.high) == (
        D(4200),
        D(57500),
    )  # the range stays visible (Nash)
    assert r.insufficient_consensus is True  # ...and the disagreement is a label only, not a gate
    assert (
        blend([fi("a", 5000), fi("b", 6500)]).insufficient_consensus is False
    )  # ordinary market spread is not flagged


def test_an_ordinary_same_locality_spread_is_not_flagged_but_an_extreme_one_is():
    bopal_like = [
        _listing("mb", p) for p in (2700, 3199, 8057, 11626, 12315)
    ]  # 4.6x: a normal wide locality
    assert blend_inputs_result(bopal_like, "flat", "carpet").insufficient_consensus is False
    extreme = [_listing("mb", p) for p in (3900, 9000, 15000, 71000)]  # 18x
    assert blend_inputs_result(extreme, "flat", "carpet").insufficient_consensus is True


def test_no_input_ever_yields_a_single_number():
    cases = [
        [fi("a", 5400)],
        [fi("a", 5000), fi("b", 5000)],
        [fi("a", 5000), fi("b", 5000), fi("c", 5000)],
        [fi("a", 800), fi("b", 800)],
        [fi("a", 4000), fi("b", 4000), fi("c", 90000), fi("d", 91000)],
    ]
    for c in cases:
        r = blend(c)
        assert r.tier == "range" and r.figure is None and r.low < r.high, c


def test_spread_sets_the_range_to_cover_every_agreeing_family():
    r = blend([fi("a", 4000), fi("b", 4600), fi("c", 5200)])
    assert r.tier == "range" and (r.low, r.high) == (D(3400), D(6000))


def test_weight_cap_keeps_a_heavy_family_from_setting_the_range():
    # one family claims 90% weight; capped so the others still count
    r = blend([fi("a", 5000, "0.9"), fi("b", 5300, "0.05"), fi("c", 5300, "0.05")])
    assert r.tier == "range"
    assert r.low <= D(5000) * D("0.85") and r.high >= D(5300) * D("1.15")


def test_rounding_deterministic_and_outward():
    a = blend([fi("a", 5011), fi("b", 5033), fi("c", 5077)])
    b = blend([fi("c", 5077), fi("a", 5011), fi("b", 5033)])
    assert a == b and a.low % 100 == 0 and a.high % 100 == 0
    assert a.low <= D(5011) * D("0.85") and a.high >= D(5077) * D(
        "1.15"
    )  # outward: never narrower than min-15%..max+15%


def test_range_bounds_rounded_outward_to_100():
    r = blend([fi("a", 5432), fi("b", 6178)])
    assert (r.low, r.high) == (D(4600), D(7200))


def test_reduce_family_is_median_per_family():
    rows = [("sy", D(4000)), ("sy", D(6000)), ("sy", D(5000)), ("mb", D(5500))]
    assert reduce_family(rows) == {"sy": D(5000), "mb": D(5500)}


# --- DB-scoped blending (Codex scale check 2026-11-25) ---


def _fields(price, ptype="Residential Apartment", basis="carpet"):
    return {"price": str(price * 1000), "area": "1000", "ptype": ptype, "area_basis": basis}


def _seed_area_prices(
    pg, area_name, families_prices, ptype="Residential Apartment", basis="carpet"
):
    city = pg.execute(
        "INSERT INTO area(level, name) VALUES ('city', %s) RETURNING id", (f"C-{area_name}",)
    ).fetchone()[0]
    loc = pg.execute(
        "INSERT INTO area(level, name, parent_id) VALUES ('locality', %s, %s) RETURNING id",
        (area_name, city),
    ).fetchone()[0]
    batch = pg.execute(
        "INSERT INTO import_ledger(outcome, date_basis, evidence_note) "
        "VALUES ('committed', 'source_observed', 'test fixture') RETURNING batch_id"
    ).fetchone()[0]
    for n, (fam, price) in enumerate(families_prices):
        sid = f"bl_{fam}"
        pg.execute(
            "INSERT INTO source_registry(id, origin_family, measure_type, allowed_area_levels) "
            "VALUES (%s, %s, 'asking_price', '{locality}') ON CONFLICT DO NOTHING",
            (sid, fam),
        )
        eid = pg.execute(
            "INSERT INTO entity(source_id, source_key, area_id) VALUES (%s, %s, %s) RETURNING id",
            (sid, f"{area_name}-{n}", loc),
        ).fetchone()[0]
        pg.execute(
            "INSERT INTO observation(entity_id, batch_id, as_of, fields, fields_hash) "
            "VALUES (%s, %s, '2026-11-24', %s, %s)",
            (eid, batch, json.dumps(_fields(price, ptype, basis)), f"h{eid}"),
        )
    return loc


def test_blend_inputs_scoped_to_area(pg):
    bopal = _seed_area_prices(pg, "BopalX", [("a", 5000), ("b", 5100), ("c", 5200)])
    _seed_area_prices(pg, "SuratX", [("a", 9000), ("b", 9100)])
    rows = blend_inputs(pg, area_id=bopal)
    assert {r["area_id"] for r in rows} == {bopal} and len(rows) == 3


def test_blend_area_ignores_other_cities(pg):
    bopal = _seed_area_prices(pg, "BopalY", [("a", 5000), ("b", 5100), ("c", 5200)])
    _seed_area_prices(pg, "SuratY", [("a", 9000), ("b", 9100), ("c", 9200)])
    r = blend_area(pg, bopal, "flat", "carpet")
    assert r.tier == "range" and r.figure is None and (r.low, r.high) == (4200, 6000)


def test_blend_area_query_uses_area_index(pg):
    bopal = _seed_area_prices(pg, "BopalZ", [("a", 5000)])
    pg.execute("SET LOCAL enable_seqscan = off")
    # plain index scans off: on a one-row table the cost tie between the primary-key scan (with the
    # area as a Filter) and the area index is decided by statistics; bitmap scans can only use the
    # area index, which is what this test is about
    pg.execute("SET LOCAL enable_indexscan = off")
    plan = "\n".join(
        r[0]
        for r in pg.execute(
            "EXPLAIN " + blend_inputs.sql,
            {"area_id": bopal},  # type: ignore[attr-defined]
        ).fetchall()
    )
    # Robust to planner choice (index vs bitmap, which area index): the area filter must be an
    # index condition on entity, never a post-scan Filter over the whole catalogue.
    assert "Seq Scan on entity" not in plan
    assert "Index Cond: (area_id =" in plan or "Index Cond: (e.area_id =" in plan, plan


def test_bank_auction_rows_excluded_from_asking_blend(pg):
    loc = _seed_area_prices(pg, "AuctionX", [("a", 5000), ("b", 5100), ("c", 5200)])
    batch = pg.execute(
        "INSERT INTO import_ledger(outcome, date_basis, evidence_note) "
        "VALUES ('committed', 'source_observed', 'test fixture') RETURNING batch_id"
    ).fetchone()[0]
    eid = pg.execute(
        "INSERT INTO entity(source_id, source_key, area_id) VALUES ('bl_a','auc1',%s) RETURNING id",
        (loc,),
    ).fetchone()[0]
    pg.execute(
        "INSERT INTO observation(entity_id, batch_id, as_of, fields, fields_hash) "
        "VALUES (%s,%s,'2026-11-24',%s,'hauc')",
        (
            eid,
            batch,
            json.dumps({"price": "900000", "area": "1000", "project": "Bank Auction Property"}),
        ),
    )
    rows = blend_inputs(pg, area_id=loc)
    assert eid not in {r["entity_id"] for r in rows} and len(rows) == 3


def test_price_role_is_typed_at_write(pg):
    loc = _seed_area_prices(pg, "RoleX", [("a", 5000)])
    batch = pg.execute(
        "INSERT INTO import_ledger(outcome, date_basis, evidence_note) "
        "VALUES ('committed', 'source_observed', 'test fixture') RETURNING batch_id"
    ).fetchone()[0]
    eid = pg.execute(
        "INSERT INTO entity(source_id, source_key, area_id) VALUES ('bl_a','role1',%s) RETURNING id",
        (loc,),
    ).fetchone()[0]
    pg.execute(
        "INSERT INTO observation(entity_id, batch_id, as_of, fields, fields_hash) "
        "VALUES (%s,%s,'2026-11-24',%s,'hrole')",
        (
            eid,
            batch,
            json.dumps({"price": "4500000", "area": "1000", "project": "Bank Auction Property"}),
        ),
    )
    role = pg.execute("SELECT price_role FROM observation WHERE entity_id=%s", (eid,)).fetchone()
    assert role == ("auction_reserve",)
    from atlas_platform.report import context_price_rows

    assert context_price_rows(pg).get("auction_reserve", 0) >= 1
    assert eid not in {r["entity_id"] for r in blend_inputs(pg, area_id=loc)}


# --- property type and area basis (Codex 2026-11-25, spec 7.2) ---


def _add(pg, loc, fam, key, price, ptype, basis, title=None):
    sid = f"bl_{fam}"
    pg.execute(
        "INSERT INTO source_registry(id, origin_family, measure_type, allowed_area_levels) "
        "VALUES (%s, %s, 'asking_price', '{locality}') ON CONFLICT DO NOTHING",
        (sid, fam),
    )
    batch = pg.execute(
        "INSERT INTO import_ledger(outcome, date_basis, evidence_note) "
        "VALUES ('committed', 'source_observed', 'test fixture') RETURNING batch_id"
    ).fetchone()[0]
    eid = pg.execute(
        "INSERT INTO entity(source_id, source_key, area_id) VALUES (%s,%s,%s) RETURNING id",
        (sid, key, loc),
    ).fetchone()[0]
    fields = _fields(price, ptype, basis)
    if title:
        fields["title"] = title
    pg.execute(
        "INSERT INTO observation(entity_id, batch_id, as_of, fields, fields_hash) "
        "VALUES (%s,%s,'2026-11-24',%s,%s)",
        (eid, batch, json.dumps(fields), f"x{eid}"),
    )


def _loc(pg, name):
    return _seed_area_prices(pg, name, [])


def test_three_agreeing_flat_carpet_families_give_a_flat_range(pg):
    loc = _loc(pg, "BasisA")
    for fam, price in (("a", 5000), ("b", 5100), ("c", 5200)):
        _add(pg, loc, fam, f"k{fam}", price, "Residential Apartment", "carpet")
    r = blend_area(pg, loc, "flat", "carpet")
    assert r.tier == "range" and r.families_used == 3
    # the same listings are not evidence for another type or another basis
    assert blend_area(pg, loc, "plot", "carpet").tier == "coming_soon"
    assert blend_area(pg, loc, "flat", "built_up").tier == "coming_soon"


def test_mixed_flat_and_plot_never_lets_plots_into_the_flat_range(pg):
    loc = _loc(pg, "BasisB")
    _add(pg, loc, "a", "f1", 5000, "Residential Apartment", "carpet")  # one flat family
    _add(pg, loc, "b", "p1", 2000, "Plot", "carpet")
    _add(pg, loc, "c", "p2", 2100, "Plot", "carpet")
    flat = blend_area(pg, loc, "flat", "carpet")
    assert flat.tier == "range" and flat.families_used == 1  # only the one flat family, indicative
    assert flat.high < D(2000) * 5  # the 2,000-ish plot prices did not leak in or out of it
    assert blend_area(pg, loc, "plot", "carpet").tier == "range"


def test_unknown_basis_is_its_own_bucket_never_pooled_with_a_known_basis(pg):
    loc = _loc(pg, "BasisC")
    for fam, price in (("a", 5000), ("b", 5100), ("c", 5200)):
        _add(pg, loc, fam, f"k{fam}", price, "Residential Apartment", "unknown")
    for basis in ("carpet", "built_up", "super_built_up"):
        assert (
            blend_area(pg, loc, "flat", basis).tier == "coming_soon"
        )  # nothing leaks into a verified basis
    u = blend_area(pg, loc, "flat", "unknown")
    assert u.tier == "range" and u.families_used == 3 and (u.low, u.high) == (D(4200), D(6000))
    with pytest.raises(ValueError):
        blend_area(pg, loc, "flat", "weird")


def test_a_known_basis_price_never_widens_or_joins_the_unknown_bucket(pg):
    loc = _loc(pg, "BasisE")
    _add(pg, loc, "a", "k1", 5000, "Residential Apartment", "carpet")
    _add(pg, loc, "b", "k2", 6000, "Residential Apartment", "unknown")
    assert blend_area(pg, loc, "flat", "carpet").families_used == 1
    assert blend_area(pg, loc, "flat", "unknown").families_used == 1


def test_unmapped_type_is_rejected_not_defaulted(pg):
    loc = _loc(pg, "BasisD")
    with pytest.raises(ValueError):
        blend_area(pg, loc, "commercial", "carpet")


def test_generic_residential_uses_the_title_and_never_guesses():
    assert canonical_ptype("Residential", "3 BHK Flat for Sale in Bopal") == "flat"
    assert canonical_ptype("Residential", "5 BHK Villa for Sale in Jahangirpura") == "house"
    assert canonical_ptype("Residential", "Flat next to a Guest House") is None  # names both
    assert canonical_ptype("Residential", "Property in Bopal") is None
    assert canonical_ptype("Residential Apartment", None) == "flat"
    assert canonical_ptype("Plot", "") == "plot"
    assert canonical_ptype("Commercial", "Shop") is None
    assert canonical_ptype(None, None) is None


def test_generic_residential_listing_with_a_flat_title_counts_as_flat(pg):
    loc = _loc(pg, "BasisE")
    for fam, price in (("a", 5000), ("b", 5100)):
        _add(pg, loc, fam, f"k{fam}", price, "Residential", "carpet", title="2 BHK Flat for Sale")
    assert blend_area(pg, loc, "flat", "carpet").tier == "range"
    assert blend_area(pg, loc, "house", "carpet").tier == "coming_soon"


def _rate_source(pg, sid, independence):
    pg.execute(
        "INSERT INTO source_registry(id, origin_family, measure_type, allowed_area_levels, "
        "independence) VALUES (%s, %s, 'asking_price', '{locality}', %s)",
        (sid, sid, independence),
    )


def _rate(pg, sid, loc, key, price):
    batch = pg.execute(
        "INSERT INTO import_ledger(outcome, date_basis, evidence_note) "
        "VALUES ('committed', 'source_observed', 'test fixture') RETURNING batch_id"
    ).fetchone()[0]
    eid = pg.execute(
        "INSERT INTO entity(source_id, source_key, area_id) VALUES (%s,%s,%s) RETURNING id",
        (sid, key, loc),
    ).fetchone()[0]
    pg.execute(
        "INSERT INTO observation(entity_id, batch_id, as_of, fields, fields_hash) "
        "VALUES (%s,%s,'2026-11-24',%s,%s)",
        (eid, batch, json.dumps(_fields(price, "Residential Apartment", "carpet")), f"i{eid}"),
    )


def test_unverified_rate_sites_pool_into_one_family(pg):
    loc = _seed_area_prices(pg, "IndepA", [])
    for n, sid in enumerate(["rate_hexa", "rate_nob", "rate_hou"]):
        _rate_source(pg, sid, "unverified")
        _rate(pg, sid, loc, f"u{n}", 5000 + n * 50)
    r = blend_area(pg, loc, "flat", "carpet")
    assert (
        r.families_used == 1 and r.tier == "range"
    )  # one family: an indicative range, never a figure


def test_dependent_source_merges_into_parent(pg):
    loc = _seed_area_prices(pg, "IndepB", [("a", 5000), ("b", 5100)])
    _rate_source(pg, "rate_copy", "dependent:a")
    _rate(pg, "rate_copy", loc, "d1", 5000)
    assert blend_area(pg, loc, "flat", "carpet").families_used == 2


def test_evidenced_sources_count_separately(pg):
    loc = _seed_area_prices(pg, "IndepC", [])
    for n, sid in enumerate(["ev1", "ev2", "ev3"]):
        _rate_source(pg, sid, "evidenced")
        _rate(pg, sid, loc, f"e{n}", 5000 + n * 50)
    r = blend_area(pg, loc, "flat", "carpet")
    assert r.families_used == 3 and r.tier == "range" and r.figure is None
