from atlas_engine.formats.embedded import extract_embedded


def kinds(html: str) -> list[str]:
    return [e.kind for e in extract_embedded(html)]


def test_json_ld_and_graph_arrays_are_expanded():
    html = """<html><head><script type="application/ld+json">
    {"@context": "https://schema.org", "@graph": [{"@type": "Offer", "price": "8500000"},
    {"@type": "Place", "name": "Bopal"}]}</script></head></html>"""
    found = extract_embedded(html)
    assert [e.value["@type"] for e in found if e.kind == "json-ld"] == ["Offer", "Place"]


def test_a_json_ld_list_is_expanded_too():
    html = '<script type="application/ld+json">[{"@type":"A"},{"@type":"B"}]</script>'
    assert [e.value["@type"] for e in extract_embedded(html)] == ["A", "B"]


def test_next_data_is_extracted():
    html = '<script id="__NEXT_DATA__" type="application/json">{"props": {"listings": [1, 2]}}</script>'
    [found] = extract_embedded(html)
    assert found.kind == "next-data" and found.value["props"]["listings"] == [1, 2]


def test_nuxt_and_initial_state_objects_with_braces_in_strings():
    html = (
        '<script>window.__INITIAL_STATE__ = {"title": "a } tricky { string", "n": [1, 2, {"x": 3}]};'
        "</script><script>var other = 1;</script>"
    )
    [found] = extract_embedded(html)
    assert found.kind == "initial-state" and found.value["title"] == "a } tricky { string"


def test_open_graph_meta_is_collected_into_one_record():
    html = '<meta property="og:title" content="3 BHK Bopal"><meta property="og:price:amount" content="85">'
    [found] = extract_embedded(html)
    assert found.kind == "opengraph" and found.value == {
        "og:title": "3 BHK Bopal",
        "og:price:amount": "85",
    }


def test_malformed_json_ld_is_skipped_and_others_survive():
    html = (
        '<script type="application/ld+json">{ this is not json at all</script>'
        '<script type="application/ld+json">{"@type": "Good"}</script>'
    )
    assert [e.value for e in extract_embedded(html) if e.value] == [{"@type": "Good"}]


def test_an_enormous_script_is_ignored():
    html = '<script type="application/ld+json">{"a": "' + "x" * 3_000_000 + '"}</script>'
    assert extract_embedded(html) == []


def test_not_html_never_raises():
    for junk in ("", "\x00", "<<<<", "{'a': 1}", "<script"):
        assert isinstance(extract_embedded(junk), list)


def test_the_number_of_items_is_capped():
    scripts = "".join(
        f'<script type="application/ld+json">{{"n": {i}}}</script>' for i in range(200)
    )
    assert len(extract_embedded(scripts)) <= 50
