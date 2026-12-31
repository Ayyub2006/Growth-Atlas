from datetime import UTC, datetime

from atlas_engine.adapters.base import ParsedSnapshot
from atlas_engine.adapters.html_listing import HtmlListingAdapter
from atlas_engine.config import SourceConfig

CARD = """<div class="mb-srp__card"><h2 class="mb-srp__card--title">2 BHK Flat for Sale in Chandkheda, Ahmedabad</h2>
<div data-summary="carpet-area"><div class="mb-srp__card__summary--label">Carpet Area</div><div class="mb-srp__card__summary--value">850 sqft</div></div>
<div data-summary="society"><div class="mb-srp__card__summary--value">Amardeep Residency</div></div>
<div class="mb-srp__card__estimate"><div class="mb-srp__card__price"><div class="mb-srp__card__price--amount">&#8377;68 Lac</div></div>
<div class="mb-srp__card__ads--name">Owner: chirag</div><span>Get Phone No. 9876543210</span></div>
<a href="/propertyDetails/2-BHK-Chandkheda&id=4d42383735">View Property</a></div>"""
PAGE = f'<html><body><script>var x={{"totalCount":95}};</script>{CARD}</body></html>'
OPTIONS = {
    "item": "div.mb-srp__card",
    "fields": {
        "title": "h2.mb-srp__card--title",
        "price": ".mb-srp__card__price--amount",
        "area": [
            '[data-summary="carpet-area"] .mb-srp__card__summary--value',
            '[data-summary="super-area"] .mb-srp__card__summary--value',
        ],
        "link": 'a[href*="propertyDetails"]@href',
    },
    "follow_cards": False,
    "paginate": {
        "pattern": "{base}/page-{n}",
        "total_regex": r'"totalCount":(\d+)',
        "per_page": 30,
        "max_pages": 80,
    },
}


def src():
    return SourceConfig(
        id="mb",
        tier="B",
        consent="pending_consent",
        hosts=("www.magicbricks.com",),
        adapter="html_listing",
        options=OPTIONS,
    )


def snap(url, body=PAGE):
    return ParsedSnapshot(
        "mb",
        url,
        200,
        body.encode(),
        "text/html",
        "sha",
        datetime(2026, 11, 26, tzinfo=UTC),
        "html",
    )


def test_page_one_discovers_the_remaining_numbered_pages_from_the_embedded_total():
    urls = list(
        HtmlListingAdapter().discover(
            snap("https://www.magicbricks.com/flats-in-ahmedabad-for-sale-pppfs"), src()
        )
    )
    base = "https://www.magicbricks.com/flats-in-ahmedabad-for-sale-pppfs"
    assert urls == [f"{base}/page-{n}" for n in (2, 3, 4)]  # 95 listings at 30 per page


def test_numbered_pages_do_not_paginate_again_and_the_page_cap_holds():
    assert (
        list(
            HtmlListingAdapter().discover(snap("https://www.magicbricks.com/x-pppfs/page-2"), src())
        )
        == []
    )
    huge = PAGE.replace("95", "9999999")
    urls = list(
        HtmlListingAdapter().discover(snap("https://www.magicbricks.com/y-pppfs", huge), src())
    )
    assert len(urls) == 79  # pages 2..80


def test_cards_give_price_area_with_basis_index_and_never_contact_text():
    [rec] = HtmlListingAdapter().parse(snap("https://www.magicbricks.com/x-pppfs"), src())
    f = rec.fields
    assert (
        f["title"].startswith("2 BHK Flat") and f["price"] == "₹68 Lac" and f["area"] == "850 sqft"
    )
    assert f["_selector_index"]["area"] == 0  # carpet area won, so the basis is recorded
    assert "chirag" not in str(f) and "9876543210" not in str(f)


def test_comma_totals_are_read_and_bad_per_page_never_raises():
    comma = {
        **OPTIONS,
        "paginate": {**OPTIONS["paginate"], "total_regex": r'"totalCount":"([\d,]+)"'},
    }
    comma_src = SourceConfig(
        id="mb",
        tier="B",
        consent="pending_consent",
        hosts=("www.magicbricks.com",),
        adapter="html_listing",
        options=comma,
    )
    page = PAGE.replace('"totalCount":95', '"totalCount":"1,234"')
    assert (
        len(
            list(
                HtmlListingAdapter().discover(
                    snap("https://www.magicbricks.com/z-pppfs", page), comma_src
                )
            )
        )
        == 41
    )  # 42 pages of 30
    zero = {**OPTIONS, "paginate": {**OPTIONS["paginate"], "per_page": 0}}
    broken = SourceConfig(
        id="mb",
        tier="B",
        consent="pending_consent",
        hosts=("www.magicbricks.com",),
        adapter="html_listing",
        options=zero,
    )
    assert (
        list(HtmlListingAdapter().discover(snap("https://www.magicbricks.com/w-pppfs"), broken))
        == []
    )


