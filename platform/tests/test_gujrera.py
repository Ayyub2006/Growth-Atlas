import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
import yaml

from atlas_platform import blend, gujrera, series
from tests.test_guard import MAPPING as LISTING_MAPPING
from tests.test_guard import row as listing_row
from tests.test_guard import run as run_listing
from tests.test_guard import write as write_listing

FIXTURE = Path(__file__).parent / "fixtures" / "gujrera_head.csv"
SEEDS = Path(__file__).parents[1] / "seeds"
COLS = [
    "entity_id",
    "reg_no",
    "project_name",
    "project_type",
    "district",
    "dist_code",
    "taluka",
    "pin_code",
    "address",
    "description",
    "min_cost_raw",
    "max_cost_raw",
    "min_cost_norm",
    "max_cost_norm",
    "bounds_swapped",
    "min_area_raw",
    "max_area_raw",
    "start_date",
    "completion_date",
    "pdate_raw",
    "is_qe_active",
]
AS_OF = date(2026, 11, 24)


def prow(eid, lo="", hi="", district="Ahmedabad", area_lo="", area_hi="", **kw):
    base = dict.fromkeys(COLS, "")
    base.update(
        entity_id=str(eid),
        reg_no=f"PR/GJ/{eid}",
        project_name=f"Project {eid}",
        project_type="Residential/Group Housing",
        district=district,
        taluka="Ahmedabad City",
        min_cost_raw=lo,
        max_cost_raw=hi,
        # the export wrote 0 for blanks; the importer must ignore these columns entirely
        min_cost_norm="0",
        max_cost_norm="0",
        bounds_swapped="0",
        min_area_raw=area_lo,
        max_area_raw=area_hi,
        start_date="20/10/2016",
        completion_date="31/12/2019",
    )
    base.update(kw)
    return base


def write_rows(tmp_path, rows, name="g.csv"):
    path = tmp_path / name
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    return path


@pytest.fixture
def gj(pg):
    series.load_sources(pg, SEEDS / "sources.yaml")
    return pg


def fields(conn, key):
    return conn.execute(
        "SELECT o.fields FROM observation o JOIN entity e ON e.id=o.entity_id "
        "WHERE e.source_id='gujrera' AND e.source_key=%s",
        (str(key),),
    ).fetchone()[0]


def load(conn, tmp_path, rows):
    return gujrera.import_gujrera(conn, write_rows(tmp_path, rows), AS_OF)


def test_swapped_bounds_normalised_raw_kept(gj, tmp_path):
    load(gj, tmp_path, [prow(1, "10957500", "5368600")])
    f = fields(gj, 1)
    assert (f["min_cost"], f["max_cost"]) == ("5368600", "10957500")
    assert f["bounds_swapped"] is True
    assert (f["min_cost_raw"], f["max_cost_raw"]) == ("10957500", "5368600")
    assert f["price_quality"] == "ok"


def test_ordered_bounds_not_swapped(gj, tmp_path):
    load(gj, tmp_path, [prow(1, "100", "200"), prow(2, "300", "300")])
    assert fields(gj, 1)["bounds_swapped"] is False
    assert fields(gj, 2)["bounds_swapped"] is False


def test_blank_raw_is_missing_never_zero(gj, tmp_path):
    load(gj, tmp_path, [prow(1, "", "")])
    f = fields(gj, 1)
    assert f["price_quality"] == "missing"
    assert f["min_cost"] is None and f["max_cost"] is None
    assert f["min_cost_raw"] == "" and f["max_cost_raw"] == ""
    assert f["bounds_swapped"] is False  # the file's norm columns are ignored


def test_raw_zero_is_source_zero_and_keeps_raw(gj, tmp_path):
    load(gj, tmp_path, [prow(1, "0", "5000000")])
    f = fields(gj, 1)
    assert f["price_quality"] == "source_zero"
    assert f["min_cost"] is None and f["max_cost"] is None
    assert f["min_cost_raw"] == "0" and f["max_cost_raw"] == "5000000"


def test_one_blank_bound_is_missing(gj, tmp_path):
    load(gj, tmp_path, [prow(1, "", "5000000")])
    assert fields(gj, 1)["price_quality"] == "missing"


def test_priced_projects_excludes_missing_and_zero(gj, tmp_path):
    load(
        gj,
        tmp_path,
        [prow(1, "100", "200"), prow(2, "", ""), prow(3, "0", "50"), prow(4, "900", "300")],
    )
    got = {p["source_key"]: p for p in gujrera.priced_projects(gj)}
    assert set(got) == {"1", "4"}
    assert got["4"]["min_cost"] == Decimal(300) and got["4"]["max_cost"] == Decimal(900)


