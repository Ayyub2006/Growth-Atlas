import json
from datetime import UTC, datetime
from pathlib import Path

from atlas_engine.adapters.base import ParsedSnapshot
from atlas_engine.adapters.squareyards_ld import SquareYardsAdapter

APT = {
    "@type": "Apartment",
    "name": "2 BHK Flat for Sale in Vaishnodevi Circle, Ahmedabad",
    "address": {
        "@type": "PostalAddress",
        "streetAddress": "Vaishnodevi Circle",
        "addressLocality": "Ahmedabad",
    },
    "numberOfRooms": "2",
    "floorSize": "683",
    "url": "https://www.squareyards.com/resale-2-bhk-683-sq-ft-apartment/10847000",
    "description": " 2 BHK FLAT FOR SALE KISHOR PARK Asking Price: 61,00,000 AREA DETAILS * Approx. Carpet Area: 569 . / Var * Approx. Built-up Area: 683 call 9876543210 owner Ramesh",
}
NO_PRICE = {
    **APT,
    "name": "3 BHK Flat for Sale in Naranpura, Ahmedabad",
    "numberOfRooms": "3",
    "floorSize": "3000",
    "description": "3 bhk Flat For sale Ambawadi call me",
    "url": "https://www.squareyards.com/resale-3-bhk/10847280",
}


def page(*items, nxt=None):
    blocks = "".join(f'<script type="application/ld+json">{json.dumps(i)}</script>' for i in items)
    link = f'<link rel="next" href="{nxt}">' if nxt else ""
    return f"<html><head>{link}</head><body>{blocks}</body></html>"


def snap(body, url="https://www.squareyards.com/sale/property-for-sale-in-ahmedabad"):
    return ParsedSnapshot(
        "squareyards",
        url,
        200,
        body.encode(),
        "text/html",
        "sha",
        datetime(2026, 11, 26, tzinfo=UTC),
        "html",
    )


def test_listing_items_give_price_from_the_description_and_the_labelled_area_basis():
    recs = list(SquareYardsAdapter().parse(snap(page(APT, NO_PRICE, {"@type": "FAQPage"}))))
    assert len(recs) == 2
    f = recs[0].fields
    assert f["title"].startswith("2 BHK") and f["price"] == "₹ 6100000" and f["bhk"] == "2 BHK"
    assert (
        f["area"] == "569 sqft"
        and f["area_basis"] == "carpet"
        and f["locality"] == "Vaishnodevi Circle"
    )
    assert f["link"].endswith("/10847000")
    assert "9876543210" not in str(f) and "Ramesh" not in str(f) and "KISHOR" not in str(f)


def test_without_a_stated_price_or_basis_the_item_keeps_the_unlabelled_floor_size():
    f = next(iter(SquareYardsAdapter().parse(snap(page(NO_PRICE))))).fields
    assert "price" not in f and f["area"] == "3000 sqft" and f["area_basis"] == "unlabelled"


def test_discovery_follows_only_the_rel_next_link_and_hostile_bodies_never_raise():
    a = SquareYardsAdapter()
    nxt = "https://www.squareyards.com/sale/property-for-sale-in-ahmedabad?page=2"
    assert list(a.discover(snap(page(APT, nxt=nxt)))) == [nxt]
    assert list(a.discover(snap(page(APT)))) == []
    assert list(a.parse(snap("<html>" + "x" * 3_000_000))) == []
    assert list(a.parse(snap('<script type="application/ld+json">{not json</script>'))) == []


PROJECT = """<article class="project-card project single-box-conversion"><h2>3, 4 BHK Flats in<a href="https://www.squareyards.com/arvind-imperia-vastral-ahmedabad-npd-34504">Arvind Imperia</a>Vastral, Ahmedabad</h2>
<div class="unit-cards"><div class="unit-card"><div class="unit-card-body"><span class="unit-title">3 BHK 1338 Sq. Ft. Apartment</span>
<div class="unit-value avail-area" data-area="1338">1338</div><p class="unit-price">₹ 3.11 Cr</p></div></div>
<div class="unit-card"><div class="unit-card-body"><span class="unit-title">4 BHK 1832 Sq. Ft. Apartment</span>
<div class="unit-value avail-area" data-area="1832">1832</div><p class="unit-price">₹ 4.29 Cr</p></div></div></div></article>"""


