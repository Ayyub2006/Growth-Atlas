"""Staging layer (migration 0045): typed rows with source-specific identity, nothing dropped (test-first)."""

import json

import psycopg
import pytest

from atlas_platform import ingest, stage
from tests.conftest import API_TEST_ROLE
from tests.test_ingest_raw import _drop

COLS = (
    "source_id", "title", "price_inr", "listing_type", "segment", "property_type", "city", "locality", "bhk",
    "area_card_sqft", "area_card_basis", "area_slug_sqft", "area_slug_unit", "listing_id_native", "listing_id",
    "observed_at", "parser_version", "adapter_version", "usable", "needs_review", "raw",
)  # fmt: skip


def row(
    source,
    title,
    price,
    native="",
    city="surat",
    loc="Dindoli",
    bhk="",
    area="",
    basis="",
    lt="sale",
    seg="residential",
    link="",
    pt="flat",
):
    raw = json.dumps({"title": title, "link": link, "locality": loc, "area": f"{area} sqft"})
    return [
        source,
        title,
        price,
        lt,
        seg,
        pt,
        city,
        loc,
        bhk,
        area,
        basis,
        "",
        "",
        native,
        native,
        "2026-11-25T21:00:00",
        "4",
        "3",
        "True",
        "False",
        raw,
    ]


def land(pg, tmp_path, rows, name="listings_x_latest_2026-11-26.csv"):
    _drop(tmp_path, rows, columns=COLS, name=name)
    ingest.load_drop(pg, tmp_path, operator="t")
    return pg.execute("SELECT max(id) FROM raw.file_batch").fetchone()[0]


SY_P = "https://www.squareyards.com/surat-residential-property/nirman-laxmi-heights/313143/project"


def keys(pg, batch):
    return pg.execute(
        "SELECT identity_key, identity_method FROM stage.listing_row WHERE batch_id=%s ORDER BY row_number",
        (batch,),
    ).fetchall()


def test_magicbricks_repeats_share_one_identity_per_native_id_and_listing_type(pg, tmp_path):
    rows = [
        row("magicbricks", "2 BHK in Bopal", "5000000", "4d42aa"),
        row("magicbricks", "2 BHK in Bopal", "5100000", "4d42aa"),
        row("magicbricks", "3 BHK", "9000000", "4d42bb"),
    ]
    b = land(pg, tmp_path, rows)
    rep = stage.stage_batch(pg, b)
    k = keys(pg, b)
    assert k[0] == k[1] == ("mb:sale:4d42aa", "native") and k[2][0] == "mb:sale:4d42bb"
    assert rep["rows"] == 3 and rep["distinct_identities"] == 2


def test_squareyards_project_id_keeps_every_unit_variant_and_price_never_enters_identity(
    pg, tmp_path
):
    rows = [
        row(
            "squareyards",
            f"Nirman Laxmi Heights - 1 BHK {a} Sq. Ft. Apartment",
            str(1_700_000 + i),
            "313143",
            bhk="1",
            area=str(a),
            link=SY_P,
        )
        for i, a in enumerate([671, 719, 740, 747, 790])
    ] + [
        row(
            "squareyards",
            "Nirman Laxmi Heights - 1 BHK 671 Sq. Ft. Apartment",
            "1750000",
            "313143",
            bhk="1",
            area="671",
            link=SY_P,
        )
    ]  # same unit, new price
    b = land(pg, tmp_path, rows)
    rep = stage.stage_batch(pg, b)
    k = [x[0] for x in keys(pg, b)]
    assert len(set(k)) == 5 and k[0] == k[5] == "sy:p:313143|1|671|flat"
    assert rep["distinct_identities"] == 5 and rep["repeat_rows"] == 1


def test_squareyards_rows_without_a_native_id_use_the_project_id_in_the_link(pg, tmp_path):
    link = "https://www.squareyards.com/ahmedabad-residential-property/kala-square/5713/project"
    b = land(
        pg,
        tmp_path,
        [
            row(
                "squareyards",
                "Kala Square - 2 BHK 1215 Sq. Ft.",
                "3523000",
                "",
                bhk="2",
                area="1215",
                link=link,
                city="ahmedabad",
            )
        ],
    )
    stage.stage_batch(pg, b)
    assert keys(pg, b) == [("sy:p:5713|2|1215|flat", "link_project")]


def test_squareyards_resale_link_id_and_the_content_hash_fallback(pg, tmp_path):
    resale = (
        "https://www.squareyards.com/resale-6-bhk-15000-sq-ft-penthouse-in-shakti-nagar/10205897"
    )
    rows = [
        row("squareyards", "6+ BHK Penthouse", "", "10205897", area="15000", link=resale),
        row(
            "squareyards",
            "Unlabelled card A",
            "100",
            "",
            loc="Vesu",
            bhk="2",
            area="900",
            link="https://example.invalid/none",
        ),
        row(
            "squareyards",
            "Unlabelled card A",
            "999",
            "",
            loc="Vesu",
            bhk="2",
            area="900",
            link="https://example.invalid/none",
        ),  # price differs only
    ]
    b = land(pg, tmp_path, rows)
    rep = stage.stage_batch(pg, b)
    k = keys(pg, b)
    assert k[0] == ("sy:r:10205897", "native")
    assert k[1][1] == "content_hash" and k[1] == k[2] and k[1][0].startswith("sy:fb:")
    flags = pg.execute(
        "SELECT stage_flags FROM stage.listing_row WHERE batch_id=%s AND row_number=2", (b,)
    ).fetchone()[0]
    assert "identity_fallback" in flags and rep["identity_fallback_rows"] == 2


