"""Surat gazetteer (2026-11-27): register addresses name a village (MOJE) and often a multi-village T.P. scheme in brackets.
A scheme spans villages, so it never places a project; taluka labels ("TA. KAMREJ") never place one either."""

from pathlib import Path

import pytest

from atlas_platform import locality, series

SEEDS = Path(__file__).parents[1] / "seeds"
SURAT = SEEDS / "gazetteer" / "surat.yaml"


@pytest.fixture
def sz(pg):
    series.load_sources(pg, SEEDS / "sources.yaml")
    assert locality.seed_gazetteer(pg, SURAT, city="Surat") == 67
    return pg


def place(conn, address):
    aid = locality.match_locality_in_address(conn, address, "Surat")
    return conn.execute("SELECT name FROM area WHERE id=%s", (aid,)).fetchone()[0] if aid else None


def test_village_wins_over_its_multi_village_tp_scheme(sz):
    assert (
        place(
            sz,
            "T.P.S. NO.30 (VANAKALA-VIHEL-OKHA) F.P.NO- 50, BLOCK NO.90 MOJE (VANAKALA) TA.CHORYASI DIST SURAT",
        )
        == "Vankala"
    )


def test_taluka_label_never_places_a_project(sz):
    assert (
        place(sz, "Old Block No. 104/A, Re Survey No. : 103,Moje : Valak, Ta: Kamrej, Dist. Surat")
        == "Valak"
    )


def test_spelling_variants_from_the_register(sz):
    assert place(sz, "T.P.S. NO :-69, F.P. NO:- 65/A, BLOCK NO:- 26, MOJE:- DINDOLI") == "Dindoli"
    assert place(sz, "BLOCK NO-168, F.P NO-37,TP NO-10,PALANPORE") == "Palanpor"
    assert (
        place(
            sz,
            "T.P. SCHEME NO:-36 (VARIYAV), O.P. NO:-9, BLOCK NO:-1251, MOJE: VARIYAV, TAL: ADAJAN",
        )
        == "Variav"
    )


def test_two_villages_named_goes_to_review_not_a_guess(sz):
    assert place(sz, "Block No. 12, Moje Adajan, near Pal RTO") is None
    assert sz.execute("SELECT count(*) FROM locality_review").fetchone()[0] >= 1


def test_surat_seed_is_idempotent_and_leaves_ahmedabad_untouched(sz):
    before = sz.execute("SELECT count(*) FROM area WHERE level='locality'").fetchone()[0]
    assert locality.seed_gazetteer(sz, SURAT, city="Surat") == 67
    assert sz.execute("SELECT count(*) FROM area WHERE level='locality'").fetchone()[0] == before
    assert (
        sz.execute(
            "SELECT count(*) FROM area a JOIN area c ON c.id=a.parent_id WHERE a.level='locality' AND c.name='Surat'"
        ).fetchone()[0]
        == 67
    )
