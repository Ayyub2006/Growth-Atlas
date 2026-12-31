from datetime import UTC, datetime
from pathlib import Path

from atlas_engine.adapters.base import ParsedSnapshot
from atlas_engine.adapters.houssed_cards import HoussedAdapter

FIXTURE = Path(__file__).parent / "fixtures" / "adapters" / "houssed_flats.html"
URL = "https://houssed.com/gandhinagar/sale/flats"


def snap(body: str | None = None, url: str = URL) -> ParsedSnapshot:
    text = FIXTURE.read_text(encoding="utf-8") if body is None else body
    return ParsedSnapshot(
        "houssed",
        url,
        200,
        text.encode(),
        "text/html",
        "sha",
        datetime(2026, 11, 26, tzinfo=UTC),
        "html",
    )


def test_each_project_card_gives_name_locality_labelled_values_price_range_and_link():
    records = list(HoussedAdapter().parse(snap()))
    assert len(records) == 2
    first = records[0].fields
    assert first["title"] == "Avyaan Harmony"
    assert first["locality"] == "Sargasan, Gandhinagar"
    assert first["bhk"] == "3 BHK"
    assert first["property_type"] == "Flat"
    assert first["area"] == "870 - 875 Sq Ft" and first["area_basis"] == "carpet"
    assert first["possession"] == "30-Dec-2032"
    assert first["price"] == "₹ 90 Lakh - ₹ 95 Lakh"
    assert first["link"] == "https://houssed.com/gandhinagar/avyaan-infra/avyaan-harmony-163263"
    assert records[0].kind == "listing_card"


def test_contact_buttons_and_images_never_reach_the_record():
    text = repr([dict(r.fields) for r in HoussedAdapter().parse(snap())]).lower()
    for banned in ("connect now", "call back", "imgcdn", "phone", "whatsapp"):
        assert banned not in text


def test_next_page_follows_the_page_number_until_the_total_is_reached():
    adapter = HoussedAdapter()
    assert list(adapter.discover(snap())) == ["https://houssed.com/gandhinagar/sale/flats?page=2"]
    page90 = snap(url="https://houssed.com/gandhinagar/sale/flats?page=90")
    assert list(adapter.discover(page90)) == ["https://houssed.com/gandhinagar/sale/flats?page=91"]
    last = snap(
        url="https://houssed.com/gandhinagar/sale/flats?page=91"
    )  # 907 properties, 10 per page: 91 pages
    assert list(adapter.discover(last)) == []


def test_a_page_with_no_cards_has_no_next_page_and_no_records():
    empty = snap(
        "<html><body><p>907 properties</p></body></html>",
        "https://houssed.com/gandhinagar/sale/flats?page=5",
    )
    adapter = HoussedAdapter()
    assert list(adapter.parse(empty)) == [] and list(adapter.discover(empty)) == []


def test_seeds_come_from_the_config():
    class Src:
        seeds = ("https://houssed.com/ahmedabad/sale/flats",)

    assert list(HoussedAdapter().seeds(Src())) == ["https://houssed.com/ahmedabad/sale/flats"]


def card(label: str, value: str) -> str:
    return (
        '<html><body><p>12 properties</p><article class="app-card"><h2>Aaryan Eva</h2><span class="truncate">Koba, Gandhinagar</span>'
        f'<div><p class="text-xs">{label}</p><p class="lead">{value}</p></div><p class="x">₹ 1.3 Cr - ₹ 1.35 Cr</p>'
        '<a href="/gandhinagar/x/aaryan-eva-1">v</a></article></body></html>'
    )


def test_super_built_up_and_plain_area_labels_set_their_own_area_basis():
    adapter = HoussedAdapter()
    sbu = next(iter(adapter.parse(snap(card("Super Built-Up", "3095 - 3100 Sq Ft"))))).fields
    assert sbu["area"] == "3095 - 3100 Sq Ft" and sbu["area_basis"] == "super_built_up"
    plain = next(iter(adapter.parse(snap(card("Area", "1200 Sq Ft"))))).fields
    assert plain["area"] == "1200 Sq Ft" and plain["area_basis"] == "unlabelled"
    carpet = next(iter(adapter.parse(snap(card("Carpet Area", "870 Sq Ft"))))).fields
    assert carpet["area_basis"] == "carpet"


def test_next_page_keeps_repeated_and_encoded_query_parameters():
    adapter = HoussedAdapter()
    url = "https://houssed.com/gandhinagar/sale/flats?bhk=2&bhk=3&q=a%26b"
    [nxt] = list(adapter.discover(snap(url=url)))
    assert nxt.count("bhk=") == 2 and "q=a%26b" in nxt and nxt.endswith("page=2")


def test_only_http_links_on_the_same_site_are_stored_and_a_phone_link_is_never_the_link():
    chat = '<a href="https://api.whatsapp.com/send/?phone=919825012345">chat</a>'
    page = card("Carpet Area", "870 Sq Ft").replace(
        '<a href="/gandhinagar/x/aaryan-eva-1">v</a>',
        chat + '<a href="/gandhinagar/x/aaryan-eva-1">v</a>',
    )
    fields = next(iter(HoussedAdapter().parse(snap(page)))).fields
    assert fields[
        "link"
    ] == "https://houssed.com/gandhinagar/x/aaryan-eva-1" and "919825012345" not in repr(fields)
    only_chat = card("Carpet Area", "870 Sq Ft").replace(
        '<a href="/gandhinagar/x/aaryan-eva-1">v</a>', chat
    )
    assert "link" not in next(iter(HoussedAdapter().parse(snap(only_chat)))).fields


def test_a_stray_small_count_does_not_end_pagination_and_an_absurd_total_is_capped():
    page = (
        "<html><body><p>3 properties similar</p><p>907 properties</p>"
        + FIXTURE.read_text(encoding="utf-8").split("<main>")[1].split("</main>")[0]
        + "</body></html>"
    )
    assert list(HoussedAdapter().discover(snap(page))) != []
    huge = page.replace("907 properties", "99999999 properties")
    far = snap(huge, "https://houssed.com/gandhinagar/sale/flats?page=5001")
    assert list(HoussedAdapter().discover(far)) == []
