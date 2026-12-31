import re

from atlas_engine.mb_seeds import allow_pattern, apply_generated_block, classify

CITIES = ("ahmedabad", "gandhinagar", "surat")


def test_each_listing_type_page_belongs_to_the_source_that_stores_that_kind_of_listing():
    assert classify("flats-in-koba-gandhinagar-for-sale-pppfs") == "magicbricks"
    assert classify("villa-for-sale-in-gandhinagar-pppfs") == "magicbricks"
    assert classify("agricultural-land-for-sale-in-sanand-ahmedabad-pppfs") == "magicbricks"
    assert classify("shops-for-sale-in-gandhinagar-pppfs") == "magicbricks_commercial"
    assert classify("industrial-shed-for-sale-in-ahmedabad-pppfs") == "magicbricks_commercial"
    assert classify("flats-for-rent-in-koba-gandhinagar-pppfr") == "magicbricks_rent"
    assert classify("pg-in-gandhinagar-pppfr") == "magicbricks_rent"
    assert classify("industrial-land-for-rent-in-ahmedabad-pppfr") == "magicbricks_rent"


def test_filtered_views_of_the_same_listings_and_aggregate_pages_are_not_listing_types():
    for slug in (
        "3-bhk-flats-in-gandhinagar-for-sale-pppfs",
        "ready-to-move-flats-in-gandhinagar-pppfs",
        "luxury-apartments-in-gandhinagar-pppfs",
        "corner-plots-land-for-sale-in-gandhinagar-pppfs",
        "owner-property-for-sale-in-gandhinagar-pppfs",
        "resale-flats-in-koba-gandhinagar-pppfs",
        "property-for-sale-in-gandhinagar-pppfs",
        "furnished-flats-for-rent-in-gandhinagar-pppfr",
        "flats-on-rent-without-brokerage-in-gandhinagar-pppfr",
    ):
        assert classify(slug) is None, slug


def test_the_allow_pattern_accepts_locality_pages_of_the_sources_families_in_listed_cities_only():
    sale = re.compile(allow_pattern("magicbricks", CITIES))
    assert sale.search("/flats-in-koba-gandhinagar-for-sale-pppfs") and sale.search(
        "/flats-in-koba-gandhinagar-for-sale-pppfs/page-12"
    )
    assert sale.search("/independent-house-for-sale-in-gandhinagar-pppfs") and sale.search(
        "/villa-for-sale-in-new-vastral-ahmedabad-pppfs"
    )
    assert not sale.search("/flats-in-mumbai-for-sale-pppfs") and not sale.search(
        "/shops-for-sale-in-gandhinagar-pppfs"
    )
    assert not sale.search("/3-bhk-flats-in-gandhinagar-for-sale-pppfs")
    rent = re.compile(allow_pattern("magicbricks_rent", CITIES))
    assert rent.search("/pg-in-sargasan-gandhinagar-pppfr") and not rent.search(
        "/flats-in-koba-gandhinagar-for-sale-pppfs"
    )


def test_the_generated_seed_block_is_replaced_in_place_and_idempotent_and_leaves_hand_written_seeds_alone():
    yaml_text = 'id: x\nseeds:\n  - "https://a/one"\noptions:\n  item: card\n'
    once = apply_generated_block(yaml_text, ["https://a/two", "https://a/three"])
    assert (
        '  - "https://a/one"' in once
        and "https://a/two" in once
        and once.index("https://a/three") < once.index("options:")
    )
    twice = apply_generated_block(once, ["https://a/four"])
    assert (
        "https://a/two" not in twice
        and "https://a/four" in twice
        and twice.count("BEGIN generated seeds") == 1
    )
    assert apply_generated_block(twice, ["https://a/four"]) == twice


def test_the_allow_pattern_works_on_full_urls_the_way_the_engine_applies_it():
    from atlas_engine.config import SourceConfig, url_in_scope  # noqa: F401 - the engine's own scope check

    pattern = re.compile(allow_pattern("magicbricks", CITIES))
    assert pattern.search("https://www.magicbricks.com/flats-in-koba-gandhinagar-for-sale-pppfs")
    assert pattern.search(
        "https://www.magicbricks.com/flats-in-koba-gandhinagar-for-sale-pppfs/page-3"
    )
    assert not pattern.search("https://www.magicbricks.com/flats-in-mumbai-for-sale-pppfs")
