import json
from datetime import timedelta
from pathlib import Path

import zstandard
from envkit import NOW

from atlas_engine.adapters.base import Record
from atlas_engine.export import export_bundle, load_bundle, verify_bundle


async def seed(
    env, source="s", url="https://127.0.0.1/a", body=b"<p>hi</p>", evidence_only=False, when=NOW
):
    ref = await env.snapshots.write(
        source_id=source,
        url=url,
        status=200,
        headers={"content-type": "text/html"},
        body=body,
        fetched_at=when,
        timings={},
        evidence_only=evidence_only,
    )
    if not evidence_only:
        await env.records.save(
            [Record(source, url, "page", {"title": "Bopal"}, when, ref.sha256, "1")]
        )
    return ref


async def make_bundle(env, tmp_path, approved=frozenset({"s"}), since=None) -> Path:
    out = tmp_path / "bundles"
    manifest = await export_bundle(
        env.db, tmp_path / "snapshots", out, approved_sources=set(approved), since=since, now=NOW
    )
    return out / manifest.name


async def test_bundle_has_records_snapshots_and_a_verifying_manifest(env, tmp_path):
    await seed(env)
    bundle = await make_bundle(env, tmp_path)
    manifest = json.loads((bundle / "manifest.json").read_text())
    assert manifest["counts"] == {
        "records": 1,
        "snapshots": 1,
        "snapshot_files": 1,
        "listing_observations": 0,
        "quarantine_open": 0,
    }
    assert manifest["schema_version"].startswith("0") and manifest["sources"] == ["s"]
    assert set(manifest["files"]) >= {"records.jsonl.zst", "snapshots.jsonl.zst"}
    assert verify_bundle(bundle) == []


async def test_only_approved_sources_are_exported(env, tmp_path):
    await seed(env, source="s", url="https://127.0.0.1/a")
    await seed(env, source="other", url="https://127.0.0.1/b", body=b"<p>other</p>")
    bundle = await make_bundle(env, tmp_path)
    text = zstandard.ZstdDecompressor().decompress((bundle / "records.jsonl.zst").read_bytes())
    sources = {json.loads(line)["source_id"] for line in text.splitlines()}
    assert sources == {"s"}


async def test_evidence_only_snapshots_never_leave_the_machine(env, tmp_path):
    await seed(env, url="https://127.0.0.1/probe", body=b"<p>probe</p>", evidence_only=True)
    bundle = await make_bundle(env, tmp_path)
    manifest = json.loads((bundle / "manifest.json").read_text())
    assert manifest["counts"]["snapshots"] == 0 and manifest["counts"]["snapshot_files"] == 0
    assert list((bundle / "snapshots").rglob("*.zst")) == []


async def test_since_filters_old_rows(env, tmp_path):
    await seed(env, url="https://127.0.0.1/old", body=b"<p>old</p>", when=NOW - timedelta(days=10))
    await seed(env, url="https://127.0.0.1/new", body=b"<p>new</p>")
    bundle = await make_bundle(env, tmp_path, since=NOW - timedelta(days=1))
    manifest = json.loads((bundle / "manifest.json").read_text())
    assert manifest["counts"]["records"] == 1 and manifest["counts"]["snapshots"] == 1


async def test_verify_detects_a_tampered_snapshot_file(env, tmp_path):
    await seed(env)
    bundle = await make_bundle(env, tmp_path)
    target = next((bundle / "snapshots").rglob("*.zst"))
    target.write_bytes(target.read_bytes() + b"x")
    assert any("hash mismatch" in p for p in verify_bundle(bundle))


async def test_verify_detects_a_missing_file(env, tmp_path):
    await seed(env)
    bundle = await make_bundle(env, tmp_path)
    next((bundle / "snapshots").rglob("*.zst")).unlink()
    assert any("missing" in p for p in verify_bundle(bundle))


async def test_verify_flags_contact_patterns_even_if_hashes_were_regenerated(env, tmp_path):
    await seed(env)
    bundle = await make_bundle(env, tmp_path)
    cctx = zstandard.ZstdCompressor()
    leaked = cctx.compress(b'{"source_id":"s","fields":{"phone":"9825012345"}}\n')
    (bundle / "records.jsonl.zst").write_bytes(leaked)
    import hashlib

    manifest = json.loads((bundle / "manifest.json").read_text())
    manifest["files"]["records.jsonl.zst"] = hashlib.sha256(leaked).hexdigest()
    (bundle / "manifest.json").write_text(json.dumps(manifest))
    assert any("contact pattern" in p for p in verify_bundle(bundle))


