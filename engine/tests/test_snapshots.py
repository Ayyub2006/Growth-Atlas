import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
import zstandard

from atlas_engine.snapshots import ExtractFailed, SnapshotStore

T0 = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)


@pytest.fixture
def store(db, tmp_path) -> SnapshotStore:
    return SnapshotStore(db, tmp_path / "snapshots")


async def write(store, url="https://example.com/a", body=b"<html>hello</html>", **kw):
    args = {
        "source_id": "s",
        "url": url,
        "status": 200,
        "headers": {"content-type": "text/html; charset=utf-8"},
        "body": body,
        "fetched_at": T0,
        "timings": {"total_ms": 12},
    }
    return await store.write(**{**args, **kw})


def stored_texts(root: Path) -> list[bytes]:
    dctx = zstandard.ZstdDecompressor()
    return [dctx.decompress(p.read_bytes()) for p in root.rglob("*.zst")]


def minimal_pdf(text: str) -> bytes:
    stream = f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode()
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        (
            b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 400 200]/Contents 4 0 R"
            b"/Resources<</Font<</F1 5 0 R>>>>>>"
        ),
        b"<</Length %d>>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return out


async def test_roundtrip_gujarati_text(store):
    text = "અમદાવાદ બોપલ ૩ BHK ફ્લેટ"
    ref = await write(store, body=f"<p>{text}</p>".encode())
    assert text in (await store.read(ref)).decode("utf-8")


async def test_non_utf8_charset_is_decoded_and_stored_as_utf8(store, db):
    body = "café price".encode("windows-1252")
    ref = await write(store, body=body, headers={"content-type": "text/html; charset=windows-1252"})
    assert "café price" in (await store.read(ref)).decode("utf-8")
    async with db.connection() as conn:
        row = await (await conn.execute("SELECT charset_original FROM snapshot")).fetchone()
    assert row[0] == "windows-1252"


async def test_undeclared_invalid_utf8_never_crashes(store):
    ref = await write(store, body=b"<p>caf\xe9 \xff</p>", headers={"content-type": "text/html"})
    assert b"caf" in await store.read(ref)


async def test_same_content_under_two_urls_is_one_file_two_rows(store, db, tmp_path):
    a = await write(store, url="https://example.com/a")
    b = await write(store, url="https://example.com/b")
    assert a.sha256 == b.sha256 and a.id != b.id
    assert len(list((tmp_path / "snapshots").rglob("*.zst"))) == 1


async def test_same_url_with_changed_content_keeps_both_versions(store, tmp_path):
    a = await write(store, body=b"<p>v1</p>")
    b = await write(store, body=b"<p>v2</p>")
    assert a.sha256 != b.sha256
    assert len(list((tmp_path / "snapshots").rglob("*.zst"))) == 2


async def test_no_contact_text_reaches_disk_or_database(store, db, tmp_path):
    payload = {"data": {"agentlist": [{"mobileNo": "9825012345", "email": "x@y.com"}]}}
    await write(
        store,
        body=json.dumps(payload).encode(),
        headers={"content-type": "application/json"},
    )
    await write(store, url="https://example.com/c", body=b"<a href='tel:+919825012345'>x</a>")
    blobs = b"".join(stored_texts(tmp_path / "snapshots"))
    assert b"9825012345" not in blobs and b"x@y.com" not in blobs
    assert b"[REDACTED:phone]" in blobs
    async with db.connection() as conn:
        count = (
            await (await conn.execute("SELECT sum(redaction_count) FROM snapshot")).fetchone()
        )[0]
    assert count == 3


async def test_pdf_is_stored_as_redacted_text_and_raw_pdf_is_dropped(store, tmp_path):
    pdf = minimal_pdf("Auction notice contact officer 9825012345 Ahmedabad")
    ref = await write(
        store,
        url="https://example.com/n.pdf",
        body=pdf,
        headers={"content-type": "application/pdf"},
    )
    text = (await store.read(ref)).decode()
    assert "Auction notice" in text and "9825012345" not in text
    blobs = b"".join(stored_texts(tmp_path / "snapshots"))
    assert b"%PDF" not in blobs