def test_rent_is_monthly_commercial_is_a_segment_and_nothing_is_dropped(pg, tmp_path):
    rows = [
        row(
            "magicbricks_rent",
            "2 BHK for Rent in Bopal",
            "28000",
            "r1",
            lt="rent",
            city="ahmedabad",
            loc="Bopal",
        ),
        row(
            "magicbricks_commercial",
            "Office Space for Sale Ambli",
            "9500000",
            "c1",
            lt="commercial_sale",
            seg="commercial",
            pt="office",
            city="ahmedabad",
            loc="Ambli",
        ),
        row(
            "magicbricks", "Plot in Vesu", "", "p1", pt="plot", loc="Surat"
        ),  # no price, city-level locality: kept and flagged
    ]
    b = land(pg, tmp_path, rows)
    rep = stage.stage_batch(pg, b)
    got = pg.execute(
        "SELECT listing_type, segment, price_unit, ptype_src, stage_flags FROM stage.listing_row WHERE batch_id=%s ORDER BY row_number",
        (b,),
    ).fetchall()
    assert got[0][:3] == ("rent", "residential", "per_month")
    assert got[1][:4] == ("sale", "commercial", "total", "office")
    assert "no_price" in got[2][4] and "city_level_locality" in got[2][4]
    assert (
        rep["rows"] == 3
        and pg.execute("SELECT count(*) FROM raw.row WHERE batch_id=%s", (b,)).fetchone()[0] == 3
    )


def test_staging_twice_is_a_noop_and_stage_is_admin_only(pg, tmp_path, public_login_dsn):
    b = land(pg, tmp_path, [row("magicbricks", "x", "1", "n1")])
    stage.stage_batch(pg, b)
    again = stage.stage_batch(pg, b)
    assert (
        again["rows"] == 0
        and pg.execute("SELECT count(*) FROM stage.listing_row").fetchone()[0] == 1
    )
    pg.execute(f"SET LOCAL ROLE {API_TEST_ROLE}")
    try:
        with pytest.raises(psycopg.errors.InsufficientPrivilege), pg.transaction():
            pg.execute("SELECT count(*) FROM stage.listing_row")
    finally:
        pg.execute("RESET ROLE")


def test_a_villa_and_an_apartment_of_the_same_size_in_one_project_are_two_offers(pg, tmp_path):
    link = "https://www.squareyards.com/surat-residential-property/example/4835/project"
    rows = [
        row(
            "squareyards",
            "Example - 3 BHK 2115 Sq. Ft. Villa",
            "9000000",
            "4835",
            bhk="3",
            area="2115",
            link=link,
            pt="house",
        ),
        row(
            "squareyards",
            "Example - 3 BHK 2115 Sq. Ft. Apartment",
            "8000000",
            "4835",
            bhk="3",
            area="2115",
            link=link,
            pt="flat",
        ),
    ]
    b = land(pg, tmp_path, rows)
    rep = stage.stage_batch(pg, b)
    assert len({k[0] for k in keys(pg, b)}) == 2 and rep["collisions"] == 0


def test_the_collision_audit_reports_one_identity_with_divergent_city_or_type(pg, tmp_path):
    rows = [
        row("magicbricks", "2 BHK", "5000000", "dup1", city="ahmedabad"),
        row(
            "magicbricks", "2 BHK", "5000000", "dup1", city="surat"
        ),  # same native id, different city
        row("magicbricks", "Plot", "100", "dup2", pt="plot"),
        row("magicbricks", "Flat", "100", "dup2", pt="flat"),  # same native id, different type
        row("magicbricks", "ok", "1", "ok1"),
    ]
    b = land(pg, tmp_path, rows)
    rep = stage.stage_batch(pg, b)
    assert rep["collisions"] == 2 and rep["distinct_identities"] == 3


@pytest.mark.parametrize(
    ("title", "src_type", "flagged", "title_type"),
    [
        (
            "2 BHK Flat for Sale in Savsar Plot Morbi",
            "plot",
            True,
            "flat",
        ),  # the word Plot in the locality must not decide the type
        ("1 BHK House for Sale in Kayaji plot street", "plot", True, "house"),
        (
            "4 BHK Penthouse for Sale in Vesu",
            "flat",
            False,
            "house",
        ),  # a penthouse is a flat or a house in the source: reported, not flagged
        ("Residential Plot for Sale in Vesu", "plot", False, "plot"),
        ("3 BHK Flat for Sale in Bopal", "flat", False, "flat"),
        ("Office Space for Sale Santram Mandir Road", "office", False, None),
    ],
)
def test_the_title_type_check_flags_a_conflict_without_letting_locality_words_choose(
    pg, tmp_path, title, src_type, flagged, title_type
):
    b = land(pg, tmp_path, [row("magicbricks", title, "1", "t1", pt=src_type)])
    stage.stage_batch(pg, b)
    f, tt = pg.execute(
        "SELECT stage_flags, ptype_title FROM stage.listing_row WHERE batch_id=%s", (b,)
    ).fetchone()
    assert ("ptype_title_conflict" in f) is flagged and tt == title_type
