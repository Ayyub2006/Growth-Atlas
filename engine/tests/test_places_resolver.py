from atlas_engine.places.resolver import Alias, Link, Place, PlaceIndex

PLACES = [
    Place("gj", "Gujarat", "state", None),
    Place("gj/ahmedabad", "Ahmedabad", "city", "gj"),
    Place("gj/gandhinagar", "Gandhinagar", "city", "gj"),
    Place("gj/surat", "Surat", "city", "gj"),
    Place("gj/gandhinagar/gift-city", "GIFT City", "area", "gj/gandhinagar"),
    Place("gj/gandhinagar/kudasan", "Kudasan", "area", "gj/gandhinagar"),
    Place("gj/gandhinagar/adalaj", "Adalaj", "area", "gj/gandhinagar"),
    Place("gj/ahmedabad/ram-nagar", "Ram Nagar", "area", "gj/ahmedabad"),
    Place("gj/surat/ram-nagar", "Ram Nagar", "area", "gj/surat"),
]
ALIASES = [
    Alias("ahmedabad", "gj/ahmedabad"),
    Alias("gandhinagar", "gj/gandhinagar"),
    Alias("surat", "gj/surat"),
    Alias("gift city", "gj/gandhinagar/gift-city"),
    Alias("gujarat international finance tec city", "gj/gandhinagar/gift-city"),
    Alias("kudasan", "gj/gandhinagar/kudasan"),
    Alias("adalaj", "gj/gandhinagar/adalaj"),
    Alias("ram nagar", "gj/ahmedabad/ram-nagar"),
    Alias("ram nagar", "gj/surat/ram-nagar"),
]
LINKS = [
    Link("gj/gandhinagar/adalaj", "gj/ahmedabad", "listed_under"),
    Link("gj/ahmedabad", "gj/gandhinagar", "adjacent"),
    Link("gj/gandhinagar", "gj/ahmedabad", "adjacent"),
]
INDEX = PlaceIndex(PLACES, ALIASES, LINKS)


def test_a_known_area_in_its_own_city_resolves_with_no_claim():
    result = INDEX.resolve(["Kudasan"], city_hint="gj/gandhinagar")
    assert result.place_id == "gj/gandhinagar/kudasan" and result.method == "exact"
    assert result.claimed_ids == () and not result.ambiguous


def test_gift_city_filed_under_ahmedabad_still_resolves_to_gift_city_and_keeps_the_claim():
    result = INDEX.resolve(["GIFT City"], city_hint="gj/ahmedabad")
    assert result.place_id == "gj/gandhinagar/gift-city"
    assert result.claimed_ids == ("gj/ahmedabad",) and "parent_mismatch" in result.notes
    assert INDEX.ancestors("gj/gandhinagar/gift-city") == ["gj/gandhinagar", "gj"]


def test_gift_city_under_its_real_parent_has_no_claim_and_the_long_name_also_works():
    assert INDEX.resolve(["GIFT City"], city_hint="gj/gandhinagar").claimed_ids == ()
    assert (
        INDEX.resolve(["Gujarat International Finance Tec-City"], city_hint=None).place_id
        == "gj/gandhinagar/gift-city"
    )


def test_a_known_alternate_filing_city_is_expected_not_a_mismatch():
    result = INDEX.resolve(["Adalaj"], city_hint="gj/ahmedabad")
    assert result.place_id == "gj/gandhinagar/adalaj" and result.claimed_ids == ("gj/ahmedabad",)
    assert "parent_mismatch" not in result.notes and "listed_under_expected" in result.notes


def test_the_same_name_in_two_cities_is_split_by_the_sources_city_or_flagged_ambiguous():
    assert INDEX.resolve(["Ram Nagar"], city_hint="gj/surat").place_id == "gj/surat/ram-nagar"
    assert (
        INDEX.resolve(["Ram Nagar"], city_hint="gj/ahmedabad").place_id == "gj/ahmedabad/ram-nagar"
    )
    unknown = INDEX.resolve(["Ram Nagar"], city_hint=None)
    assert unknown.place_id is None and unknown.ambiguous
    assert set(unknown.candidates) == {"gj/ahmedabad/ram-nagar", "gj/surat/ram-nagar"}


def test_the_most_specific_place_in_a_title_wins_over_the_city_named_beside_it():
    result = INDEX.resolve(
        ["3 BHK Flat for sale in Kudasan, Gandhinagar"], city_hint="gj/gandhinagar"
    )
    assert result.place_id == "gj/gandhinagar/kudasan" and result.method == "contained"


def test_a_city_name_alone_resolves_to_the_city_and_an_unknown_area_falls_back_to_the_city():
    assert INDEX.resolve(["Gandhinagar"], city_hint="gj/gandhinagar").place_id == "gj/gandhinagar"
    fallback = INDEX.resolve(["Some Unknown Colony"], city_hint="gj/gandhinagar")
    assert (
        fallback.place_id == "gj/gandhinagar"
        and fallback.method == "city_only"
        and fallback.score < 80
    )


def test_nothing_known_and_no_city_gives_no_place_and_never_raises():
    assert INDEX.resolve(["Some Unknown Colony"], city_hint=None).place_id is None
    assert INDEX.resolve([None, "", 12345], city_hint=None).place_id is None  # type: ignore[list-item]


def test_roll_up_lists_the_canonical_place_its_ancestors_and_the_claimed_city_once_each():
    rows = INDEX.roll_up(INDEX.resolve(["GIFT City"], city_hint="gj/ahmedabad"))
    assert rows == [
        ("gj/gandhinagar/gift-city", "canonical"),
        ("gj/gandhinagar", "ancestor"),
        ("gj", "ancestor"),
        ("gj/ahmedabad", "claimed"),
    ]


