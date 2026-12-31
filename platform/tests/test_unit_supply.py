"""Unit supply views over the latest GujRERA units/projects raw batches (migration 0049)."""

import hashlib
import json
from pathlib import Path

import pytest

from atlas_platform import series, unit_supply

SEEDS = Path(__file__).parents[1] / "seeds"


@pytest.fixture
def gj(pg):
    series.load_sources(pg, SEEDS / "sources.yaml")
    return pg


def load(conn, name, rows):
    bid = conn.execute(
        "INSERT INTO raw.file_batch (file_name, file_sha256, bytes, rows_declared, rows_loaded, manifest, loaded_by, "
        "collection_finished) VALUES (%s, %s, 1, %s, %s, '{}', 't', '2026-11-25T16:01:14+00:00') RETURNING id",
        (name, hashlib.sha256((name + str(len(rows))).encode()).hexdigest(), len(rows), len(rows)),
    ).fetchone()[0]
    for i, r in enumerate(rows):
        conn.execute(
            "INSERT INTO raw.row (batch_id, row_number, data) VALUES (%s, %s, %s)",
            (bid, i + 1, json.dumps(r)),
        )
    unit_supply.refresh(conn)
    return bid


def registry(conn, n, district="Ahmedabad", completion="2028-06-30", locality=None, start=1):
    """n registry projects PR/T/1..n; optionally all placed in one reviewed locality."""
    batch = conn.execute(
        "INSERT INTO import_ledger(source_id, outcome, date_basis, evidence_note) "
        "VALUES ('gujrera', 'committed', 'source_observed', 'test') RETURNING batch_id"
    ).fetchone()[0]
    loc = None
    if locality:
        city = conn.execute(
            "INSERT INTO area(level, name) VALUES ('city', 'UC') RETURNING id"
        ).fetchone()[0]
        loc = conn.execute(
            "INSERT INTO area(level, name, parent_id) VALUES ('locality', %s, %s) RETURNING id",
            (locality, city),
        ).fetchone()[0]
    for i in range(start, start + n):
        eid = conn.execute(
            "INSERT INTO entity(source_id, source_key) VALUES ('gujrera', %s) RETURNING id",
            (f"u{i}",),
        ).fetchone()[0]
        f = {"reg_no": f"PR/T/{i}", "district": district, "completion_date": completion}
        conn.execute(
            "INSERT INTO observation(entity_id, batch_id, as_of, fields, fields_hash) VALUES (%s,%s,'2026-11-26',%s,%s)",
            (eid, batch, json.dumps(f), f"h{eid}"),
        )
        if loc:
            conn.execute(
                "INSERT INTO project_locality(entity_id, area_id) VALUES (%s, %s)", (eid, loc)
            )
    load(
        conn,
        "gujrera_projects_gujarat_2026-11-26.csv",
        [{"prj_reg_id": str(i), "rera_no": f"PR/T/{i}"} for i in range(1, start + n)],
    )
    return loc


def line(prj, cls="residential", total=10, booked="", label="flat", raw="2 BHK", area="50"):
    return {
        "prj_reg_id": str(prj),
        "inventory_raw": raw,
        "unit_class": cls,
        "label": label,
        "bhk": "",
        "units_total": str(total),
        "units_booked": str(booked),
        "units_completed": "0",
        "carpet_area": area,
        "area_unit_src": "sqm",
        "area_basis": "carpet",
    }


def mix(conn, level="district", scope="ahmedabad"):
    return {
        r[0]: r[1:]
        for r in conn.execute(
            "SELECT unit_class, projects, units, scope_projects, low_coverage FROM published.unit_mix "
            "WHERE scope_level=%s AND scope_id=%s",
            (level, scope),
        ).fetchall()
    }


def test_exact_duplicate_line_counts_once_but_a_distinct_line_counts(gj):
    registry(gj, 6)
    load(
        gj,
        "gujrera_units_gujarat_2026-11-26.csv",
        [line(1), line(1), line(1, area="51")] + [line(i) for i in range(2, 7)],
    )
    assert mix(gj)["residential"] == (6, 10 + 10 + 50, 6, False)


def test_only_the_newest_units_batch_is_read(gj):
    registry(gj, 6)
    load(gj, "gujrera_units_gujarat_2026-11-25.csv", [line(i, total=999) for i in range(1, 7)])
    load(gj, "gujrera_units_gujarat_2026-11-26.csv", [line(i) for i in range(1, 7)])
    assert mix(gj)["residential"][1] == 60