async def test_no_temp_files_are_left_in_the_bundle(env, tmp_path):
    await seed(env)
    bundle = await make_bundle(env, tmp_path)
    assert list(bundle.rglob("*.tmp")) == []


async def seed_listing(env, source="s", url="https://127.0.0.1/p/1"):
    from decimal import Decimal

    ref = await seed(env, source=source, url=url, body=b"<p>listing</p>")
    async with env.db.connection() as conn:
        record_id = (
            await (await conn.execute("SELECT id FROM record WHERE url = %s", (url,))).fetchone()
        )[0]
        await conn.execute(
            "INSERT INTO listing_observation (record_id, source_id, url, observed_at, snapshot_sha256, "
            "title, price_inr, locality_key, raw, meta, extra, issues, parser_version, projected_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, '{}', '{}', '{\"badge\": \"x\"}', '[]', 1, %s)",
            (
                record_id,
                source,
                url,
                NOW,
                ref.sha256,
                "3 BHK Bopal",
                Decimal(8500000),
                "bopal",
                NOW,
            ),
        )


async def test_typed_listing_observations_are_exported_with_exact_numbers(env, tmp_path):
    await seed_listing(env)
    bundle = await make_bundle(env, tmp_path)
    manifest = json.loads((bundle / "manifest.json").read_text())
    assert manifest["format_version"] == 2 and manifest["counts"]["listing_observations"] == 1
    rows = load_bundle(bundle).observations
    assert rows[0]["price_inr"] == "8500000" and rows[0]["locality_key"] == "bopal"
    assert verify_bundle(bundle) == []


async def test_only_approved_sources_listing_rows_are_exported(env, tmp_path):
    await seed_listing(env, source="s", url="https://127.0.0.1/p/1")
    await seed_listing(env, source="other", url="https://127.0.0.1/p/2")
    rows = load_bundle(await make_bundle(env, tmp_path)).observations
    assert {r["source_id"] for r in rows} == {"s"}


async def test_the_quarantine_summary_is_exported_without_payloads(env, tmp_path):
    from atlas_engine.quarantine import Quarantine

    await seed(env)
    await Quarantine(env.db, clock=env.wall).add(
        source_id="s",
        url="https://127.0.0.1/x",
        snapshot_sha256="abc",
        stage="parse",
        error_code="SelectorBroke",
        detail="owner a@b.com 9825012345",
        raw_excerpt="secret text",
    )
    bundle = await make_bundle(env, tmp_path)
    summary = load_bundle(bundle).quarantine
    assert summary == [
        {"source_id": "s", "stage": "parse", "error_code": "SelectorBroke", "count": 1}
    ]
    assert json.loads((bundle / "manifest.json").read_text())["counts"]["quarantine_open"] == 1
    assert verify_bundle(bundle) == []


async def test_a_bundle_from_a_newer_engine_still_verifies_and_keeps_unknown_fields(env, tmp_path):
    import hashlib

    await seed_listing(env)
    bundle = await make_bundle(env, tmp_path)
    manifest = json.loads((bundle / "manifest.json").read_text())
    manifest["future_feature"] = {"anything": True}
    cctx, dctx = zstandard.ZstdCompressor(), zstandard.ZstdDecompressor()
    path = bundle / "listing_observations.jsonl.zst"
    lines = [json.loads(line) for line in dctx.decompress(path.read_bytes()).splitlines()]
    for line in lines:
        line["new_column_from_the_future"] = [1, 2, 3]
    packed = cctx.compress(("\n".join(json.dumps(line) for line in lines) + "\n").encode())
    path.write_bytes(packed)
    manifest["files"]["listing_observations.jsonl.zst"] = hashlib.sha256(packed).hexdigest()
    (bundle / "manifest.json").write_text(json.dumps(manifest))
    assert verify_bundle(bundle) == []
    loaded = load_bundle(bundle)
    assert loaded.observations[0]["new_column_from_the_future"] == [1, 2, 3]
    assert loaded.manifest["future_feature"] == {"anything": True}