ADJ_PLACES = [
    *PLACES,
    Place("gj/sanand", "Sanand", "city", "gj/ahmedabad"),
    Place("gj/bhavnagar", "Bhavnagar", "city", "gj"),
    Place("gj/ahmedabad/gurukul", "Gurukul", "area", "gj/ahmedabad"),
]
ADJ_ALIASES = [
    *ALIASES,
    Alias("sanand", "gj/sanand"),
    Alias("bhavnagar", "gj/bhavnagar"),
    Alias("gurukul", "gj/ahmedabad/gurukul"),
]
ADJ_LINKS = LINKS
ADJ = PlaceIndex(ADJ_PLACES, ADJ_ALIASES, ADJ_LINKS)


def test_a_name_filed_under_a_far_city_is_a_different_place_not_a_mismatch():
    far = ADJ.resolve(["Gurukul"], city_hint="gj/bhavnagar")
    assert (
        far.place_id == "gj/bhavnagar"
        and far.method == "city_only"
        and "same_name_other_city" in far.notes
    )
    assert far.candidates == ("gj/ahmedabad/gurukul",) and far.claimed_ids == ()


def test_a_name_filed_under_an_adjacent_city_stays_the_place_with_the_claim_recorded():
    near = ADJ.resolve(["Gurukul"], city_hint="gj/gandhinagar")
    assert (
        near.place_id == "gj/ahmedabad/gurukul"
        and near.claimed_ids == ("gj/gandhinagar",)
        and "parent_mismatch" in near.notes
    )


def test_a_district_name_on_a_town_page_resolves_to_the_town():
    result = ADJ.resolve(["Ahmedabad"], city_hint="gj/sanand")
    assert (
        result.place_id == "gj/sanand"
        and result.method == "city_only"
        and "text_names_parent_city" in result.notes
    )
    assert ADJ.resolve(["Gandhinagar"], city_hint="gj/ahmedabad").place_id == "gj/gandhinagar"


HOMONYM_PLACES = [
    *ADJ_PLACES,
    Place("gj/ahmedabad/naroda", "Naroda", "area", "gj/ahmedabad"),
    Place("gj/surat/vasant-vihar", "Vasant Vihar", "area", "gj/surat"),
]
HOMONYM_ALIASES = [
    *ADJ_ALIASES,
    Alias("naroda", "gj/ahmedabad/naroda"),
    Alias("vasant vihar", "gj/surat/vasant-vihar"),
]
HOMONYM = PlaceIndex(HOMONYM_PLACES, HOMONYM_ALIASES, LINKS)


def test_a_longer_name_that_belongs_to_a_far_city_does_not_beat_the_area_that_fits_the_sources_city():
    title = "2 BHK Flat for Sale in Vasant Vihar 2, Naroda, Ahmedabad"
    result = HOMONYM.resolve(["Naroda", title], city_hint="gj/ahmedabad")
    assert result.place_id == "gj/ahmedabad/naroda" and result.claimed_ids == ()
    assert HOMONYM.resolve([title], city_hint="gj/ahmedabad").place_id == "gj/ahmedabad/naroda"


def test_the_structured_locality_beats_free_text_when_both_fit_the_city():
    other = HOMONYM.resolve(["Naroda", "Flat in Kudasan"], city_hint="gj/ahmedabad")
    assert other.place_id == "gj/ahmedabad/naroda"


REVIEW_PLACES = [
    *HOMONYM_PLACES,
    Place("gj/ahmedabad/thaltej", "Thaltej", "area", "gj/ahmedabad"),
    Place("gj/ahmedabad/anand-nagar", "Anand Nagar", "area", "gj/ahmedabad"),
    Place("gj/surat/anand-nagar", "Anand Nagar", "area", "gj/surat"),
]
REVIEW_ALIASES = [
    *HOMONYM_ALIASES,
    Alias("gujarat", "gj"),
    Alias("thaltej", "gj/ahmedabad/thaltej"),
    Alias("anand nagar", "gj/ahmedabad/anand-nagar", "gj/ahmedabad"),
    Alias("anand nagar", "gj/surat/anand-nagar", "gj/surat"),
]
REVIEW = PlaceIndex(REVIEW_PLACES, REVIEW_ALIASES, LINKS)


def test_a_state_named_in_the_text_never_becomes_the_place_the_sources_city_wins():
    result = REVIEW.resolve(["Gujarat"], city_hint="gj/gandhinagar")
    assert (
        result.place_id == "gj/gandhinagar"
        and result.method == "city_only"
        and "text_names_wider_place" in result.notes
    )
    assert REVIEW.resolve(["Gujarat"], city_hint=None).place_id == "gj"


def test_the_structured_locality_beats_a_title_mention_when_both_plausibly_belong_to_the_sources_area():
    result = REVIEW.resolve(
        ["Thaltej", "Flat near Kudasan"], city_hint="gj/gandhinagar"
    )  # Thaltej: adjacent city, Kudasan: own city
    assert result.place_id == "gj/ahmedabad/thaltej" and result.claimed_ids == ("gj/gandhinagar",)


def test_a_city_scoped_name_with_no_city_hint_is_ambiguous_not_silently_unmatched():
    result = REVIEW.resolve(["Anand Nagar"], city_hint=None)
    assert result.place_id is None and result.ambiguous
    assert set(result.candidates) == {"gj/ahmedabad/anand-nagar", "gj/surat/anand-nagar"}


def test_an_ambiguous_area_is_not_replaced_by_a_city_found_in_the_title():
    result = REVIEW.resolve(["Anand Nagar", "2 BHK Flat in Ahmedabad"], city_hint=None)
    assert result.place_id is None and result.ambiguous