def test_project_cards_give_one_priced_record_per_unit_with_the_project_locality():
    body = page(APT).replace("</body>", PROJECT + "</body>")
    recs = [
        r
        for r in SquareYardsAdapter().parse(snap(body))
        if r.fields.get("_source") == "project_unit"
    ]
    assert len(recs) == 2
    f = recs[0].fields
    assert (
        f["title"] == "Arvind Imperia - 3 BHK 1338 Sq. Ft. Apartment" and f["price"] == "₹ 3.11 Cr"
    )
    assert f["area"] == "1338 sqft" and f["area_basis"] == "unit_listed" and f["bhk"] == "3 BHK"
    assert f["locality"] == "Vastral" and f["link"].endswith("npd-34504")


def test_list_valued_types_and_object_valued_fields_never_break_the_page():
    listed = {
        **APT,
        "@type": ["Apartment", "Product"],
        "floorSize": {"@type": "QuantitativeValue", "value": 700},
        "numberOfRooms": {"x": 1},
    }
    junk = {"@type": ["Product", {"weird": 1}], "name": "x"}
    recs = list(SquareYardsAdapter().parse(snap(page(listed, junk, NO_PRICE))))
    assert len(recs) == 2  # the list-typed apartment and the plain one; the junk item is skipped
    assert all(
        "{" not in str(r.fields.get("area", "")) and "{" not in str(r.fields.get("bhk", ""))
        for r in recs
    )


def test_the_unit_in_the_link_slug_decides_the_area_unit_when_the_floor_size_matches_the_slug_number():
    yd = {
        **NO_PRICE,
        "floorSize": "160",
        "url": "https://www.squareyards.com/resale-4-bhk-160-sq-yd-villa-in-vesu/10848716",
    }
    sqm = {
        **NO_PRICE,
        "floorSize": "95",
        "url": "https://www.squareyards.com/resale-3-bhk-95-sq-m-apartment/10848717",
    }
    ft = {
        **NO_PRICE,
        "floorSize": "683",
        "url": "https://www.squareyards.com/resale-2-bhk-683-sq-ft-apartment/10848718",
    }
    other = {
        **NO_PRICE,
        "floorSize": "999",
        "url": "https://www.squareyards.com/resale-2-bhk-683-sq-ft-apartment/10848719",
    }  # number does not match the slug
    recs = {
        r.fields["link"].rsplit("/", 1)[-1]: r.fields
        for r in SquareYardsAdapter().parse(snap(page(yd, sqm, ft, other)))
    }
    assert recs["10848716"]["area"] == "160 sq yd" and recs["10848716"]["area_slug_unit"] == "sq-yd"
    assert recs["10848717"]["area"] == "95 sq m"
    assert recs["10848718"]["area"] == "683 sqft"
    assert recs["10848719"]["area"] == "999 sqft"  # no proof the unit applies: keep the old default


RENT_ITEM = {
    "@type": "Apartment",
    "name": "3 BHK Flat for Rent in Vijay Nagar, Ahmedabad",
    "address": {
        "@type": "PostalAddress",
        "streetAddress": "Vijay Nagar",
        "addressLocality": "Ahmedabad",
    },
    "numberOfRooms": "3",
    "floorSize": "2400",
    "url": "https://www.squareyards.com/rental-3-bhk-2400-sq-ft-apartment-in-vijay-nagar/10852249",
}


def rent_page(*, price="₹ 75,000 / Per Month", property_id="10852249", agent="Tejas Desai"):
    card = (
        f'<article class="listing-card" propertyid="{property_id}"><h2>3 BHK Flat for Rent in Vijay Nagar, Ahmedabad</h2>'
        f'<div class="listing-price">{price}</div><div class="agent">{agent}</div><button>Contact Agent</button></article>'
    )
    return page(RENT_ITEM).replace("</body>", card + "</body>")