async def test_only_safe_headers_are_stored(store, db):
    await write(
        store,
        headers={
            "content-type": "text/html",
            "set-cookie": "sid=abc",
            "etag": '"v1"',
            "authorization": "x",
        },
    )
    async with db.connection() as conn:
        headers = (await (await conn.execute("SELECT headers FROM snapshot")).fetchone())[0]
    assert headers == {"content-type": "text/html", "etag": '"v1"'}


async def test_failed_write_leaves_no_file_and_no_row(store, db, tmp_path, monkeypatch):
    def boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        await write(store)
    assert list((tmp_path / "snapshots").rglob("*.zst")) == []
    assert list((tmp_path / "snapshots").rglob("*.tmp")) == []
    async with db.connection() as conn:
        assert (await (await conn.execute("SELECT count(*) FROM snapshot")).fetchone())[0] == 0


async def test_file_is_fsynced_before_rename(store, monkeypatch):
    calls = []
    real_fsync = os.fsync
    monkeypatch.setattr(os, "fsync", lambda fd: (calls.append(fd), real_fsync(fd))[1])
    await write(store)
    assert calls


async def test_evidence_only_flag_is_stored(store, db):
    await write(store, evidence_only=True)
    async with db.connection() as conn:
        flag = (await (await conn.execute("SELECT evidence_only FROM snapshot")).fetchone())[0]
    assert flag is True


async def test_contacts_in_the_url_are_redacted_before_storing(store, db):
    ref = await write(store, url="https://example.com/l?owner=a@b.com&tel=9825012345&page=2")
    async with db.connection() as conn:
        stored = (await (await conn.execute("SELECT url FROM snapshot")).fetchone())[0]
    assert "a@b.com" not in stored and "9825012345" not in stored and "page=2" in stored
    assert ref.id


async def test_userinfo_in_the_url_is_dropped(store, db):
    await write(store, url="https://user:secret@example.com/a")
    async with db.connection() as conn:
        stored = (await (await conn.execute("SELECT url FROM snapshot")).fetchone())[0]
    assert "secret" not in stored and "user" not in stored


async def test_a_corrupt_pdf_raises_extract_failed_not_a_parser_exception(store):
    from atlas_engine.snapshots import ExtractFailed

    with pytest.raises(ExtractFailed):
        await write(
            store,
            url="https://example.com/x.pdf",
            body=b"%PDF-1.4 not really a pdf",
            headers={"content-type": "application/pdf"},
        )


async def test_unsupported_content_type_has_its_own_error(store):
    from atlas_engine.snapshots import UnsupportedContent

    with pytest.raises(UnsupportedContent):
        await write(store, body=b"\x89PNG", headers={"content-type": "image/png"})


async def test_decimal_and_nul_values_do_not_break_record_storage(db):
    from decimal import Decimal

    from atlas_engine.adapters.base import Record
    from atlas_engine.records import RecordStore

    record = Record(
        "s", "https://e.com/x", "k", {"price": Decimal("8500000.50"), "t": "a\x00b"}, T0, "sha", "1"
    )
    assert await RecordStore(db).save([record]) == 1
    async with db.connection() as conn:
        stored = (await (await conn.execute("SELECT fields FROM record")).fetchone())[0]
    assert stored == {"price": "8500000.50", "t": "ab"}


import gzip
import io
import zipfile