def test_project_in_two_classes_counts_once_per_class(gj):
    registry(gj, 6)
    load(
        gj,
        "gujrera_units_gujarat_2026-11-26.csv",
        [line(1), line(1, cls="commercial", label="shop", raw="Shop", total=4)]
        + [line(i) for i in range(2, 7)],
    )
    m = mix(gj)
    assert m["residential"][:2] == (6, 60) and m["commercial"][:2] == (1, 4)


def test_small_locality_is_shown_with_low_coverage_not_hidden(gj):
    registry(gj, 3, locality="Tinyville")
    load(gj, "gujrera_units_gujarat_2026-11-26.csv", [line(i) for i in range(1, 4)])
    assert mix(gj, "locality", "uc/tinyville")["residential"] == (3, 30, 3, True)


def test_unplaced_projects_never_reach_a_locality(gj):
    registry(gj, 2)  # no project_locality rows
    load(gj, "gujrera_units_gujarat_2026-11-26.csv", [line(1), line(2)])
    assert (
        gj.execute(
            "SELECT count(*) FROM published.unit_mix WHERE scope_level='locality'"
        ).fetchone()[0]
        == 0
    )


def booking(conn):
    return conn.execute(
        "SELECT projects_valid, projects_zero, projects_over, projects_none, booked, total FROM published.unit_booking "
        "WHERE scope_level='district' AND scope_id='ahmedabad'"
    ).fetchone()


def test_booked_repeated_on_every_line_is_taken_once(gj):
    registry(gj, 1)
    load(
        gj,
        "gujrera_units_gujarat_2026-11-26.csv",
        [
            line(1, total=861, booked=550, raw="Residential"),
            line(1, cls="commercial", total=36, booked=550, raw="Shop"),
        ],
    )
    assert booking(gj) == (1, 0, 0, 0, 550, 897)


def test_booked_over_total_is_excluded_and_counted(gj):
    registry(gj, 3)
    load(
        gj,
        "gujrera_units_gujarat_2026-11-26.csv",
        [line(1, total=10, booked=4), line(2, total=10, booked=40), line(3, total=10, booked=0)],
    )
    assert booking(gj) == (2, 1, 1, 0, 4, 20)


def test_partial_or_missing_booking_is_none_not_zero(gj):
    registry(gj, 2)
    load(
        gj,
        "gujrera_units_gujarat_2026-11-26.csv",
        [line(1, booked=3), line(1, raw="3 BHK"), line(2)],
    )
    assert booking(gj) == (0, 0, 0, 2, 0, 0)


def test_due_year_is_the_declared_completion_year(gj):
    registry(gj, 2, completion="2029-03-31")
    load(gj, "gujrera_units_gujarat_2026-11-26.csv", [line(1), line(2, total=5)])
    assert gj.execute(
        "SELECT year, units, projects FROM published.unit_due_year WHERE scope_level='district' AND scope_id='ahmedabad'"
    ).fetchall() == [(2029, 15, 2)]


def test_completed_units_are_never_published(gj):
    cols = {
        r[0]
        for r in gj.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema='published' "
            "AND table_name IN ('unit_mix','unit_booking','unit_due_year','unit_coverage')"
        ).fetchall()
    }
    assert cols and not any("complet" in c for c in cols)


def test_coverage_states_both_denominators(gj):
    registry(gj, 4, locality="Placed")
    load(gj, "gujrera_units_gujarat_2026-11-26.csv", [line(1), line(2)])
    assert gj.execute(
        "SELECT projects_with_units, registry_projects, placed_projects FROM published.unit_coverage WHERE district='Ahmedabad'"
    ).fetchone() == (2, 4, 2)


def test_planning_notices_dedupe_and_keep_only_auda_links(gj):
    def n(url, s="[]"):
        return {
            "page_url": url,
            "observed_at": "2026-11-25T19:47:53+00:00",
            "file_name": url.rsplit("/", 1)[1],
            "scheme_numbers": s,
            "area_text": "[]",
            "document_date": "",
            "excerpt": "garbled",
        }

    load(
        gj,
        "context_auda_gujarat_2026-11-26.csv",
        [
            n("https://auda.org.in/a/x.pdf"),
            n("https://auda.org.in/a/x.pdf"),
            n("https://www.auda.org.in/b/y.pdf", '["138"]'),
            n("https://evil.example/z.pdf"),
        ],
    )
    rows = gj.execute("SELECT url, scheme FROM published.planning_notice ORDER BY url").fetchall()
    assert rows == [
        ("https://auda.org.in/a/x.pdf", None),
        ("https://www.auda.org.in/b/y.pdf", "138"),
    ]
    cols = {
        r[0]
        for r in gj.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema='published' AND table_name='planning_notice'"
        ).fetchall()
    }
    assert "excerpt" not in cols


