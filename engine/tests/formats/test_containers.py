import gzip
import io
import zipfile

from atlas_engine.formats.containers import unwrap


def make_zip(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def test_gzip_without_a_content_encoding_header_is_unwrapped():
    result = unwrap(gzip.compress(b"<urlset></urlset>"), "gzip")
    assert [p.body for p in result.parts] == [b"<urlset></urlset>"]


def test_a_gzip_bomb_is_refused_by_ratio_and_size():
    bomb = gzip.compress(b"0" * (60 * 1024 * 1024))
    result = unwrap(bomb, "gzip")
    assert result.parts == () and any("refused" in n for n in result.notes)


def test_corrupt_gzip_is_refused_not_raised():
    result = unwrap(b"\x1f\x8b\x08\x00garbage", "gzip")
    assert result.parts == () and result.notes


def test_zip_members_are_returned_with_neutralised_names():
    result = unwrap(make_zip({"../../evil.txt": b"x", "/abs/path.csv": b"a,b\n1,2\n"}), "zip")
    names = sorted(p.name for p in result.parts)
    assert names == ["evil.txt", "path.csv"]


def test_a_zip_with_too_many_members_is_refused():
    many = make_zip({f"f{i}.txt": b"x" for i in range(201)})
    result = unwrap(many, "zip")
    assert result.parts == () and any("members" in n for n in result.notes)


def test_a_zip_bomb_is_refused_by_ratio():
    bomb = make_zip({"big.txt": b"0" * (30 * 1024 * 1024)})
    result = unwrap(bomb, "zip")
    assert result.parts == () and any("refused" in n for n in result.notes)


def test_directories_are_skipped():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("folder/", b"")
        archive.writestr("folder/a.txt", b"hello")
    result = unwrap(buffer.getvalue(), "zip")
    assert [p.name for p in result.parts] == ["a.txt"]
