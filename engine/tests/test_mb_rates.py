import pytest

from atlas_engine.reference.mb_rates import parse_city_page, parse_locality_page

CITY = (
    "<html><body><h1>Property Rates in Gandhinagar</h1>Jul-Sep 2026Compare Locality Prices"
    "<div>Zundal₹3,495-4,908 /sqftAVERAGE ₹/SQFT₹4,202+4%Q-o-Q"
    '<a href="https://www.magicbricks.com/Property-Rates-Trends/Multistorey-Apartment-rates-Zundal-in-Gandhinagar">View trends</a></div>'
    "<div>Gandhinagar₹3,609-4,995 /sqftAVERAGE ₹/SQFT₹4,302-3%Q-o-Q"
    '<a href="https://www.magicbricks.com/Property-Rates-Trends/Multistorey-Apartment-rates-Gandhinagar-in-Gandhinagar">View trends</a></div>'
    '<footer><a href="https://www.magicbricks.com/Property-Rates-Trends/Multistorey-Apartment-rates-Kudasan-in-Gandhinagar">Property Rates in Kudasan</a></footer>'
    "</body></html>"
)
LOCALITY = (
    "<html><body>"
    '<script>x={"quarterValues":["Jul-Sep\'25","Oct-Dec\'25"],"averageRangeValues":[3823,3853],"quarterValuesSecondLast":"Oct-Dec\'25",'
    '"quarterValuesMob":["3/2025","4/2025"],"pu":"/Sq-ft","localityData":{"nRt":2},"lowerRangeValues":[3313,3319],'
    '"upperRangeValues":[4334,4387],"quarterValuesLast":"Oct-Dec\'25","lastUpdateValue":"Oct-2026"},"propType":"Property",'
    '"tabsData":{"10002":[{"id":10002,"desc":"Multistorey Apartment","pu":"/Sq-ft","sale":{"avg":"4202","qoq":"4%","up":true},'
    '"rent":null,"comparativeData":{"avg":"4202","avgqoq":"4%","minqoq":"2%","maxqoq":"6%","minprice":"3495","maxprice":"4908"}}],'
    '"10000":[{"id":10000,"desc":"Residential Plot","pu":"/Sq-ft","sale":{"avg":"5100","qoq":"-1%","up":false},"rent":null,'
    '"comparativeData":{"avg":"5100","avgqoq":"-1%","minqoq":"0%","maxqoq":"-2%","minprice":"4000","maxprice":"6000"}}]}'
    "</script></body></html>"
)


def test_city_cards_give_locality_range_average_change_period_and_trend_link():
    rows = parse_city_page(CITY)
    assert [r["locality"] for r in rows] == ["Zundal", "Gandhinagar"]
    first = rows[0]
    assert (first["low"], first["high"], first["avg"], first["qoq_pct"]) == (3495, 4908, 4202, 4.0)
    assert first["period"] == "Jul-Sep 2026" and first["city"] == "Gandhinagar"
    assert first["trend_url"].endswith("Multistorey-Apartment-rates-Zundal-in-Gandhinagar")
    assert rows[1]["qoq_pct"] == -3.0


def test_footer_and_navigation_links_to_other_localities_are_not_card_links():
    assert len(parse_city_page(CITY)) == 2


def test_city_page_where_cards_and_links_do_not_line_up_is_rejected_loudly():
    with pytest.raises(ValueError):
        parse_city_page(
            CITY.replace(
                '<a href="https://www.magicbricks.com/Property-Rates-Trends/Multistorey-Apartment-rates-Gandhinagar-in-Gandhinagar">View trends</a>',
                "",
            )
        )


def test_locality_page_gives_the_quarter_series_and_each_property_types_current_rates():
    out = parse_locality_page(LOCALITY)
    assert out["series"] == [
        {"quarter": "Jul-Sep'25", "avg": 3823, "low": 3313, "high": 4334},
        {"quarter": "Oct-Dec'25", "avg": 3853, "low": 3319, "high": 4387},
    ]
    types = {t["property_type"]: t for t in out["types"]}
    assert (
        types["Multistorey Apartment"]["avg"] == 4202
        and types["Multistorey Apartment"]["qoq_pct"] == 4.0
    )
    assert (
        types["Residential Plot"]["qoq_pct"] == -1.0 and types["Residential Plot"]["high"] == 6000
    )


def test_a_page_without_the_embedded_data_gives_nothing_rather_than_guessing():
    assert parse_locality_page("<html><body>nothing here</body></html>") == {
        "series": [],
        "types": [],
    }
