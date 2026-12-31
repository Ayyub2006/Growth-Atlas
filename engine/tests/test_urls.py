import pytest

from atlas_engine.urls import canonicalize, url_fingerprint


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("HTTPS://Example.COM/Path/Case?b=2&a=1#frag", "https://example.com/Path/Case?a=1&b=2"),
        ("https://example.com:443/x?utm_source=a&id=7&gclid=z", "https://example.com/x?id=7"),
        ("http://example.com:80/", "http://example.com/"),
        ("https://example.com", "https://example.com/"),
        ("https://example.com/a?q=%E0%AA%97", "https://example.com/a?q=%E0%AA%97"),
    ],
)
def test_canonicalize(raw, expected):
    assert canonicalize(raw) == expected


def test_http_and_https_have_distinct_fingerprints():
    assert url_fingerprint("http://example.com/a") != url_fingerprint("https://example.com/a")


def test_fingerprint_ignores_tracking_and_order_but_not_path_case():
    a = url_fingerprint("https://example.com/A?x=1&y=2&utm_medium=m")
    assert a == url_fingerprint("https://EXAMPLE.com/A?y=2&x=1")
    assert a != url_fingerprint("https://example.com/a?x=1&y=2")


def test_non_http_schemes_are_rejected():
    with pytest.raises(ValueError):
        canonicalize("javascript:alert(1)")
    with pytest.raises(ValueError):
        canonicalize("file:///etc/passwd")
