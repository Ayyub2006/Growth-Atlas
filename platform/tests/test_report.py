import json

from atlas_platform.report import coverage, coverage_all


def _src(pg, fam):
    pg.execute(
        "INSERT INTO source_registry(id, origin_family, measure_type, allowed_area_levels) "
        "VALUES (%s, %s, 'asking_price', '{locality}') ON CONFLICT DO NOTHING",
        (f"rp_{fam}", fam),
    )
    return f"rp_{fam}"


def _priced(pg, batch, sid, loc, key, price, ptype="Residential Apartment", basis="carpet"):
    eid = pg.execute(
        "INSERT INTO entity(source_id, source_key, area_id) VALUES (%s,%s,%s) RETURNING id",
        (sid, key, loc),
    ).fetchone()[0]
    pg.execute(
        "INSERT INTO observation(entity_id, batch_id, as_of, fields, fields_hash) "
        "VALUES (%s,%s,'2026-11-24',%s,%s)",
        (
            eid,
            batch,
            json.dumps(
                {"price": str(price * 1000), "area": "1000", "ptype": ptype, "area_basis": basis}
            ),
            f"r{eid}",
        ),
    )


def test_coverage_tiers_and_gate(pg):
    city = pg.execute(
        "INSERT INTO area(level,name) VALUES ('city','RepCity') RETURNING id"
    ).fetchone()[0]
    bopal, shela, _empty = (
        pg.execute(
            "INSERT INTO area(level,name,parent_id) VALUES ('locality',%s,%s) RETURNING id",
            (n, city),
        ).fetchone()[0]
        for n in ("RepBopal", "RepShela", "RepEmpty")
    )
    batch = pg.execute(
        "INSERT INTO import_ledger(outcome, date_basis, evidence_note) "
        "VALUES ('committed', 'source_observed', 'test fixture') RETURNING batch_id"
    ).fetchone()[0]
    a, b = _src(pg, "fa"), _src(pg, "fb")
    _priced(pg, batch, a, bopal, "b1", 5000)
    _priced(pg, batch, b, bopal, "b2", 5400)
    _priced(pg, batch, a, shela, "s1", 6000)

    rep = coverage(pg, "RepCity", "flat", "carpet")

    assert rep.localities_known == 3
    assert rep.localities_with_data == 2
    # Codex 2026-11-25: denominator is the KNOWN locality set; no-data localities are coming_soon
    assert rep.tiers == {"range": 2, "coming_soon": 1}
    assert rep.by_locality["RepBopal"].families_used == 2
    assert (
        rep.by_locality["RepShela"].tier == "range"
        and rep.by_locality["RepShela"].families_used == 1
    )  # indicative
    assert rep.by_locality["RepEmpty"].tier == "coming_soon"
    assert abs(rep.share_range_or_better - 2 / 3) < 1e-9
    assert (
        rep.gate_passed is True
    )  # 67% >= 40%: any range counts (Nash 2026-11-25: no 2/3-family bottleneck)


def test_gujrera_never_counts_as_asking_family(pg):
    city = pg.execute(
        "INSERT INTO area(level,name) VALUES ('city','RepCity2') RETURNING id"
    ).fetchone()[0]
    loc = pg.execute(
        "INSERT INTO area(level,name,parent_id) VALUES ('locality','RepL',%s) RETURNING id",
        (city,),
    ).fetchone()[0]
    batch = pg.execute(
        "INSERT INTO import_ledger(outcome, date_basis, evidence_note) "
        "VALUES ('committed', 'source_observed', 'test fixture') RETURNING batch_id"
    ).fetchone()[0]
    pg.execute(
        "INSERT INTO source_registry(id, origin_family, measure_type, allowed_area_levels) "
        "VALUES ('rp_rera','rera','supply','{locality}') ON CONFLICT DO NOTHING"
    )
    _priced(pg, batch, "rp_rera", loc, "g1", 5000)
    rep = coverage(pg, "RepCity2", "flat", "carpet")
    assert rep.localities_with_data == 0 and rep.gate_passed is False


