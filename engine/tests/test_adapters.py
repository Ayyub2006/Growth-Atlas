import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from atlas_engine.adapters.base import ParsedSnapshot
from atlas_engine.adapters.registry import get_adapter
from atlas_engine.config import ConsentStatus, SourceConfig

FIXTURES = Path(__file__).parent / "fixtures" / "adapters"
NOW = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)


def src(adapter: str, **kw) -> SourceConfig:
    base = {
        "id": "s",
        "tier": "A",
        "consent": ConsentStatus.PENDING,
        "hosts": ("example.com",),
        "adapter": adapter,
    }
    return SourceConfig(**{**base, **kw})


def snap(url: str, body: str | bytes, content_type: str = "text/html") -> ParsedSnapshot:
    data = body.encode() if isinstance(body, str) else body
    return ParsedSnapshot("s", url, 200, data, content_type, "sha-abc", NOW)


def test_unknown_adapter_name_raises():
    with pytest.raises(KeyError):
        get_adapter("nope")


SITEMAP_INDEX = """<?xml version="1.0"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<sitemap><loc>https://example.com/sitemap-1.xml</loc></sitemap>
<sitemap><loc>https://example.com/sitemap-2.xml</loc></sitemap></sitemapindex>"""
URLSET = """<?xml version="1.0"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://example.com/p/1</loc><lastmod>2026-11-01</lastmod></url>
<url><loc>https://example.com/p/2?utm_source=x</loc></url></urlset>"""


def test_sitemap_index_discovers_child_sitemaps():
    adapter = get_adapter("sitemap")
    urls = list(
        adapter.discover(snap("https://example.com/sitemap.xml", SITEMAP_INDEX, "application/xml"))
    )
    assert urls == ["https://example.com/sitemap-1.xml", "https://example.com/sitemap-2.xml"]


def test_sitemap_urlset_discovers_pages_and_parses_nothing():
    adapter = get_adapter("sitemap")
    page = snap("https://example.com/sitemap-1.xml", URLSET, "application/xml")
    assert list(adapter.discover(page)) == [
        "https://example.com/p/1",
        "https://example.com/p/2?utm_source=x",
    ]
    assert list(adapter.parse(page)) == []


def test_sitemap_seeds_come_from_config():
    seeds = ("https://example.com/sitemap.xml",)
    assert list(get_adapter("sitemap").seeds(src("sitemap", seeds=seeds))) == list(seeds)


RSS = """<?xml version="1.0"?><rss version="2.0"><channel><title>Feed</title>
<item><title>Metro phase 2 gets nod</title><link>https://example.com/n/1</link>
<pubDate>Fri, 20 Nov 2026 08:00:00 GMT</pubDate><description>Long body we must not keep</description></item>
<item><title>Second</title><link>https://example.com/n/2</link></item></channel></rss>"""


def test_rss_keeps_headline_and_link_only():
    records = list(
        get_adapter("rss").parse(snap("https://example.com/feed", RSS, "application/rss+xml"))
    )
    assert [r.kind for r in records] == ["news_item", "news_item"]
    assert records[0].fields == {
        "title": "Metro phase 2 gets nod",
        "link": "https://example.com/n/1",
        "published": "Fri, 20 Nov 2026 08:00:00 GMT",
    }
    assert "description" not in records[0].fields
    assert all(r.snapshot_sha256 == "sha-abc" and r.adapter_version for r in records)


def test_gujrera_seeds_cover_the_configured_id_range():
    source = src(
        "gujrera_json",
        hosts=("gujrera.gujarat.gov.in",),
        options={"id_start": 8700, "id_end": 8702},
    )
    seeds = list(get_adapter("gujrera_json").seeds(source))
    assert seeds == [
        f"https://gujrera.gujarat.gov.in/project_reg/public/getproject-details/{i}"
        for i in (8700, 8701, 8702)
    ]