def test_pages_whose_result_count_is_zero_or_missing_yield_no_cards():
    options = {**OPTIONS, "require_count": {"regex": r'"resultCount":(\d+)'}}
    gated = SourceConfig(
        id="mb",
        tier="B",
        consent="pending_consent",
        hosts=("www.magicbricks.com",),
        adapter="html_listing",
        options=options,
    )
    zero = PAGE.replace('"totalCount":95', '"resultCount":0')
    some = PAGE.replace('"totalCount":95', '"resultCount":12')
    url = "https://www.magicbricks.com/x-pppfs"
    assert (
        list(HtmlListingAdapter().parse(snap(url, zero), gated)) == []
    )  # an unrelated fallback page, not this category
    assert list(HtmlListingAdapter().parse(snap(url, PAGE), gated)) == []  # no count at all
    assert len(list(HtmlListingAdapter().parse(snap(url, some), gated))) == 1
    assert (
        len(list(HtmlListingAdapter().parse(snap(url, zero), src()))) == 1
    )  # without the option nothing changes


def test_chain_mode_yields_only_the_next_page_and_stops_at_the_last():
    chain = {**OPTIONS, "paginate": {**OPTIONS["paginate"], "chain": True}}
    chained = SourceConfig(
        id="mb",
        tier="B",
        consent="pending_consent",
        hosts=("www.magicbricks.com",),
        adapter="html_listing",
        options=chain,
    )
    a = HtmlListingAdapter()
    base = "https://www.magicbricks.com/flats-in-ahmedabad-for-sale-pppfs"
    assert list(a.discover(snap(base), chained)) == [f"{base}/page-2"]  # 95 listings = 4 pages
    assert list(a.discover(snap(f"{base}/page-2"), chained)) == [f"{base}/page-3"]
    assert list(a.discover(snap(f"{base}/page-4"), chained)) == []  # no page 5


IP_PAGE = """<html><head><link rel="next" href="https://x.example/ahmedabad-apartments-flats-sale-page-2"></head><body>
<div class="col-xs-4"><div class="new-search-grid-box-gridtop"><a class="opc" href="https://x.example/1000-sq-ft-3.5-bhk-apartment-satellite-by-hetal-shah-li7068459?fr=seores">
<div class="new-search-grid-box-gridwebs"><span>&#8377;</span> 55 L <br><span class="cl">Carpet Area:1000 Sq.ft <small>(92.90 Sq.M)</small></span></div></a></div>
<h2 class="wrap-section-grid-titles"><span class="boldh2">3.5 BHK Apartment/Flat</span> for Sale in Satellite , Ahmedabad</h2></div>
<div class="col-xs-4">an advert with no listing</div></body></html>"""


def test_field_trim_keeps_only_the_wanted_part_of_a_field_and_drops_seller_names_from_links():
    options = {
        "item": "div.col-xs-4:has(div.new-search-grid-box-gridtop)",
        "follow_cards": False,
        "next": "link[rel=next]@href",
        "fields": {
            "title": "h2.wrap-section-grid-titles",
            "price": ".new-search-grid-box-gridwebs",
            "area": ".cl",
            "link": "a.opc@href",
        },
        "field_trim": {
            "price": r"^(₹\s*[\d.,]+\s*(?:L|Cr|Lac)?)",
            "link": r"^(https://[^/]+/)[^?]*?(li\d+)",
        },
    }
    source = SourceConfig(
        id="ip",
        tier="B",
        consent="pending_consent",
        hosts=("x.example",),
        adapter="html_listing",
        options=options,
    )
    recs = list(
        HtmlListingAdapter().parse(
            snap("https://x.example/ahmedabad-apartments-flats-sale", IP_PAGE), source
        )
    )
    assert len(recs) == 1
    f = recs[0].fields
    assert (
        f["price"] == "₹55 L"
        and f["area"].startswith("Carpet Area:1000")
        and "3.5 BHK" in f["title"]
    )
    assert f["link"] == "https://x.example/li7068459"  # the seller's name in the slug is gone
    assert list(
        HtmlListingAdapter().discover(
            snap("https://x.example/ahmedabad-apartments-flats-sale", IP_PAGE), source
        )
    ) == ["https://x.example/ahmedabad-apartments-flats-sale-page-2"]


def test_locality_is_read_from_the_title_as_its_own_field():
    options = {
        "item": "div.mb-srp__card",
        "follow_cards": False,
        "fields": {"title": "h2.mb-srp__card--title", "locality": "h2.mb-srp__card--title"},
        "field_trim": {"locality": r"\bin\s+(?:[^,]*?,\s*)??([^,]+?),\s*[A-Za-z .-]+$"},
    }
    src = SourceConfig(
        id="mb",
        tier="B",
        consent="pending_consent",
        hosts=("www.magicbricks.com",),
        adapter="html_listing",
        options=options,
    )

    def locality_of(title):
        page = f'<html><body><div class="mb-srp__card"><h2 class="mb-srp__card--title">{title}</h2></div></body></html>'
        [rec] = HtmlListingAdapter().parse(snap("https://www.magicbricks.com/x-pppfs", page), src)
        return rec.fields.get("locality")

    assert locality_of("2 BHK Flat for Sale in Geeta Nagar, Rajkot") == "Geeta Nagar"
    assert locality_of("3 BHK Flat  for Sale in   Chandkheda, Ahmedabad") == "Chandkheda"
    assert (
        locality_of("Office Space for rent in Sarkhej Gandhinagar Highway Ahmedabad") is None
    )  # no comma: no locality guessed
