"""The versioned data-public edge config: data pages indexable, /account and /admin never; /admin is passed to the stack Caddy, which admits only a signed-in admin with a fresh authenticator code."""

from pathlib import Path

EDGE = (Path(__file__).parents[2] / "deploy" / "edge" / "Caddyfile.data-public").read_text()


def test_no_site_wide_noindex():
    site = EDGE.split("growthatlas.in {", 1)[1]
    assert 'header X-Robots-Tag "noindex' not in site.replace("header @private X-Robots-Tag", "")


def test_account_and_admin_stay_noindex_and_admin_is_gated_by_the_stack_caddy():
    assert "@private path /account /account/* /admin /admin/*" in EDGE
    assert 'header @private X-Robots-Tag "noindex, nofollow"' in EDGE
    assert "Forbidden" not in EDGE, "the edge no longer answers /admin itself (since 2026-12-01 the stack Caddy gates it)"
    assert "reverse_proxy 127.0.0.1:8088" in EDGE, "/admin and everything else is passed to the stack Caddy"


def test_stack_caddy_serves_no_public_domain():
    """The host edge owns TLS. A public site block on the loopback-only stack Caddy asks for a certificate it can never get (www was rate-limited, 2026-12-30)."""
    stack = (Path(__file__).parents[2] / "deploy" / "Caddyfile").read_text()
    assert not [line for line in stack.splitlines() if "growthatlas.in" in line and line.rstrip().endswith("{")]


def test_api_keep_alive_outlasts_its_clients():
    """uvicorn's 5 s default closed idle sockets while web (undici) and Caddy (2 min) still meant to reuse them: "other side closed"."""
    compose = (Path(__file__).parents[1] / "docker-compose.yml").read_text()
    assert compose.count("--timeout-keep-alive 130") == compose.count("uvicorn atlas_platform") == 3