def test_gujrera_never_enters_the_blend(gj, tmp_path):
    load(gj, tmp_path, [prow(1, "100", "200")])
    rep = run_listing(
        gj, write_listing(tmp_path, [listing_row("S1")], "sy.csv"), "square_yards", AS_OF
    )
    assert rep.to_insert == 1
    sources = {r["source_id"] for r in blend.blend_inputs(gj)}
    assert sources == {"square_yards"}
    assert "gujrera" not in sources


def test_district_spellings_normalise_together(gj, tmp_path):
    load(
        gj,
        tmp_path,
        [
            prow(1, "1", "2", district="RAJKOT"),
            prow(2, "1", "2", district="Rajkot"),
            prow(3, "1", "2", district="Sabar\xa0Kantha"),
            prow(4, "1", "2", district="Sabarkantha"),
        ],
    )
    assert fields(gj, 1)["district_norm"] == fields(gj, 2)["district_norm"] == "rajkot"
    assert fields(gj, 3)["district_norm"] == fields(gj, 4)["district_norm"] == "sabarkantha"


def test_area_is_square_metres_inferred(gj, tmp_path):
    load(gj, tmp_path, [prow(1, "1", "2", area_lo="19.51", area_hi="2185.92")])
    f = fields(gj, 1)
    assert f["area_unit"] == "sqm_inferred"
    assert (f["min_area_raw"], f["max_area_raw"]) == ("19.51", "2185.92")
    assert Decimal(f["min_area_sqft"]) == pytest.approx(Decimal("210.0"), abs=Decimal("0.1"))
    assert Decimal(f["min_area_sqft"]) == Decimal("19.51") * Decimal("10.7639")
    assert "area_sqft" not in f  # a project total is never turned into a per-unit area


def test_blank_area_stays_none(gj, tmp_path):
    load(gj, tmp_path, [prow(1, "1", "2")])
    f = fields(gj, 1)
    assert f["min_area_sqft"] is None and f["area_unit"] == "sqm_inferred"


def test_dates_are_iso(gj, tmp_path):
    load(gj, tmp_path, [prow(1, "1", "2")])
    f = fields(gj, 1)
    assert (f["start_date"], f["completion_date"]) == ("2016-10-20", "2019-12-31")


def test_head_fixture_counts(gj):
    rep = gujrera.import_gujrera(gj, FIXTURE, AS_OF)
    with FIXTURE.open(newline="") as fh:
        rows = list(csv.DictReader(fh))
    blank = sum(1 for r in rows if r["min_cost_raw"] == "" and r["max_cost_raw"] == "")
    zero = sum(1 for r in rows if r["min_cost_raw"] == "0" or r["max_cost_raw"] == "0")
    assert blank >= 8 and zero >= 5
    assert rep.quality["missing"] == blank
    assert rep.quality["source_zero"] == zero
    assert rep.quality["ok"] == len(rows) - blank - zero
    assert rep.to_insert == len(rows)
    swapped = sum(1 for p in gujrera.priced_projects(gj, only_swapped=True))
    assert swapped == sum(1 for r in rows if r["bounds_swapped"] == "1")


def test_same_file_is_blocked_then_reobserved(gj, tmp_path):
    path = write_rows(tmp_path, [prow(1, "1", "2")])
    gujrera.import_gujrera(gj, path, AS_OF)
    again = gujrera.import_gujrera(gj, path, date(2026, 12, 1))
    assert again.blocked_reason == "same_file" and again.reobserved == 1


def test_seed_mapping_matches_code():
    doc = yaml.safe_load((SEEDS / "sources.yaml").read_text())
    seeded = next(s for s in doc["sources"] if s["id"] == "gujrera")
    assert seeded["routes"]["mapping"] == gujrera.MAPPING


def test_listing_mapping_is_untouched():
    assert LISTING_MAPPING["source_key"] == "property_id"


def test_transform_keeps_project_address_and_pin():
    from atlas_platform.gujrera import transform

    mapping = {"source_key": "entity_id", "address": "address", "pin_code": "pin_code"}
    key, f = transform(
        {"entity_id": "9", "address": "Opp. X, South Bopal, Ahmedabad", "pin_code": "380058"},
        mapping,
    )
    assert key == "9" and f["address"] == "Opp. X, South Bopal, Ahmedabad"
    assert f["pin_code"] == "380058"