def test_gujrera_seeds_accept_an_explicit_id_list():
    source = src(
        "gujrera_json",
        hosts=("gujrera.gujarat.gov.in",),
        options={"ids": [19166, 187]},
    )
    seeds = list(get_adapter("gujrera_json").seeds(source))
    assert seeds == [
        f"https://gujrera.gujarat.gov.in/project_reg/public/getproject-details/{i}"
        for i in (19166, 187)
    ]


def test_gujrera_seeds_read_an_ordered_ids_file(tmp_path):
    ids_file = tmp_path / "ids.txt"
    ids_file.write_text("19166\n187\n\n62\n")
    source = src(
        "gujrera_json",
        hosts=("gujrera.gujarat.gov.in",),
        options={"ids_file": str(ids_file)},
    )
    seeds = list(get_adapter("gujrera_json").seeds(source))
    assert [s.rsplit("/", 1)[1] for s in seeds] == ["19166", "187", "62"]


def test_gujrera_project_is_parsed_without_personal_fields():
    body = (FIXTURES / "gujrera_project.json").read_text()
    [record] = get_adapter("gujrera_json").parse(snap("https://g/x/8704", body, "application/json"))
    assert record.kind == "project"
    fields = record.fields
    assert fields["project_name"] == "Example Heights"
    assert fields["district"] == "Ahmedabad" and fields["pin_code"] == "380058"
    assert fields["agent_count"] == 1 and fields["inventory"][0]["type"] == "2 BHK"
    assert "9825012345" not in json.dumps(fields) and "agent@example.com" not in json.dumps(fields)
    assert "agentName" not in json.dumps(fields)


def test_gujrera_empty_data_is_no_project():
    body = (FIXTURES / "gujrera_empty.json").read_text()
    [record] = get_adapter("gujrera_json").parse(snap("https://g/x/8703", body, "application/json"))
    assert record.kind == "no_project" and record.fields == {"id": "8703"}


def test_gujrera_invalid_json_is_a_parse_failure_not_silence():
    from atlas_engine.adapters.base import ParseFailed

    with pytest.raises(ParseFailed):
        list(get_adapter("gujrera_json").parse(snap("https://g/x/1", "<html>", "text/html")))


LISTING = """<html><body>
<div class="card"><a class="t" href="/p/1">3 BHK Bopal</a><span class="price">85 Lakh</span><span class="area">1200 sqft</span></div>
<div class="card"><a class="t" href="/p/2">2 BHK Shela</a><span class="price">52 Lakh</span></div>
<a class="next" href="/search?page=2">Next</a></body></html>"""
LISTING_OPTIONS = {
    "item": "div.card",
    "fields": {"title": "a.t", "price": "span.price", "area": "span.area", "link": "a.t@href"},
    "next": "a.next@href",
}


def test_html_listing_extracts_cards_with_configured_selectors():
    source = src("html_listing", options=LISTING_OPTIONS)
    adapter = get_adapter("html_listing")
    page = snap("https://example.com/search?page=1", LISTING)
    records = list(adapter.parse(page, source))
    assert [r.fields["title"] for r in records] == ["3 BHK Bopal", "2 BHK Shela"]
    assert records[0].fields["price"] == "85 Lakh" and records[0].fields["link"] == "/p/1"
    assert "area" not in records[1].fields


def test_html_listing_discovers_next_page_and_detail_links_as_absolute_urls():
    source = src("html_listing", options=LISTING_OPTIONS)
    urls = list(
        get_adapter("html_listing").discover(
            snap("https://example.com/search?page=1", LISTING), source
        )
    )
    assert "https://example.com/search?page=2" in urls
    assert "https://example.com/p/1" in urls


def test_pdf_text_adapter_makes_one_document_record():
    page = snap(
        "https://example.com/n.pdf", "Auction notice\nReserve price 1.2 Crore", "text/plain"
    )
    [record] = get_adapter("pdf_text").parse(page)
    assert record.kind == "document"
    assert record.fields["char_count"] == len("Auction notice\nReserve price 1.2 Crore")
    assert record.fields["text"].startswith("Auction notice")


