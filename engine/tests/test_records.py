from dataclasses import replace
from datetime import UTC, datetime

import pytest

from atlas_engine.adapters.base import Record
from atlas_engine.records import RecordStore

NOW = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)


def rec(n: int, version: str = "1", sha: str = "sha1") -> Record:
    return Record(
        "s", "https://e.com/x", "listing_card", {"n": n, "title": "ગુજરાત"}, NOW, sha, version
    )


@pytest.fixture
def store(db):
    return RecordStore(db)


async def count(db) -> int:
    async with db.connection() as conn:
        return (await (await conn.execute("SELECT count(*) FROM record")).fetchone())[0]


async def test_save_stores_records_with_json_fields(store, db):
    assert await store.save([rec(1), rec(2)]) == 2
    async with db.connection() as conn:
        row = await (
            await conn.execute("SELECT fields FROM record ORDER BY ordinal LIMIT 1")
        ).fetchone()
    assert row[0] == {"n": 1, "title": "ગુજરાત"}


async def test_saving_the_same_parse_twice_is_idempotent(store, db):
    await store.save([rec(1), rec(2)])
    assert await store.save([rec(1), rec(2)]) == 0
    assert await count(db) == 2


async def test_new_adapter_version_adds_rows_for_the_same_snapshot(store, db):
    await store.save([rec(1)])
    assert await store.save([replace(rec(1), adapter_version="2")]) == 1
    assert await count(db) == 2


async def test_empty_list_is_a_noop(store):
    assert await store.save([]) == 0


async def test_identical_content_under_different_urls_yields_a_record_per_url(store, db):
    a = replace(rec(1), url="https://e.com/a")
    b = replace(rec(1), url="https://e.com/b")
    assert await store.save([a]) == 1 and await store.save([b]) == 1
    assert await count(db) == 2


async def test_contacts_in_extracted_fields_are_redacted_at_the_storage_boundary(store, db):
    record = replace(
        rec(1),
        fields={
            "title": "Call 9825012345 or mail a&#64;b.com",
            "nested": {"owner": "x@y.com", "units": [{"note": "tel:+919825012345"}]},
            "n": 7,
        },
    )
    await store.save([record])
    async with db.connection() as conn:
        stored = (await (await conn.execute("SELECT fields::text FROM record")).fetchone())[0]
    for leaked in ("9825012345", "b.com", "x@y.com"):
        assert leaked not in stored
    assert "[REDACTED:phone]" in stored and '"n": 7' in stored


@pytest.mark.asyncio
async def test_new_listing_count_only_counts_cards_not_seen_before(db):
    from datetime import UTC, datetime

    from atlas_engine.adapters.base import Record
    from atlas_engine.records import RecordStore

    now = datetime(2026, 11, 26, tzinfo=UTC)

    def card(link, title, sha):
        return Record(
            "s", f"https://x/p/{sha}", "listing_card", {"link": link, "title": title}, now, sha, "1"
        )

    store = RecordStore(db)
    await store.save([card("l1", "A", "sha1"), card("l2", "B", "sha1")])
    batch = [
        card("l1", "A", "sha2"),
        card("l2", "B-new-title", "sha2"),
        card("l3", "C", "sha2"),
        card(None, None, "sha2"),
    ]
    assert (
        await store.count_new_listings("s", batch) == 2
    )  # l2 with a changed title and l3 are new; l1 is known; the key-less card is ignored
    assert await store.count_new_listings("s", []) == 0
