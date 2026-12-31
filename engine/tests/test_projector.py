from decimal import Decimal as D

import pytest
from envkit import NOW, make_source

from atlas_engine.adapters.base import Record
from atlas_engine.config import ConsentStatus
from atlas_engine.formats.project import PARSER_VERSION

FIELD_MAP = {
    "title": "title",
    "price": "price",
    "area": "area",
    "locality": "locality",
    "link": "link",
}


def src(**kw):
    return make_source(
        ConsentStatus.PENDING,
        adapter="html_listing",
        field_map=FIELD_MAP,
        gazetteer="ahmedabad",
        **kw,
    )


async def save(env, fields_list, sha="sha1", version="2", kind="listing_card"):
    records = [
        Record("s", f"https://127.0.0.1/p/{i}", kind, f, NOW, sha, version)
        for i, f in enumerate(fields_list)
    ]
    await env.records.save(records)


async def rows(
    env,
    sql="SELECT price_inr, locality_key, parser_version, needs_review FROM listing_observation ORDER BY id",
):
    async with env.db.connection() as conn:
        return await (await conn.execute(sql)).fetchall()


GOOD = {
    "title": "3 BHK in Bopal",
    "price": "₹ 85 Lakh",
    "area": "1200 sq ft",
    "locality": "Bopal",
    "link": "/p/1",
}


async def test_usable_records_become_typed_rows_and_unusable_ones_are_quarantined(env):
    await save(env, [GOOD, {"title": "call now", "link": "/p/2"}])
    summary = await env.projector.project_snapshot(src(), "sha1", "2", run_id=None)
    assert summary.cards == 2 and summary.projected == 1 and summary.unusable == 1
    assert await rows(env) == [(D(8500000), "bopal", PARSER_VERSION, False)]
    async with env.db.connection() as conn:
        q = await (
            await conn.execute("SELECT stage, error_code, ordinal FROM quarantine")
        ).fetchall()
    assert q == [("project", "unusable_record", 1)]


async def test_projecting_twice_is_idempotent(env):
    await save(env, [GOOD])
    for _ in range(3):
        await env.projector.project_snapshot(src(), "sha1", "2", run_id=None)
    assert len(await rows(env)) == 1


async def test_a_newer_parser_version_updates_the_row_but_an_older_one_never_does(env):
    await save(env, [GOOD])
    await env.projector.project_snapshot(src(), "sha1", "2", run_id=None)
    async with env.db.connection() as conn:
        await conn.execute("UPDATE listing_observation SET parser_version = 0, price_inr = 1")
    await env.projector.project_snapshot(src(), "sha1", "2", run_id=None)
    assert (await rows(env))[0][:3] == (D(8500000), "bopal", PARSER_VERSION)
    async with env.db.connection() as conn:
        await conn.execute("UPDATE listing_observation SET parser_version = 99, price_inr = 7")
    await env.projector.project_snapshot(src(), "sha1", "2", run_id=None)
    assert (await rows(env))[0][0] == D(7)


async def test_only_listing_kinds_are_projected(env):
    await save(env, [GOOD], kind="news_item")
    summary = await env.projector.project_snapshot(src(), "sha1", "2", run_id=None)
    assert summary.cards == 0 and await rows(env) == []


async def test_field_fill_counts_and_selector_winners_are_reported(env):
    await save(env, [{**GOOD, "_selector_index": {"price": 1}}, {"title": "x", "price": "10 Lakh"}])
    summary = await env.projector.project_snapshot(src(), "sha1", "2", run_id=None)
    assert (
        summary.filled["price"] == 2
        and summary.filled["title"] == 2
        and summary.filled["area"] == 1
    )
    assert summary.winners == {"price": {1: 1}}


async def test_a_missing_gazetteer_file_is_a_clear_error_not_silent_nulls(env):
    await save(env, [GOOD])
    bad = make_source(
        ConsentStatus.PENDING, adapter="html_listing", field_map=FIELD_MAP, gazetteer="nowhere"
    )
    with pytest.raises(FileNotFoundError):
        await env.projector.project_snapshot(bad, "sha1", "2", run_id=None)


async def test_no_contacts_reach_the_core_table(env):
    await save(
        env,
        [{**GOOD, "title": "Call 9825012345", "telephone": "9825012345", "note": "mail a@b.com"}],
    )
    await env.projector.project_snapshot(src(), "sha1", "2", run_id=None)
    async with env.db.connection() as conn:
        blob = (
            await (
                await conn.execute(
                    "SELECT row_to_json(listing_observation)::text FROM listing_observation"
                )
            ).fetchone()
        )[0]
    assert "9825012345" not in blob and "a@b.com" not in blob


async def test_project_all_backfills_every_stored_record_and_is_idempotent(env):
    await save(env, [GOOD, {**GOOD, "title": "2 BHK", "locality": "Shela"}], sha="sha1")
    await save(env, [{**GOOD, "title": "Plot", "locality": "Sanand"}], sha="sha2")
    first = await env.projector.project_all(src())
    second = await env.projector.project_all(src())
    assert first.projected == 3 and second.projected == 0 and second.unchanged == 3
    assert len(await rows(env)) == 3


async def test_retraction_quarantines_before_deleting_so_a_failure_loses_nothing(env, monkeypatch):
    await save(env, [GOOD])
    await env.projector.project_snapshot(src(), "sha1", "2", run_id=7)

    async def broken_add(self, **kwargs):
        raise RuntimeError("quarantine down")

    monkeypatch.setattr(type(env.quarantine), "add", broken_add)
    with pytest.raises(RuntimeError):
        await env.projector.retract_run(src(), 7)
    assert len(await rows(env)) == 1


def test_the_selector_that_matched_the_area_gives_its_basis_when_the_text_has_no_label():
    from atlas_engine.formats.project import project_listing

    source = make_source(options={"area_basis_by_index": ["carpet", "super_built_up", "built_up"]})
    fields = {
        "title": "2 BHK Flat for Sale in Bopal, Ahmedabad",
        "price": "₹68 Lac",
        "area": "850 sqft",
        "_selector_index": {"area": 1},
    }
    projection = project_listing(fields, "listing_card", source, NOW, None)
    assert projection.row["area_kind"] == "super_built_up" and projection.row["area_sqft"] == 850
    labelled = project_listing(
        {**fields, "area": "Carpet Area: 850 sqft"}, "listing_card", source, NOW, None
    )
    assert (
        labelled.row["area_kind"] == "carpet"
    )  # a label in the text always wins over the selector order


def test_a_labelled_area_basis_field_from_the_adapter_sets_the_area_kind():
    from atlas_engine.formats.project import project_listing

    fields = {
        "title": "2 BHK Flat for Sale in Vesu, Surat",
        "price": "₹ 6100000",
        "area": "569 sqft",
        "area_basis": "carpet",
    }
    assert (
        project_listing(fields, "listing_card", make_source(), NOW, None).row["area_kind"]
        == "carpet"
    )
    unlabelled = project_listing(
        {**fields, "area_basis": "unlabelled"}, "listing_card", make_source(), NOW, None
    )
    assert unlabelled.row["area_kind"] == "unknown"