def test_date_shown_is_source_collection_finish_not_our_load_time(gj):
    registry(gj, 1)
    load(gj, "gujrera_units_gujarat_2026-11-26.csv", [line(1)])
    got = gj.execute("SELECT collected_through::text FROM published.unit_mix LIMIT 1").fetchone()[0]
    assert got.startswith("2026-11-25 16:01:14")
    assert "as_of" not in {
        r[0]
        for r in gj.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema='published' AND table_name='unit_mix'"
        )
    }


def test_district_spelling_variants_are_one_district(gj):
    registry(gj, 1)
    registry(gj, 1, district="AHmedabad", start=2)
    load(gj, "gujrera_units_gujarat_2026-11-26.csv", [line(1), line(2)])
    assert gj.execute(
        "SELECT scope_id, scope_projects FROM published.unit_mix WHERE scope_level='district'"
    ).fetchall() == [("ahmedabad", 2)]


def test_model_follows_new_data_only_after_refresh(gj):
    registry(gj, 1)
    load(gj, "gujrera_units_gujarat_2026-11-26.csv", [line(1)])
    gj.execute(
        "INSERT INTO raw.row (batch_id, row_number, data) SELECT max(id), 99, %s FROM raw.file_batch "
        "WHERE file_name LIKE 'gujrera_units%%'",
        (json.dumps(line(1, total=7, raw="X")),),
    )
    assert mix(gj)["residential"][1] == 10
    unit_supply.refresh(gj)
    assert mix(gj)["residential"][1] == 17


@pytest.fixture
def api(gj):
    from fastapi.testclient import TestClient

    from atlas_platform.api.app import create_app

    def factory():
        gj.execute("SET LOCAL ROLE atlas_public")
        try:
            yield gj
        finally:
            gj.execute("RESET ROLE")

    return TestClient(create_app(conn_factory=factory))


def test_api_district_units_carry_both_denominators_and_source_date(gj, api):
    registry(gj, 6)
    load(
        gj,
        "gujrera_units_gujarat_2026-11-26.csv",
        [line(i, booked=2) for i in range(1, 6)]
        + [line(6, cls="commercial", label="shop", total=3)],
    )
    body = api.get("/api/v1/supply/units/district/ahmedabad").json()
    assert body["coverage"] == {
        "projects_with_units": 6,
        "registry_projects": 6,
        "placed_projects": 0,
    }
    assert body["collected_through"].startswith("2026-11-25T16:01:14")
    assert body["low_coverage"] is False
    assert body["mix"][0] == {"unit_class": "residential", "projects": 5, "units": 50}
    assert body["due"] == [{"year": 2028, "units": 53, "projects": 6}]
    assert (
        body["booking"]["share"] == pytest.approx(10 / 50) and body["booking"]["projects_none"] == 1
    )


def test_api_small_locality_has_counts_but_no_booked_share(gj, api):
    registry(gj, 2, locality="Tinyville")
    load(gj, "gujrera_units_gujarat_2026-11-26.csv", [line(1, booked=1), line(2, booked=1)])
    body = api.get("/api/v1/supply/units/locality/uc/tinyville").json()
    assert body["low_coverage"] is True and body["coverage"] == {"projects": 2}
    assert body["booking"]["share"] is None and body["booking"]["projects_valid"] == 2


def test_api_unknown_scope_is_unknown_not_zero(gj, api):
    body = api.get("/api/v1/supply/units/locality/surat/vesu").json()
    assert body["mix"] == [] and body["coverage"] is None and body["booking"] is None


def test_api_planning_notices_only_for_ahmedabad(gj, api):
    load(
        gj,
        "context_auda_gujarat_2026-11-26.csv",
        [
            {
                "page_url": "https://auda.org.in/a/x.pdf",
                "observed_at": "2026-11-25T19:47:53+00:00",
                "file_name": "x.pdf",
                "scheme_numbers": '["417"]',
            }
        ],
    )
    assert api.get("/api/v1/context/planning-notices?city=ahmedabad").json()["items"] == [
        {
            "source": "AUDA",
            "url": "https://auda.org.in/a/x.pdf",
            "file_name": "x.pdf",
            "scheme": "417",
            "observed_at": "2026-11-25T19:47:53Z",
        }
    ]
    assert api.get("/api/v1/context/planning-notices?city=surat").json()["items"] == []
