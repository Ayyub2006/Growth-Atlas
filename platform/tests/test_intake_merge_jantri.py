"""Jantri: village x land-type aggregates from the v6 rates export; gated on the receipt; statutory context, never a market price."""

import pytest

from atlas_platform.intake.merge_jantri import RATES, merge_jantri

COLS = "(node_id text, landtype_text text, j1 text, j2 text, village_name text, taluka_name text, district_name text, status text, observed_at text)"
OBS = "2026-11-25T19:11:06.452542+00:00"
FLAT, PLOT = "Residential - Flat / Apartment", "Non-Agriculture Land (Open Plot)"


def stage(pg, schema, drop_id, rows, *, cls="jantri", basis="shape", status="staged"):
    pg.execute(f'CREATE SCHEMA "{schema}"')
    pg.execute(
        "INSERT INTO intake.drop (id, source, staging_schema, status) VALUES (%s, 'macpc', %s, %s)",
        (drop_id, schema, status),
    )
    pg.execute(f'CREATE TABLE "{schema}"."{RATES}" {COLS}')
    for r in rows:
        pg.execute(f'INSERT INTO "{schema}"."{RATES}" VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)', r)
    pg.execute(
        "INSERT INTO intake.receipt (drop_id, table_name, staging_table, file_sha256, bytes, rows_expected, rows_loaded, classified_as, match_basis, pii_columns, columns, status) "
        "VALUES (%s, %s, %s, 'abc', 1, %s, %s, %s, %s, '{}', '[]', 'ok')",
        (drop_id, RATES, RATES, len(rows), len(rows), cls, basis),
    )


R = [
    (
        "a",
        FLAT,
        "6300",
        "4425",
        "NIKOL - DRAFT SUBMITTED T.P.S. NO.-101",
        "ASARWA",
        "AHMADABAD",
        "ok",
        OBS,
    ),
    (
        "a",
        FLAT,
        "7500",
        "5000",
        "NIKOL - DRAFT SUBMITTED T.P.S. NO.-101",
        "ASARWA",
        "AHMADABAD",
        "ok",
        OBS,
    ),
    ("b", PLOT, "7500", "7500", "MOTERA -", "SABARMATI", "AHMADABAD", "ok", OBS),
    ("c", FLAT, "18000", "18000", "KHADIA - 1 - WALL CITY AREA", "CITY", "AHMADABAD", "ok", OBS),
    (
        "d",
        FLAT,
        "",
        "",
        "ZUNDAL",
        "GANDHINAGAR",
        "GANDHINAGAR",
        "no_data",
        OBS,
    ),  # no rate: counted in coverage, never aggregated
    (
        "e",
        FLAT,
        "0",
        "0",
        "ZUNDAL",
        "GANDHINAGAR",
        "GANDHINAGAR",
        "ok",
        OBS,
    ),  # a zero rate is not a rate
    (
        "f",
        FLAT,
        "abc",
        "1",
        "ZUNDAL",
        "GANDHINAGAR",
        "GANDHINAGAR",
        "ok",
        OBS,
    ),  # unreadable rate excluded, not an error
]


def agg(pg, drop):
    return {
        (r[0], r[1]): r
        for r in pg.execute(
            "SELECT village, land_type, survey_rows, j1_min, j1_median, j1_max, j2_median, district FROM ext_macpc.jantri_village_rate WHERE drop_id = %s",
            (drop,),
        ).fetchall()
    }


def test_village_names_lose_draft_suffixes_and_rates_aggregate_by_land_type(pg):
    stage(pg, "intake_j1", "j1", R)
    merge_jantri(pg, "intake_j1", "j1")
    a = agg(pg, "j1")
    assert set(a) == {("Nikol", FLAT), ("Motera", PLOT), ("Khadia", FLAT)}
    nikol = a[("Nikol", FLAT)]
    assert (
        nikol[2] == 2
        and (float(nikol[3]), float(nikol[4]), float(nikol[5])) == (6300.0, 6900.0, 7500.0)
        and float(nikol[6]) == 4712.5
    )
    assert nikol[7] == "Ahmadabad"  # district as the source names it, title-cased


def test_coverage_counts_rows_without_a_usable_rate(pg):
    stage(pg, "intake_j2", "j2", R)
    merge_jantri(pg, "intake_j2", "j2")
    cov = {
        r[0]: r[1:]
        for r in pg.execute(
            "SELECT district, rows_total, rows_with_rate, villages_total, villages_with_rate FROM published.jantri_village_coverage"
        ).fetchall()
    }
    assert cov["Ahmadabad"] == (4, 4, 3, 3)
    assert (
        "Gandhinagar" not in cov
    )  # no usable rate in this drop: nothing is published for it (the receipt below still records the exclusion)
    raw = pg.execute(
        "SELECT rows_total, rows_with_rate, villages_total, villages_with_rate FROM ext_macpc.jantri_coverage_district WHERE drop_id = 'j2' AND district = 'Gandhinagar'"
    ).fetchone()
    assert raw == (
        3,
        0,
        1,
        0,
    )  # three rows, none with a usable rate: Zundal is a village with no rate yet