def zip_of(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


async def decode_meta(db):
    async with db.connection() as conn:
        return (
            await (
                await conn.execute("SELECT decode FROM snapshot ORDER BY id DESC LIMIT 1")
            ).fetchone()
        )[0]


async def test_a_pdf_declared_as_html_is_still_extracted_as_a_pdf(store, db):
    pdf = minimal_pdf("Notice for Ahmedabad plot")
    ref = await write(
        store, url="https://example.com/n", body=pdf, headers={"content-type": "text/html"}
    )
    assert b"Notice for Ahmedabad plot" in await store.read(ref)
    meta = await decode_meta(db)
    assert meta["sniffed_kind"] == "pdf" and any("declared" in n for n in meta["sniff_notes"])
    assert ref.sniffed_kind == "pdf"


async def test_a_gzipped_sitemap_without_a_content_encoding_header_is_unwrapped(store, db):
    body = gzip.compress(
        b'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"></urlset>'
    )
    ref = await write(
        store,
        url="https://example.com/sitemap.xml.gz",
        body=body,
        headers={"content-type": "application/octet-stream"},
    )
    assert b"urlset" in await store.read(ref) and ref.sniffed_kind == "sitemap"
    assert (await decode_meta(db))["container"] == ["gzip"]


async def test_a_gzip_bomb_is_extract_failed(store):
    from atlas_engine.snapshots import ExtractFailed

    with pytest.raises(ExtractFailed):
        await write(
            store,
            body=gzip.compress(b"0" * (60 * 1024 * 1024)),
            headers={"content-type": "application/octet-stream"},
        )


async def test_a_multi_member_zip_is_extract_failed_with_a_clear_reason(store):
    from atlas_engine.snapshots import ExtractFailed

    with pytest.raises(ExtractFailed, match="multi_part"):
        await write(
            store,
            body=zip_of({"a.txt": b"1", "b.txt": b"2"}),
            headers={"content-type": "application/zip"},
        )


async def test_csv_becomes_redacted_ndjson_text(store, db):
    body = b"name;price;phone\nBopal;85;9825012345\nShela;52;\n"
    ref = await write(
        store, url="https://example.com/a.csv", body=body, headers={"content-type": "text/csv"}
    )
    text = (await store.read(ref)).decode()
    assert '"name": "Bopal"' in text and "9825012345" not in text and "[REDACTED:phone]" in text
    assert ref.content_type == "application/x-ndjson" and ref.sniffed_kind == "csv"


async def test_xlsx_becomes_redacted_ndjson_with_sheet_names(store):
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Listings"
    ws.append(["name", "bhk", "phone"])
    ws.append(["Bopal", 2.0, 9825012345.0])
    buffer = io.BytesIO()
    wb.save(buffer)
    ref = await write(
        store,
        url="https://example.com/a.xlsx",
        body=buffer.getvalue(),
        headers={"content-type": "application/vnd.ms-excel"},
    )
    text = (await store.read(ref)).decode()
    assert '"_sheet": "Listings"' in text and '"bhk": "2"' in text and "9825012345" not in text


async def test_mojibake_is_repaired_and_the_decode_report_is_stored(store, db):
    original = "અમદાવાદ બોપલ ફ્લેટ"
    garbled = original.encode("utf-8").decode("latin-1")
    ref = await write(
        store,
        body=f"<p>{garbled}</p>".encode(),
        headers={"content-type": "text/html; charset=utf-8"},
    )
    assert original in (await store.read(ref)).decode()
    meta = await decode_meta(db)
    assert "mojibake_repaired" in meta["repairs"] and meta["charset"] == "utf-8"


async def test_declared_image_with_text_like_bytes_is_still_unsupported(store):
    from atlas_engine.snapshots import UnsupportedContent

    with pytest.raises(UnsupportedContent):
        await write(store, body=b"GIF89a plain looking", headers={"content-type": "image/gif"})


async def test_bom_less_utf16_pages_are_stored_correctly(store):
    text = "<p>અમદાવાદ બોપલ</p>"
    for encoding in ("utf-16-le", "utf-16-be"):
        ref = await write(
            store,
            url=f"https://example.com/{encoding}",
            body=text.encode(encoding),
            headers={"content-type": "text/html"},
        )
        assert "અમદાવાદ બોપલ" in (await store.read(ref)).decode()


async def test_a_page_the_redactor_wiped_whole_is_refused_not_stored_as_empty(store, monkeypatch):
    """ERR-022 guard: a big page replaced by one redaction marker would silently look like 'nothing new' to the crawler."""
    monkeypatch.setattr(
        "atlas_engine.snapshots.redact_contacts",
        lambda text: ("[REDACTED:phone]", []) if len(text) > 100 else (text, []),
    )
    with pytest.raises(ExtractFailed, match="wiped"):
        await write(store, body=b"<html>" + b"<p>listing text</p>" * 500 + b"</html>")
    await write(store, url="https://example.com/small", body=b"<html>tiny</html>")
