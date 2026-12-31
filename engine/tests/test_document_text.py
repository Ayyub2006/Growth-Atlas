from atlas_engine.reference.document_text import html_sections


def test_html_text_is_split_into_headed_sections_without_scripts_or_navigation():
    html = """<html><body><nav>Home About</nav><script>var x=1;</script><h1>Ahmedabad Metro</h1><p>Phase 1 is 40 km.</p><p>It opened in 2022.</p>
    <h2>Phase 2</h2><p>Gandhinagar link, 28 km.</p><style>.a{}</style><footer>Copyright</footer></body></html>"""
    sections = html_sections(html)
    assert sections == [
        ("Ahmedabad Metro", "Phase 1 is 40 km. It opened in 2022."),
        ("Phase 2", "Gandhinagar link, 28 km."),
    ]


def test_empty_and_hostile_html_gives_no_sections_and_never_raises():
    assert html_sections("") == []
    assert html_sections("<html><body>" + "<p>x</p>" * 100000 + "</body></html>")[0][0] == ""


def test_pages_that_keep_text_in_plain_divs_fall_back_to_the_body_text():
    assert html_sections(
        "<html><body><div>All-India House Price Index rose 1.1 per cent.</div></body></html>"
    ) == [("", "All-India House Price Index rose 1.1 per cent.")]