def test_catalog_says_statutory_context_not_market_price_and_the_unit_is_unconfirmed(pg):
    stage(pg, "intake_j3", "j3", R)
    merge_jantri(pg, "intake_j3", "j3")
    caveats, geo, source = pg.execute(
        "SELECT caveats, geo_keys, source FROM published.dataset_catalog WHERE id = 'jantri_village_rate'"
    ).fetchone()
    assert "never a market price" in caveats and "states no unit" in caveats and "j1" in caveats
    assert (
        set(geo) == {"state", "district"}
        and "latest available drop per district" in source
        and "j3" in source
    )


def test_idempotent_and_status_moves_to_merged(pg):
    stage(pg, "intake_j4", "j4", R)
    first = merge_jantri(pg, "intake_j4", "j4")
    assert merge_jantri(pg, "intake_j4", "j4") == first == 3
    assert pg.execute("SELECT status FROM intake.drop WHERE id = 'j4'").fetchone()[0] == "merged"


@pytest.mark.parametrize(
    "kw,why",
    [
        ({"basis": "family"}, "not shape"),
        ({"cls": "reference"}, "not jantri"),
        ({"status": "received"}, "is received"),
    ],
)
def test_gated_on_the_recorded_receipt(pg, kw, why):
    stage(pg, "intake_j5", "j5", R, **kw)
    with pytest.raises(ValueError, match=why):
        merge_jantri(pg, "intake_j5", "j5")
    assert (
        pg.execute(
            "SELECT count(*) FROM ext_macpc.jantri_village_rate WHERE drop_id = 'j5'"
        ).fetchone()[0]
        == 0
    )


def test_a_later_delta_drop_updates_only_the_villages_it_carries_and_adds_nothing_away(pg):
    stage(pg, "intake_j6", "j6", R)
    merge_jantri(pg, "intake_j6", "j6")
    newer = [
        (
            "z",
            FLAT,
            "9000",
            "9000",
            "BOPAL",
            "DASKROI",
            "AHMADABAD",
            "ok",
            "2026-11-28T10:00:00+00:00",
        )
    ]
    stage(pg, "intake_j7", "j7", newer)
    merge_jantri(pg, "intake_j7", "j7")
    pub = {
        (r[0], r[1])
        for r in pg.execute(
            "SELECT district, village FROM published.jantri_village_rate"
        ).fetchall()
    }
    assert ("Ahmadabad", "Bopal") in pub and len(pub) > 1  # the delta adds/updates Bopal; every village it did not carry stays public
    owner = {
        r[0]: r[1]
        for r in pg.execute("SELECT village, drop_id FROM published.jantri_village_rate").fetchall()
    }
    assert owner["Bopal"] == "j7" and {v for v, d in owner.items() if v != "Bopal"} and all(
        d == "j6" for v, d in owner.items() if v != "Bopal"
    )  # only the carried village moved to the newer drop


def test_relabel_only_profiles_the_named_tables(tmp_path):
    """`relabel --only` must not re-read the whole drop: other files are not even opened."""
    from atlas_platform.intake.drop import profile_drop

    (tmp_path / "jantri_rates_gujarat_2026-11-26.csv").write_text(
        "node_id,landtype_text,j1,j2,village_name,taluka_name,district_name,status,observed_at\na,x,1,1,V,T,D,ok,2026-11-25\n"
    )
    (tmp_path / "other_table.csv").write_bytes(b"\xff\xfe not even a csv header")
    got = profile_drop(tmp_path, only={"jantri_rates_gujarat"})
    assert [t["table"] for t in got] == ["jantri_rates_gujarat"] and got[0]["rows"] == 1
    assert got[0]["classified_as"] == "jantri" and got[0]["basis"] == "shape"


def test_cli_relabel_passes_only_to_the_profile_and_profile_keeps_working():
    import subprocess
    import sys
    from pathlib import Path

    src = (Path(__file__).resolve().parents[1] / "scripts" / "atlas_intake.py").read_text()
    assert (
        src.count("only={t for t in a.only.split") == 1
    )  # exactly one call site, and it is the relabel branch
    relabel = src[src.index('if a.cmd == "relabel":') : src.index('if a.cmd == "merge":')]
    assert "only={t for t in a.only.split" in relabel
    out = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).resolve().parents[1] / "scripts" / "atlas_intake.py"),
            "relabel",
            "--help",
        ],
        capture_output=True,
        check=False,
        text=True,
        env={"PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")},
    )
    assert "--only" in out.stdout
