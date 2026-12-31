import gzip
import io
import zipfile

import pytest

from atlas_engine.formats.sniff import sniff


def kind(body: bytes, declared: str | None = None, url: str = "https://e.com/x") -> str:
    return sniff(body, declared, url).kind


def make_zip(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def test_pdf_served_as_html_is_a_pdf_and_the_mismatch_is_noted():
    result = sniff(b"%PDF-1.7\n...", "text/html", "https://e.com/n")
    assert result.kind == "pdf" and result.confidence >= 0.95
    assert any("declared" in note for note in result.notes)


def test_json_without_a_content_type():
    assert kind(b'{"a": 1}') == "json" and kind(b"  [1, 2, 3]") == "json"


def test_html_error_page_served_as_json_is_html():
    result = sniff(
        b"<!DOCTYPE html><html><body>Service Unavailable</body></html>", "application/json", "u"
    )
    assert result.kind == "html" and any("declared" in n for n in result.notes)


def test_ndjson_is_told_apart_from_json():
    assert kind(b'{"a":1}\n{"a":2}\n{"a":3}\n') == "ndjson"


def test_sitemap_rss_and_atom():
    sitemap = b'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"></urlset>'
    index = b'<?xml version="1.0"?><sitemapindex xmlns="x"></sitemapindex>'
    assert kind(sitemap) == "sitemap" and kind(index) == "sitemap"
    assert kind(b'<?xml version="1.0"?><rss version="2.0"><channel/></rss>') == "rss"
    assert kind(b'<feed xmlns="http://www.w3.org/2005/Atom"></feed>') == "rss"
    assert kind(b'<?xml version="1.0"?><data><row/></data>') == "xml"


def test_html_variants():
    assert kind(b"<html><body>x</body></html>") == "html"
    assert kind(b"<!doctype HTML><title>x</title>") == "html"
    assert kind(b"\xef\xbb\xbf<div class='a'>x</div>") == "html"


def test_csv_versus_plain_text():
    assert kind(b"a,b,c\n1,2,3\n4,5,6\n") == "csv"
    assert kind(b"a;b;c\n1;2;3\n4;5;6\n") == "csv"
    assert kind(b"just some words\nand another line\n") == "text"


def test_xlsx_and_zip_and_legacy_xls_by_magic():
    xlsx = make_zip({"[Content_Types].xml": b"<x/>", "xl/workbook.xml": b"<x/>"})
    assert kind(xlsx) == "xlsx"
    assert kind(make_zip({"a.txt": b"hello"})) == "zip"
    assert kind(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64) == "xls"


def test_gzip_is_recognised_without_a_content_encoding_header():
    assert kind(gzip.compress(b"<urlset/>")) == "gzip"


def test_binary_and_empty_bodies():
    assert kind(b"\x89PNG\r\n\x1a\n" + b"\x00" * 50) == "binary"
    assert kind(b"") == "text"


def test_utf16_with_bom_is_text_not_binary():
    body = "<html><body>namaste</body></html>".encode("utf-16")
    assert kind(body) == "html"


@pytest.mark.parametrize("seed", range(20))
def test_sniff_never_raises_on_random_bytes(seed):
    import random

    data = random.Random(seed).randbytes(random.Random(seed).randint(0, 4096))
    assert sniff(data, None, "u").kind


@pytest.mark.parametrize(
    "fragment",
    [
        b"<li class='card'>x</li>",
        b"<section><h2>t</h2></section>",
        b"<article>x</article>",
        b"<ul><li>a</li></ul>",
        b"<h3>Title</h3><p>x</p>",
        b"<img src='a.png'>",
        b"<form><input></form>",
    ],
)
def test_html_fragments_are_html_not_xml(fragment):
    assert kind(fragment) == "html"


def test_bom_less_utf16_with_a_declared_charset_is_text_not_binary():
    body = "<html><body>namaste</body></html>".encode("utf-16-le")
    assert kind(body, "text/html; charset=utf-16") == "html"


def test_bom_less_utf16_without_any_declaration_is_still_recognised():
    assert kind("<html><body>namaste</body></html>".encode("utf-16-le")) == "html"
    assert kind("<html><body>namaste</body></html>".encode("utf-16-be")) == "html"


def test_csv_with_quoted_commas_is_still_csv():
    body = (
        b"id,title,city,price\n"
        b'1,"Office Space for Sale in Satellite, Ahmedabad",Ahmedabad,100\n'
        b'2,"Flat, 3 BHK, East facing",Surat,200\n'
        b"3,Plain title,Vadodara,300\n"
    )
    assert sniff(body, None, "x.csv").kind == "csv"


def test_csv_with_a_quoted_newline_is_still_csv():
    body = b'id,note,city\n1,"line one\nline two",Surat\n2,plain,Surat\n3,plain,Surat\n'
    assert sniff(body, None, "x.csv").kind == "csv"


def test_prose_with_commas_is_not_csv():
    body = (
        b"Hello there, this is prose.\nIt has commas, here and there, but no table.\nJust text.\n"
    )
    assert sniff(body, None, "x.txt").kind != "csv"
