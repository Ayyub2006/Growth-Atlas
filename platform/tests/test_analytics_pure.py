"""Plan 3 Task 7c: the pure parts of first-party analytics (redaction, UA and referrer
enrichment, identity hashing). No database."""

import pytest

from atlas_platform.analytics import enrich, identity, redact

# ---- search redaction (Codex 2026-11-25) -----------------------------------------------------


def test_phone_and_street_address_are_redacted_from_a_search():
    out = redact.query("call 98765 43210 near 12 Shanti Nagar")
    assert out == "call [phone] near [address]"
    assert "98765" not in out and "43210" not in out and "Shanti" not in out


@pytest.mark.parametrize(
    "raw",
    ["+91-98765-43210 bopal", "(079) 2630 1234", "9876543210", "tel:+919876543210"],
)
def test_phone_shapes_are_redacted(raw):
    out = redact.query(raw)
    assert "[phone]" in out
    assert not any(ch.isdigit() for ch in out)


def test_email_is_redacted():
    assert redact.query("mail me at Jane.Doe+x@example.co.in about bopal") == (
        "mail me at [email] about bopal"
    )


def test_pan_like_id_is_redacted():
    assert redact.query("pan ABCDE1234F plot") == "pan [id] plot"


@pytest.mark.parametrize(
    "raw",
    ["2 bhk flat in bopal", "3 bhk under 75 lakh", "plot 200 sq yard thaltej", "380015", "1.2 cr"],
)
def test_ordinary_property_searches_are_kept(raw):
    assert redact.query(raw) == raw


def test_query_is_lowercased_squashed_and_capped():
    assert redact.query("  Bopal   FLATS ") == "bopal flats"
    assert len(redact.query("a" * 500)) == redact.MAX_QUERY_CHARS


def test_empty_or_non_text_query_is_none():
    assert redact.query("   ") is None
    assert redact.query(None) is None


# ---- enrichment ------------------------------------------------------------------------------

CHROME_WIN = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/130.0.0.0 Safari/537.36"
)
SAFARI_IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
)
CHROME_ANDROID = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/130.0.0.0 Mobile Safari/537.36"
)
IPAD = (
    "Mozilla/5.0 (iPad; CPU OS 17_5 like Mac OS X) AppleWebKit/605.1.15 Version/17.5 Safari/604.1"
)
EDGE_MAC = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0"
)
FIREFOX_LINUX = "Mozilla/5.0 (X11; Linux x86_64; rv:132.0) Gecko/20100101 Firefox/132.0"


@pytest.mark.parametrize(
    ("ua", "device", "browser", "os_"),
    [
        (CHROME_WIN, "desktop", "Chrome", "Windows"),
        (SAFARI_IPHONE, "mobile", "Safari", "iOS"),
        (CHROME_ANDROID, "mobile", "Chrome", "Android"),
        (IPAD, "tablet", "Safari", "iOS"),
        (EDGE_MAC, "desktop", "Edge", "macOS"),
        (FIREFOX_LINUX, "desktop", "Firefox", "Linux"),
    ],
)
def test_user_agent_is_classified(ua, device, browser, os_):
    c = enrich.classify(ua)
    assert (c.device, c.browser, c.os, c.is_bot) == (device, browser, os_, False)


@pytest.mark.parametrize(
    "ua",
    [
        "Googlebot/2.1 (+http://www.google.com/bot.html)",
        "curl/8.5.0",
        "HeadlessChrome/130",
        "",
        None,
    ],
)
def test_bots_and_missing_agents_are_flagged(ua):
    assert enrich.classify(ua).is_bot is True


def test_referrer_domain_is_host_only_and_own_site_is_direct():
    own = "atlas.test"
    assert (
        enrich.referrer_domain("https://www.google.com/search?q=secret+query", own) == "google.com"
    )
    assert enrich.referrer_domain("https://atlas.test/gujarat", own) == "direct"
    assert enrich.referrer_domain("", own) == "direct"
    assert enrich.referrer_domain("not a url", own) == "direct"
    assert enrich.referrer_domain("https://l.facebook.com/l.php?u=x", own) == "l.facebook.com"


def test_utm_values_are_cleaned():
    assert enrich.clean_utm("Google") == "google"
    assert enrich.clean_utm("a b<script>") is None
    assert enrich.clean_utm("x" * 100) is None
    assert enrich.clean_utm(None) is None


def test_page_path_drops_query_and_fragment_and_must_be_a_path():
    assert enrich.clean_path("/gujarat/ahmedabad?utm=1&email=a@b.c#top") == "/gujarat/ahmedabad"
    assert enrich.clean_path("https://evil.example/x") is None
    assert enrich.clean_path("/" + "a" * 300) is None


# ---- identity --------------------------------------------------------------------------------


def test_anon_id_is_stable_within_a_day_and_changes_with_the_salt():
    a = identity.anon_id(b"salt-day-1" * 4, "8.8.8.8", CHROME_WIN, "atlas.test")
    assert a == identity.anon_id(b"salt-day-1" * 4, "8.8.8.8", CHROME_WIN, "atlas.test")
    assert a != identity.anon_id(b"salt-day-2" * 4, "8.8.8.8", CHROME_WIN, "atlas.test")
    assert a != identity.anon_id(b"salt-day-1" * 4, "8.8.4.4", CHROME_WIN, "atlas.test")
    assert len(a) == 32 and "8.8.8.8" not in a


def test_visitor_hash_needs_a_well_formed_id():
    assert identity.visitor_hash("A" * 24) is not None
    assert identity.visitor_hash("short") is None
    assert identity.visitor_hash("bad id with spaces!!!!!") is None
    assert identity.visitor_hash(None) is None
