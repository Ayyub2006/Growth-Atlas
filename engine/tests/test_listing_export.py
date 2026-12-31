import pytest

from atlas_engine.listing_export import city_from_url, listing_segment, property_type


@pytest.mark.parametrize(
    ("url", "city"),
    [
        ("https://www.magicbricks.com/flats-in-surat-for-sale-pppfs/page-3", "surat"),
        (
            "https://www.magicbricks.com/independent-house-for-sale-in-gandhinagar-pppfs",
            "gandhinagar",
        ),
        ("https://www.magicbricks.com/commercial-land-for-sale-in-gift-city-pppfs", "gift-city"),
        (
            "https://www.squareyards.com/sale/property-for-sale-in-anand-nagar-ahmedabad?page=2",
            "ahmedabad",
        ),
        ("https://www.squareyards.com/sale/property-for-sale-in-satellite-ahmedabad", "ahmedabad"),
        ("https://www.proptiger.com/vadodara-real-estate", "vadodara"),
        ("https://www.indiaproperty.com/rajkot-plots-land-sale-page-4", "rajkot"),
        ("https://www.example.com/mumbai", None),
    ],
)
def test_the_city_is_the_rightmost_gujarat_city_in_the_url_path(url, city):
    assert city_from_url(url) == city


@pytest.mark.parametrize(
    ("title", "kind"),
    [
        ("3 BHK Flat for Sale in Bopal", "flat"),
        ("4 BHK House for Rent in Satellite", "house"),
        ("3 BHK Independent Villa/Villament for Sale in Ghuma", "house"),
        ("Residential Land / Plot for Sale in Sanand", "plot"),
        ("Commercial / Industrial Land for Sale in Vahelal", "commercial_land"),
        ("Office Space for rent in Sarkhej", "office"),
        ("Warehouse/ Godown for Sale in Nava Vadaj", "warehouse"),
        ("Arvind Imperia - 3 BHK 1338 Sq. Ft. Apartment", "flat"),
        ("something else", "other"),
    ],
)
def test_property_type_comes_from_the_title(title, kind):
    assert property_type(title) == kind


def test_segment_and_listing_type_follow_the_source():
    assert listing_segment("magicbricks_rent", "office") == ("rent", "commercial")
    assert listing_segment("magicbricks_rent", "flat") == ("rent", "residential")
    assert listing_segment("magicbricks_commercial", "office") == ("sale", "commercial")
    assert listing_segment("magicbricks", "plot") == ("sale", "residential")
    assert listing_segment("squareyards", "flat") == ("sale", "residential")


def test_listing_ids_come_from_the_link_in_each_sites_own_form():
    from atlas_engine.listing_export import listing_id

    mb = "/propertyDetails/3-BHK-1811-Sq-ft-Multistorey-Apartment-FOR-Sale-Bamroli-in-Surat&id=4d423837353039343733"
    assert listing_id("magicbricks", mb) == ("4d423837353039343733", "MB87509473")
    assert listing_id("magicbricks_rent", mb)[1] == "MB87509473"
    assert listing_id(
        "squareyards",
        "https://www.squareyards.com/resale-2-bhk-683-sq-ft-apartment-in-vesu/10847000",
    ) == ("10847000", "10847000")
    assert listing_id("indiaproperty", "https://www.indiaproperty.com/li7068459") == (
        "li7068459",
        "7068459",
    )
    assert listing_id("proptiger", "/ahmedabad/bopal/kavisha-the-masterpiece-3528298") == (
        "3528298",
        "3528298",
    )
    assert listing_id("magicbricks", None) == (None, None)


def test_the_area_in_the_link_slug_keeps_its_own_unit_and_converts_to_sqft():
    from atlas_engine.listing_export import slug_area

    assert slug_area(
        "/propertyDetails/3-BHK-1811-Sq-ft-Multistorey-Apartment-FOR-Sale-X&id=aa"
    ) == ("1811", "sq-ft", "1811")
    assert slug_area(
        "https://www.squareyards.com/resale-4-bhk-160-sq-yd-villa-in-vesu/10848716"
    ) == ("160", "sq-yd", "1440")
    assert slug_area("https://www.squareyards.com/resale-3-bhk-95-sq-m-apartment/1") == (
        "95",
        "sq-m",
        "1022.6",
    )
    assert slug_area("https://www.indiaproperty.com/li7068459") == (None, None, None)


def test_locality_falls_back_to_the_title_without_the_trailing_city():
    from atlas_engine.listing_export import locality_from_title

    assert locality_from_title("Commercial / Industrial Land for Sale in Vahelal") == "Vahelal"
    assert (
        locality_from_title("Office Space for rent in Sarkhej Gandhinagar Highway Ahmedabad")
        == "Sarkhej Gandhinagar Highway"
    )
    assert locality_from_title("2 BHK Flat for Sale in Bopal, Ahmedabad") == "Bopal"
    assert locality_from_title("no place here") is None


def test_square_yards_project_links_give_the_project_id():
    from atlas_engine.listing_export import listing_id

    assert listing_id(
        "squareyards", "https://www.squareyards.com/arvind-imperia-vastral-ahmedabad-npd-34504"
    ) == ("34504", "34504")


def test_square_yards_project_pages_with_a_trailing_project_segment_give_the_project_id():
    from atlas_engine.listing_export import listing_id

    assert listing_id(
        "squareyards",
        "https://www.squareyards.com/surat-residential-property/aditya-vrundavan-heights/312839/project",
    ) == ("312839", "312839")