def test_gujrera_adapter_refuses_an_html_page_instead_of_silently_returning_nothing():
    from atlas_engine.adapters.base import SniffMismatch

    page = ParsedSnapshot(
        "s", "https://g/x/1", 200, b"<html>error</html>", "text/html", "sha", NOW, "html"
    )
    with pytest.raises(SniffMismatch):
        list(get_adapter("gujrera_json").parse(page))
    ok = ParsedSnapshot(
        "s", "https://g/x/1", 200, b'{"data": {}}', "application/json", "sha", NOW, "json"
    )
    assert [r.kind for r in get_adapter("gujrera_json").parse(ok)] == ["no_project"]


def test_adapters_without_a_known_kind_are_not_blocked():
    page = ParsedSnapshot("s", "https://g/x/1", 200, b'{"data": {}}', "", "sha", NOW)
    assert list(get_adapter("gujrera_json").parse(page))


FALLBACK_OPTIONS = {
    "item": "div.card",
    "fields": {
        "title": "a.t",
        "price": ["span.price", "[itemprop=price]@content", "span.amount"],
        "link": ["a.t@href"],
    },
}
CARD_FIRST = (
    '<div class="card"><a class="t" href="/p/1">3 BHK</a><span class="price">85 Lakh</span></div>'
)
CARD_SECOND = (
    '<div class="card"><a class="t" href="/p/2">2 BHK</a>'
    '<meta itemprop="price" content="52 Lakh"></div>'
)
CARD_THIRD = (
    '<div class="card"><a class="t" href="/p/3">1 BHK</a><span class="amount">30 Lakh</span></div>'
)


def listing_snap(html: str, url="https://example.com/s") -> ParsedSnapshot:
    return ParsedSnapshot("s", url, 200, html.encode(), "text/html", "sha", NOW, "html")


def test_fallback_selector_lists_record_which_selector_won():
    source = src("html_listing", options=FALLBACK_OPTIONS)
    page = listing_snap(CARD_FIRST + CARD_SECOND + CARD_THIRD)
    records = list(get_adapter("html_listing").parse(page, source))
    assert [r.fields["price"] for r in records] == ["85 Lakh", "52 Lakh", "30 Lakh"]
    assert [r.fields["_selector_index"]["price"] for r in records] == [0, 1, 2]


def test_a_card_with_no_matching_selector_simply_lacks_that_field():
    source = src("html_listing", options=FALLBACK_OPTIONS)
    page = listing_snap('<div class="card"><a class="t" href="/p/1">x</a></div>')
    [record] = get_adapter("html_listing").parse(page, source)
    assert "price" not in record.fields and "price" not in record.fields.get("_selector_index", {})


def test_discover_uses_the_first_working_link_selector():
    source = src("html_listing", options=FALLBACK_OPTIONS)
    urls = list(
        get_adapter("html_listing").discover(listing_snap(CARD_FIRST + CARD_SECOND), source)
    )
    assert urls == ["https://example.com/p/1", "https://example.com/p/2"]


LD_PAGE = """<html><head><script type="application/ld+json">
{"@context":"https://schema.org","@graph":[
 {"@type":"Apartment","name":"3 BHK in Bopal","url":"https://example.com/p/1",
  "numberOfBedrooms":3,"floorSize":{"value":1200,"unitText":"SQFT"},
  "address":{"addressLocality":"Bopal"},
  "offers":{"@type":"Offer","price":"8500000","priceCurrency":"INR"}},
 {"@type":"Organization","name":"Not a listing"}]}
</script></head><body><div class="renamed-card">x</div></body></html>"""


