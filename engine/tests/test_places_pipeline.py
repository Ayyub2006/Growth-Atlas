from atlas_engine.places.pipeline import city_id, houssed_area, mb_area, split_locality, sy_area

CITIES = ("ahmedabad", "gandhinagar", "surat", "vadodara", "rajkot", "gift-city")


def test_a_locality_with_a_trailing_city_gives_the_area_and_the_city_the_source_claims():
    assert split_locality("Sargasan, Gandhinagar", CITIES) == ("Sargasan", "gj/gandhinagar")
    assert split_locality("GIFT City, Ahmedabad", CITIES) == ("GIFT City", "gj/ahmedabad")
    assert split_locality("Vaishnodevi Circle", CITIES) == ("Vaishnodevi Circle", None)
    assert split_locality("Gandhinagar", CITIES) == ("", "gj/gandhinagar")
    assert split_locality("", CITIES) == ("", None) and split_locality(None, CITIES) == ("", None)


def test_city_id_maps_a_url_city_slug_and_ignores_gift_city_which_is_an_area():
    assert (
        city_id("gandhinagar") == "gj/gandhinagar"
        and city_id("gift-city") is None
        and city_id(None) is None
    )


def test_area_names_come_out_of_each_sources_url_structure_with_the_city_the_url_files_them_under():
    assert houssed_area("https://houssed.com/gandhinagar-adalaj/sale/flats", CITIES) == (
        "gj/gandhinagar",
        "adalaj",
    )
    assert houssed_area("https://houssed.com/ahmedabad-adalaj/sale/flats?page=2", CITIES) == (
        "gj/ahmedabad",
        "adalaj",
    )
    assert houssed_area("https://houssed.com/gandhinagar/sale/flats", CITIES) is None
    assert sy_area("https://www.squareyards.com/property-rates/gift-city-ahmedabad", CITIES) == (
        "gj/ahmedabad",
        "gift-city",
    )
    assert sy_area("https://www.squareyards.com/property-rates/randesan-gandhinagar", CITIES) == (
        "gj/gandhinagar",
        "randesan",
    )
    assert sy_area("https://www.squareyards.com/property-rates/ahmedabad-central", CITIES) is None
    url = "https://www.magicbricks.com/Property-Rates-Trends/Multistorey-Apartment-rates-Zundal-in-Gandhinagar"
    assert mb_area(url, CITIES) == ("gj/gandhinagar", "Zundal")
    assert (
        mb_area(
            "https://www.magicbricks.com/Property-Rates-Trends/ALL-RESIDENTIAL-rates-in-Ahmedabad",
            CITIES,
        )
        is None
    )


def test_the_rera_number_names_the_real_city_from_its_taluka_or_district():
    from atlas_engine.places.pipeline import rera_city

    assert (
        rera_city("PR/GJ/GANDHINAGAR/GANDHINAGAR/AUDA/RAA10833/201022", CITIES) == "gj/gandhinagar"
    )
    assert (
        rera_city(
            "PR/GJ/AHMEDABAD/AHMEDABAD CITY/Ahmedabad Municipal Corporation/MAA02345/110518", CITIES
        )
        == "gj/ahmedabad"
    )
    assert rera_city("PR/GJ/AHMEDABAD/SANAND/AUDA/RAA1/1", ("ahmedabad", "sanand")) == "gj/sanand"
    assert rera_city("PR/GJ/SURAT/SURAT CITY/SUDA/RAA2/1", CITIES) == "gj/surat"
    assert rera_city("PR/GJ/NOWHERE/NOWHERE/X/1/1", CITIES) is None
    assert rera_city("not a rera number", CITIES) is None and rera_city(None, CITIES) is None


def test_a_trailing_state_name_after_the_city_does_not_hide_the_claimed_city():
    assert split_locality("Bopal, Ahmedabad, Gujarat", CITIES) == ("Bopal", "gj/ahmedabad")
    assert split_locality("Bopal, Gujarat", CITIES) == ("Bopal", None)
