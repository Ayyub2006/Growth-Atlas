from envkit import make_source
from test_runner import PageAdapter

from atlas_engine.reparse import reparse


async def store_page(env, url, body=b"<p>hello</p>", evidence_only=False):
    return await env.snapshots.write(
        source_id="s",
        url=url,
        status=200,
        headers={"content-type": "text/html"},
        body=body,
        fetched_at=env.wall(),
        timings={},
        evidence_only=evidence_only,
    )


async def test_reparse_creates_records_for_stored_snapshots_and_is_idempotent(env):
    await store_page(env, "https://127.0.0.1/a", b"<p>a</p>")
    await store_page(env, "https://127.0.0.1/b", b"<p>b</p>")
    adapter, src = PageAdapter([]), make_source(adapter="test")
    args = (env.db, env.snapshots, env.records, adapter, src)
    assert await reparse(*args) == 2
    assert await reparse(*args) == 0


async def test_reparse_skips_evidence_only_snapshots(env):
    await store_page(env, "https://127.0.0.1/a", evidence_only=True)
    adapter, src = PageAdapter([]), make_source(adapter="test")
    assert await reparse(env.db, env.snapshots, env.records, adapter, src) == 0


async def test_reparse_with_a_newer_adapter_version_adds_records(env):
    await store_page(env, "https://127.0.0.1/a")
    src = make_source(adapter="test")
    old = PageAdapter([])
    await reparse(env.db, env.snapshots, env.records, old, src)
    new = PageAdapter([])
    new.version = "2"
    assert await reparse(env.db, env.snapshots, env.records, new, src) == 1