def test_json_ld_is_the_fallback_when_card_selectors_stop_matching():
    source = src("html_listing", options=FALLBACK_OPTIONS)
    [record] = get_adapter("html_listing").parse(listing_snap(LD_PAGE), source)
    assert record.kind == "listing_card"
    assert record.fields["title"] == "3 BHK in Bopal" and record.fields["bhk"] == "3 BHK"
    assert record.fields["price"] == "₹ 8500000" and record.fields["area"] == "1200 SQFT"
    assert (
        record.fields["locality"] == "Bopal" and record.fields["link"] == "https://example.com/p/1"
    )
    assert record.fields["_source"] == "json-ld"
    # each spec'd field is marked one past its last selector, so drift sees the shift
    assert record.fields["_selector_index"] == {"title": 1, "price": 3, "link": 1}


def test_the_embedded_fallback_can_be_switched_off():
    source = src("html_listing", options={**FALLBACK_OPTIONS, "embedded_fallback": False})
    assert list(get_adapter("html_listing").parse(listing_snap(LD_PAGE), source)) == []


def test_a_page_with_cards_never_uses_the_embedded_fallback():
    source = src("html_listing", options=FALLBACK_OPTIONS)
    page = listing_snap(CARD_FIRST + LD_PAGE)
    records = list(get_adapter("html_listing").parse(page, source))
    assert len(records) == 1 and "_source" not in records[0].fields


PRODUCT_LD = """<script type="application/ld+json">
{"@type":"Product","name":"Premium membership","offers":{"@type":"Offer","price":"999","priceCurrency":"INR"}}
</script>"""


def test_generic_product_and_offer_json_ld_is_not_a_listing():
    source = src("html_listing", options=FALLBACK_OPTIONS)
    assert list(get_adapter("html_listing").parse(listing_snap(PRODUCT_LD), source)) == []


def test_json_ld_without_any_measurable_field_is_not_a_listing():
    page = """<script type="application/ld+json">{"@type":"Apartment","name":"About us","url":"https://e.com/a"}</script>"""
    source = src("html_listing", options=FALLBACK_OPTIONS)
    assert list(get_adapter("html_listing").parse(listing_snap(page), source)) == []


def test_a_repaired_json_document_marks_its_records_so_money_is_never_trusted():
    body = '{"data": {"projectDetail": {"projectName": "Example", "prjRegId": 9,},}}'
    [record] = get_adapter("gujrera_json").parse(snap("https://g/x/9", body, "application/json"))
    assert record.fields["project_name"] == "Example" and record.fields["_repaired"] is True


def test_clean_json_is_not_marked_repaired():
    body = '{"data": {"projectDetail": {"projectName": "Example", "prjRegId": 9}}}'
    [record] = get_adapter("gujrera_json").parse(snap("https://g/x/9", body, "application/json"))
    assert "_repaired" not in record.fields


def test_rss_keyword_option_keeps_only_matching_items():
    from datetime import UTC, datetime

    from atlas_engine.adapters.base import ParsedSnapshot
    from atlas_engine.adapters.rss import RssAdapter
    from atlas_engine.config import SourceConfig

    xml = (
        "<rss><channel>"
        "<item><title>AUDA announces new TP scheme in Bopal</title><link>https://n.example/1</link></item>"
        "<item><title>Cricket final tonight</title><link>https://n.example/2</link></item>"
        "<item><title>New flats launched near SG Highway</title><link>https://n.example/3</link></item>"
        "</channel></rss>"
    )
    snap = ParsedSnapshot(
        "n",
        "https://n.example/feed",
        200,
        xml.encode(),
        "application/rss+xml",
        "sha",
        datetime(2026, 11, 25, tzinfo=UTC),
        "rss",
    )
    src = SourceConfig(
        id="n",
        tier="A",
        consent="pending_consent",
        hosts=("n.example",),
        adapter="rss",
        options={"keywords": ["auda", "flat", "rera"]},
    )
    titles = [r.fields["title"] for r in RssAdapter().parse(snap, src)]
    assert titles == ["AUDA announces new TP scheme in Bopal", "New flats launched near SG Highway"]
    assert len(list(RssAdapter().parse(snap, None))) == 3  # no option: keep everything
