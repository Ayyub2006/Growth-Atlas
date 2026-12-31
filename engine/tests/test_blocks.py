from pathlib import Path

import pytest

from atlas_engine.blocks import classify

FIXTURES = Path(__file__).parent / "fixtures" / "challenges"


def head(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()[:8192]


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (200, "ok"),
        (204, "ok"),
        (304, "not_modified"),
        (404, "not_found"),
        (410, "not_found"),
        (429, "rate_limited"),
        (401, "blocked"),
        (403, "blocked"),
        (406, "blocked"),
        (451, "blocked"),
        (500, "server_error"),
        (502, "server_error"),
        (418, "other"),
    ],
)
def test_status_classification(status, expected):
    assert classify(status, {}, b"<html>fine</html>") == expected


def test_cloudflare_challenge_with_200_is_blocked():
    assert classify(200, {}, head("cloudflare.html")) == "blocked"


def test_cloudflare_challenge_on_503_is_blocked_not_server_error():
    assert classify(503, {}, head("cloudflare.html")) == "blocked"


def test_perimeterx_interstitial_with_200_is_blocked():
    assert classify(200, {}, head("perimeterx.html")) == "blocked"


def test_thin_page_with_recaptcha_widget_is_blocked():
    assert classify(200, {}, head("recaptcha_small.html")) == "blocked"


def test_real_listing_page_with_footer_recaptcha_is_ok():
    assert classify(200, {}, head("listing_with_footer_recaptcha.html")) == "ok"


def test_cf_mitigated_header_is_blocked():
    assert classify(200, {"cf-mitigated": "challenge"}, b"<html></html>") == "blocked"


def test_markers_are_case_insensitive():
    assert classify(200, {}, b"<TITLE>JUST A MOMENT...</TITLE>") == "blocked"