def test_rent_price_comes_from_the_card_matched_by_listing_id_without_the_period_text():
    [record] = list(
        SquareYardsAdapter().parse(
            snap(rent_page(), "https://www.squareyards.com/rent/property-for-rent-in-ahmedabad")
        )
    )
    assert record.fields["price"] == "₹ 75,000"
    assert (
        record.fields["title"].startswith("3 BHK Flat for Rent") and record.fields["bhk"] == "3 BHK"
    )


def test_rent_card_agent_names_and_buttons_never_reach_the_record():
    [record] = list(
        SquareYardsAdapter().parse(
            snap(rent_page(), "https://www.squareyards.com/rent/property-for-rent-in-ahmedabad")
        )
    )
    assert (
        "tejas" not in repr(dict(record.fields)).lower()
        and "contact" not in repr(dict(record.fields)).lower()
    )


def test_a_card_for_a_different_listing_id_does_not_lend_its_price():
    [record] = list(
        SquareYardsAdapter().parse(
            snap(
                rent_page(property_id="99999999"),
                "https://www.squareyards.com/rent/property-for-rent-in-ahmedabad",
            )
        )
    )
    assert "price" not in record.fields


def test_a_sale_listing_keeps_its_asking_price_from_the_description():
    [record] = list(SquareYardsAdapter().parse(snap(page(APT))))
    assert record.fields["price"] == "₹ 6100000"


PROJECTS = Path(__file__).parent / "fixtures" / "adapters" / "squareyards_projects.html"
PROJECT_URL = "https://www.squareyards.com/new-projects-in-ahmedabad"


def project_records():
    return [
        r.fields
        for r in SquareYardsAdapter().parse(snap(PROJECTS.read_text(encoding="utf-8"), PROJECT_URL))
    ]


def test_each_project_configuration_is_a_record_with_its_own_price_area_and_bhk():
    records = project_records()
    assert len(records) == 8  # two projects, four configurations each
    first = records[0]
    assert first["title"] == "Arvind Imperia - 3 BHK"
    assert (first["price"], first["area"], first["bhk"]) == ("₹3.11 Cr", "1338 sqft", "3 BHK")
    assert first["area_basis"] == "unit_listed" and first["locality"] == "Vastral"
    assert [r["price"] for r in records[:4]] == ["₹3.11 Cr", "₹3.16 Cr", "₹4.29 Cr", "₹4.30 Cr"]
    assert [r["area"] for r in records[4:]] == ["1538 sqft", "1558 sqft", "2031 sqft", "2368 sqft"]


def test_project_level_facts_ride_on_every_configuration_record():
    first = project_records()[0]
    assert first["project_id"] == "345044" and first["project_name"] == "Arvind Imperia"
    assert (
        first["link"] == "https://www.squareyards.com/arvind-imperia-vastral-ahmedabad-npd-345044"
    )
    assert first["possession"] == "May 2031" and first["units_total"] == "122"
    assert first["starting_price"] == "₹ 3.11 Cr" and first["listing_kind"] == "new_project"
    assert (
        first["rera"].startswith("PR/GJ/AHMEDABAD/AHMEDABAD CITY")
        and "Possession" not in first["rera"]
    )


def test_project_cards_never_carry_lead_buttons_or_gallery_text():
    text = repr(project_records()).lower()
    for banned in ("call back", "brochure", "3d tour", "see on map", "connect"):
        assert banned not in text


def test_a_project_with_no_configurations_gives_one_project_level_record_with_its_starting_price():
    tile = (
        '<article class="dse-tile" aria-labelledby="dse-tile-1-title"><span class="project-name">Solo Heights</span>'
        '<span class="location-name">Satellite, Ahmedabad</span><p class="price-value">₹ 1.2 Cr</p>'
        '<a href="https://www.squareyards.com/solo-heights-satellite-ahmedabad-npd-1">p</a></article>'
    )
    [record] = [
        r.fields
        for r in SquareYardsAdapter().parse(snap(f"<html><body>{tile}</body></html>", PROJECT_URL))
    ]
    assert (
        record["title"] == "Solo Heights"
        and record["price"] == "₹ 1.2 Cr"
        and "area" not in record
        and record["project_id"] == "1"
    )


def test_the_next_page_of_projects_is_discovered_from_the_rel_next_link():
    nxt = list(
        SquareYardsAdapter().discover(snap(PROJECTS.read_text(encoding="utf-8"), PROJECT_URL))
    )
    assert nxt == ["https://www.squareyards.com/new-projects-in-ahmedabad?page=2"]