def test_gate_uses_known_localities_not_just_covered(pg):
    city = pg.execute(
        "INSERT INTO area(level,name) VALUES ('city','RepCity3') RETURNING id"
    ).fetchone()[0]
    ids = [
        pg.execute(
            "INSERT INTO area(level,name,parent_id) VALUES ('locality',%s,%s) RETURNING id",
            (f"L{i}", city),
        ).fetchone()[0]
        for i in range(10)
    ]
    batch = pg.execute(
        "INSERT INTO import_ledger(outcome, date_basis, evidence_note) "
        "VALUES ('committed', 'source_observed', 'test fixture') RETURNING batch_id"
    ).fetchone()[0]
    a, b = _src(pg, "ga"), _src(pg, "gb")
    _priced(pg, batch, a, ids[0], "x1", 5000)
    _priced(pg, batch, b, ids[0], "x2", 5300)
    rep = coverage(pg, "RepCity3", "flat", "carpet")
    assert rep.localities_known == 10 and rep.localities_with_data == 1
    assert rep.share_range_or_better == 0.1 and rep.gate_passed is False


def test_acquired_only_batches_never_count_as_fresh(pg):
    from datetime import date

    from atlas_platform.report import freshest_observed

    batch = pg.execute(
        "INSERT INTO import_ledger(outcome, as_of, date_basis, acquired_at) "
        "VALUES ('committed', '2026-11-24', 'acquired_only', '2026-11-24') RETURNING batch_id"
    ).fetchone()[0]
    sid = _src(pg, "fresh")
    pg.execute(
        "INSERT INTO import_ledger(outcome, as_of, source_id, date_basis, evidence_note) "
        "VALUES ('committed', '2026-10-01', %s, 'source_observed', 'test fixture')",
        (sid,),
    )
    pg.execute("UPDATE import_ledger SET source_id=%s WHERE batch_id=%s", (sid, batch))
    assert freshest_observed(pg, sid) == date(2026, 10, 1)  # not the 24 Nov file receipt


def test_coverage_runs_per_type_and_basis_and_never_mixes(pg):
    city = pg.execute(
        "INSERT INTO area(level,name) VALUES ('city','RepCity4') RETURNING id"
    ).fetchone()[0]
    loc = pg.execute(
        "INSERT INTO area(level,name,parent_id) VALUES ('locality','RepL4',%s) RETURNING id",
        (city,),
    ).fetchone()[0]
    batch = pg.execute(
        "INSERT INTO import_ledger(outcome, date_basis, evidence_note) "
        "VALUES ('committed', 'source_observed', 'test fixture') RETURNING batch_id"
    ).fetchone()[0]
    a, b = _src(pg, "ha"), _src(pg, "hb")
    _priced(pg, batch, a, loc, "m1", 5000)  # flat / carpet
    _priced(pg, batch, b, loc, "m2", 5400, ptype="Plot")  # a plot is not a second flat family
    _priced(pg, batch, b, loc, "m3", 5400, basis="unknown")
    everything = coverage_all(pg, "RepCity4")
    assert len(everything) == 12  # 3 types x (3 known bases + the unspecified-basis bucket)
    flat_carpet = everything[("flat", "carpet")]
    assert (
        flat_carpet.tiers["range"] == 1 and flat_carpet.by_locality["RepL4"].families_used == 1
    )  # not a 2nd family
    assert (
        everything[("plot", "carpet")].by_locality["RepL4"].families_used == 1
    )  # b's plot is its own card
    assert (
        everything[("flat", "built_up")].tiers["coming_soon"] == 1
    )  # the unlabelled price is in no verified basis
    unspecified = everything[("flat", "unknown")]  # ...it is visible to operators in its own bucket
    assert unspecified.tiers["range"] == 1 and unspecified.by_locality["RepL4"].families_used == 1
