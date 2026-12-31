from datetime import UTC, datetime
from decimal import Decimal

from atlas_engine.adapters.adani_project import AdaniProjectAdapter
from atlas_engine.adapters.base import ParsedSnapshot

PAGE = """<html><body><h1>Amora</h1><div>Amora Shantigram, Ahmedabad &bull; Price starting @ 1.45 Cr. *# (all incl.)
www.gujrera.gujarat.gov.in | RERA No. PR/GJ/AHMEDABAD/AHMEDABAD CITY/Ahmedabad Urban Development Authority/MAA16481/190226/301129
<a>Download Brochure</a></div><div>Configuration ... 3 BHK Apartments &amp; Retail Spaces More Possession Date ... 30-03-2030 More
Unit Size (RERA Carpet + Exclusive Area) ... Residential : 1042.17 Sq. Ft. - 1088.35 Sq. Ft. More Project Area ... 4006.388 Sq. Mtrs. More</div>
<p>Call +1 (555)806-6714 share@adanirealty.com</p></body></html>"""


def snap(
    body: str, url="https://www.adanirealty.com/residential-projects/ahmedabad/amora", kind="html"
):
    return ParsedSnapshot(
        "adanirealty",
        url,
        200,
        body.encode(),
        "text/html",
        "sha",
        datetime(2026, 11, 25, tzinfo=UTC),
        kind,
    )


def test_a_project_page_becomes_one_developer_quoted_record_without_contacts():
    [rec] = AdaniProjectAdapter().parse(snap(PAGE))
    f = rec.fields
    assert rec.kind == "developer_project"
    assert f["name"] == "Amora" and f["locality"] == "Shantigram" and f["city"] == "Ahmedabad"
    assert f["price_from_inr"] == Decimal(14500000) and f["price_basis"] == "developer_quoted"
    assert f["rera_no"].endswith("MAA16481/190226/301129")
    assert f["configuration"].startswith("3 BHK") and f["possession_date"] == "2030-03-30"
    assert "1042.17" in f["unit_size_text"]
    assert "555" not in str(f) and "@" not in str(f)


def test_lakh_prices_and_missing_blocks_degrade_to_none_not_errors():
    page = "<html><body><h1>Tiny</h1><div>Tiny Naroda, Ahmedabad &bull; Price starting @ 85 Lacs</div></body></html>"
    [rec] = AdaniProjectAdapter().parse(snap(page))
    assert rec.fields["price_from_inr"] == Decimal(8500000)
    assert rec.fields["rera_no"] is None and rec.fields["possession_date"] is None


def test_non_project_pages_and_hostile_bodies_yield_nothing_and_never_raise():
    adapter = AdaniProjectAdapter()
    assert (
        list(adapter.parse(snap("<html><body><h1>Blog</h1><p>No price here</p></body></html>")))
        == []
    )
    assert list(adapter.parse(snap("\x00" * 1000))) == []
    assert list(adapter.parse(snap("<html>" + "x" * 3_000_000))) == []


def test_sitemap_bodies_discover_urls_and_html_pages_discover_nothing():
    xml = '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://www.adanirealty.com/a</loc></url></urlset>'
    adapter = AdaniProjectAdapter()
    assert list(
        adapter.discover(snap(xml, url="https://www.adanirealty.com/sitemap.xml", kind="sitemap"))
    ) == ["https://www.adanirealty.com/a"]
    assert list(adapter.discover(snap(PAGE))) == []


def test_price_on_request_pages_still_record_the_project_with_no_price():
    page = (
        "<html><body><h1>Belrosa</h1><div>Belrosa Shantigram &bull; Price Available on Request www.gujrera.gujarat.gov.in | "
        "RERA No. PR/GJ/GANDHINAGAR/GANDHINAGAR/Ahmedabad Urban Development Authority/RAA15538/180725/310530 Download Brochure</div></body></html>"
    )
    [rec] = AdaniProjectAdapter().parse(snap(page))
    assert rec.fields["name"] == "Belrosa" and rec.fields["locality"] == "Shantigram"
    assert rec.fields["price_from_inr"] is None and rec.fields["rera_no"].endswith(
        "RAA15538/180725/310530"
    )


def test_completed_projects_with_only_a_rera_line_are_recorded_too():
    page = (
        "<html><body><h1>The Storeys</h1><div>The Storeys Shantigram, Ahmedabad &bull; www.gujrera.gujarat.gov.in | "
        "RERA No. PR/GJ/AHMEDABAD/AHMEDABAD CITY/AUDA/RAA08162/090321 Download Brochure</div></body></html>"
    )
    [rec] = AdaniProjectAdapter().parse(snap(page))
    assert rec.fields["locality"] == "Shantigram" and rec.fields["city"] == "Ahmedabad"
    assert (
        rec.fields["rera_no"].endswith("RAA08162/090321") and rec.fields["price_from_inr"] is None
    )


def test_hostile_pages_with_unterminated_patterns_parse_in_bounded_time():
    import time

    body = (
        "<html><body><h1>X</h1><p>Price Available on Request "
        + "Configuration ... " * 40_000
        + "Unit Size ... " * 40_000
        + "RERA No. PR/GJ/" * 40_000
        + "</p></body></html>"
    )
    started = time.monotonic()
    list(AdaniProjectAdapter().parse(snap(body)))
    assert time.monotonic() - started < 2.0