def test_both_project_link_styles_resolve_to_the_project_page_without_the_floor_plans_suffix():
    def tile(href):
        return (
            '<article class="dse-tile" aria-labelledby="dse-tile-229506-title"><span class="project-name">Adani Ambrosia</span>'
            f'<span class="location-name">Shela, Ahmedabad</span><p class="price-value">₹ 1.5 Cr</p><a href="{href}/floor-plans">f</a><a href="{href}">p</a></article>'
        )

    for href in (
        "/residential-property/adani-ambrosia/229506/project",
        "/adani-ambrosia-shela-ahmedabad-npd-229506",
    ):
        [record] = [
            r.fields
            for r in SquareYardsAdapter().parse(
                snap(f"<html><body>{tile(href)}</body></html>", PROJECT_URL)
            )
        ]
        assert record["link"] == f"https://www.squareyards.com{href}"


def test_construction_status_is_read_separately_from_the_possession_date():
    def tile(extra):
        return (
            '<article class="dse-tile" aria-labelledby="dse-tile-5-title"><span class="project-name">P</span>'
            f'<span class="location-name">Shela, Ahmedabad</span><strong>{extra}</strong><p class="price-value">₹ 1 Cr</p></article>'
        )

    def parse(extra):
        return next(
            iter(
                SquareYardsAdapter().parse(
                    snap(f"<html><body>{tile(extra)}</body></html>", PROJECT_URL)
                )
            )
        ).fields

    assert parse("Ready to Move")["status"] == "Ready to Move" and "possession" not in parse(
        "Ready to Move"
    )
    assert parse("Under Construction")["status"] == "Under Construction"
    assert (
        "status" not in parse("Possession May 2031")
        and parse("Possession May 2031")["possession"] == "May 2031"
    )


def test_price_on_request_stays_as_the_price_text_so_the_project_is_kept_but_is_not_a_starting_price():
    tile = (
        '<article class="dse-tile" aria-labelledby="dse-tile-9-title"><span class="project-name">Quiet Towers</span>'
        '<span class="location-name">Khatraj, Gandhinagar</span><p class="price-value">Price On Request</p></article>'
    )
    [record] = [
        r.fields
        for r in SquareYardsAdapter().parse(snap(f"<html><body>{tile}</body></html>", PROJECT_URL))
    ]
    assert record["price"] == "Price On Request" and "starting_price" not in record


def test_rent_prices_written_in_lakh_keep_their_unit_letters():
    for shown, expected in (
        ("₹ 1.5 L / Per Month", "₹ 1.5 L"),
        ("₹ 2 Lac / Per Month", "₹ 2 Lac"),
        ("₹ 75,000 / Per Month", "₹ 75,000"),
        ("₹ 40,000 Lease", "₹ 40,000"),
    ):
        [record] = list(
            SquareYardsAdapter().parse(
                snap(
                    rent_page(price=shown),
                    "https://www.squareyards.com/rent/property-for-rent-in-ahmedabad",
                )
            )
        )
        assert record.fields["price"] == expected, shown


def test_the_rera_number_is_only_the_registration_token_never_the_text_after_it():
    tile = (
        '<article class="dse-tile" aria-labelledby="dse-tile-7-title"><span class="project-name">Sample</span>'
        '<span class="location-name">Satellite, Ahmedabad</span><span>RERA: PR/GJ/AHMEDABAD/AHMEDABAD CITY/Ahmedabad Municipal Corporation/MAA02345/110518 '
        'Contact Developer Rahul Shah 98250 12345 Under Construction</span><p class="price-value">₹ 1 Cr</p></article>'
    )
    [record] = [
        r.fields
        for r in SquareYardsAdapter().parse(snap(f"<html><body>{tile}</body></html>", PROJECT_URL))
    ]
    assert (
        record["rera"]
        == "PR/GJ/AHMEDABAD/AHMEDABAD CITY/Ahmedabad Municipal Corporation/MAA02345/110518"
    )
    assert "rahul" not in repr(record).lower() and "98250" not in repr(record)
