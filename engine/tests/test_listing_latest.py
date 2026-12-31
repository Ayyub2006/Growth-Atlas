import json

import pytest


async def add(conn, n, version, link, title, area, observed):
    record_id = (
        await (
            await conn.execute(
                "INSERT INTO record (source_id, url, kind, fields, observed_at, snapshot_sha256, adapter_version, ordinal) "
                "VALUES ('sy', 'https://x/p', 'listing_card', '{}', %s, %s, %s, %s) RETURNING id",
                (observed, f"sha{n}", version, n),
            )
        ).fetchone()
    )[0]
    await conn.execute(
        "INSERT INTO listing_observation (record_id, source_id, url, observed_at, snapshot_sha256, title, area_sqft, raw, parser_version, projected_at) "
        "VALUES (%s, 'sy', 'https://x/p', %s, %s, %s, %s, %s, 1, now())",
        (record_id, observed, f"sha{n}", title, area, json.dumps({"link": link})),
    )


@pytest.mark.asyncio
async def test_the_same_card_seen_twice_or_in_two_adapter_versions_is_one_current_row(db):
    async with db.connection() as conn:
        await add(
            conn, 1, "1", "https://x/a", "3 BHK Flat", 1000, "2026-11-25T10:00:00Z"
        )  # old adapter version
        await add(
            conn, 2, "2", "https://x/a", "3 BHK Flat", 1000, "2026-11-25T10:00:00Z"
        )  # same card, newer version
        await add(
            conn, 3, "2", "https://x/a", "3 BHK Flat", 1000, "2026-11-26T10:00:00Z"
        )  # seen again next day
        await add(
            conn, 4, "2", "https://x/p1", "Proj - 3 BHK", 1200, "2026-11-26T10:00:00Z"
        )  # a different listing
        await add(
            conn, 5, "2", "https://x/p1", "Proj - 4 BHK", 1800, "2026-11-26T10:00:00Z"
        )  # same project link, different unit
        rows = await (
            await conn.execute(
                "SELECT title, observed_at::date::text FROM listing_latest ORDER BY title"
            )
        ).fetchall()
    assert [r[0] for r in rows] == ["3 BHK Flat", "Proj - 3 BHK", "Proj - 4 BHK"]
    assert rows[0][1] == "2026-11-26"  # the latest sighting wins


@pytest.mark.asyncio
async def test_within_one_page_snapshot_the_newest_adapter_version_wins_even_if_its_timestamp_is_a_moment_earlier(
    db,
):
    async with db.connection() as conn:
        # a re-parse of the same snapshot stamps its rows slightly earlier than the original crawl did
        await add(conn, 10, "2", "https://x/z", "2 BHK", 900, "2026-11-25T21:02:26.021Z")
        await add(conn, 11, "3", "https://x/z", "2 BHK", 900, "2026-11-25T21:02:25.203Z")
        await conn.execute(
            "UPDATE listing_observation SET snapshot_sha256 = 'same', raw = raw || '{\"locality\": \"Bopal\"}' WHERE record_id IN (SELECT id FROM record WHERE adapter_version = '3')"
        )
        await conn.execute(
            "UPDATE listing_observation SET snapshot_sha256 = 'same' WHERE snapshot_sha256 = 'sha10'"
        )
        await conn.execute(
            "UPDATE record SET snapshot_sha256 = 'same' WHERE snapshot_sha256 IN ('sha10', 'sha11')"
        )
        row = await (
            await conn.execute(
                "SELECT adapter_version, raw ->> 'locality' FROM listing_latest WHERE title = '2 BHK'"
            )
        ).fetchone()
    assert row == ("3", "Bopal")


@pytest.mark.asyncio
async def test_a_corrected_area_does_not_make_a_second_listing(db):
    async with db.connection() as conn:
        await add(
            conn, 20, "2", "https://x/sy", "4 BHK Villa", 160, "2026-11-25T10:00:00Z"
        )  # unit assumed sqft
        await add(
            conn, 21, "3", "https://x/sy", "4 BHK Villa", 1440, "2026-11-25T10:00:00Z"
        )  # corrected to sq yd
        await conn.execute("UPDATE record SET snapshot_sha256 = 'same'")
        await conn.execute("UPDATE listing_observation SET snapshot_sha256 = 'same'")
        rows = await (
            await conn.execute(
                "SELECT area_sqft, adapter_version FROM listing_latest WHERE title = '4 BHK Villa'"
            )
        ).fetchall()
    assert [(int(a), v) for a, v in rows] == [(1440, "3")]
