from datetime import timedelta

from envkit import NOW

from atlas_engine.retention import prune_request_log


async def test_prune_removes_only_request_log_rows_older_than_the_window(env):
    async with env.db.connection() as conn:
        run_id = (
            await (
                await conn.execute(
                    "INSERT INTO run (source_id, mode, started_at) VALUES ('s','full', %s) RETURNING id",
                    (NOW,),
                )
            ).fetchone()
        )[0]
        for days in (200, 100, 10, 1):
            await conn.execute(
                "INSERT INTO request_log (run_id, source_id, host, url_fp, path, kind, at) "
                "VALUES (%s,'s','h','f','/p','ok', %s)",
                (run_id, NOW - timedelta(days=days)),
            )
    assert await prune_request_log(env.db, days=90, now=NOW) == 2
    async with env.db.connection() as conn:
        left = (await (await conn.execute("SELECT count(*) FROM request_log")).fetchone())[0]
    assert left == 2


async def test_prune_never_touches_snapshots_or_records(env):
    await env.snapshots.write(
        source_id="s",
        url="https://127.0.0.1/a",
        status=200,
        headers={"content-type": "text/html"},
        body=b"<p>x</p>",
        fetched_at=NOW - timedelta(days=500),
        timings={},
    )
    await prune_request_log(env.db, days=1, now=NOW)
    async with env.db.connection() as conn:
        assert (await (await conn.execute("SELECT count(*) FROM snapshot")).fetchone())[0] == 1
