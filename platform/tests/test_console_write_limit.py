"""The console write limiter: 30 per session per minute, per-session keys, window slides. No database needed."""

from types import SimpleNamespace

from atlas_platform.members import console_api as c


def _req(cookie: str | None):
    return SimpleNamespace(
        cookies={c.COOKIE: cookie} if cookie else {}, client=SimpleNamespace(host="203.0.113.9")
    )


def setup_function():
    c._writes.clear()


def test_blocks_after_limit_and_other_sessions_unaffected():
    a, b = _req("a"), _req("b")
    assert all(c._write_allowed(a, now=100.0) for _ in range(c.WRITE_LIMIT))
    assert not c._write_allowed(a, now=101.0)
    assert c._write_allowed(b, now=101.0)


def test_window_slides():
    a = _req("a")
    for _ in range(c.WRITE_LIMIT):
        c._write_allowed(a, now=100.0)
    assert not c._write_allowed(a, now=159.0)
    assert c._write_allowed(a, now=161.0)


def test_cookieless_requests_share_a_bucket_per_client():
    r = _req(None)
    assert all(c._write_allowed(r, now=1.0) for _ in range(c.WRITE_LIMIT))
    assert not c._write_allowed(r, now=2.0)


def test_rotating_the_cookie_does_not_buy_a_fresh_bucket():
    """A client sending a new random session cookie every request is still held by the per-address cap (security review 12-07, finding 1)."""
    from types import SimpleNamespace

    from atlas_platform.members import console_api as c

    c._writes.clear(), c._ip_writes.clear()
    ok = 0
    for i in range(c.WRITE_LIMIT * 3 + 20):
        req = SimpleNamespace(
            cookies={c.COOKIE: f"fresh{i}"}, client=SimpleNamespace(host="203.0.113.9")
        )
        ok += c._write_allowed(req, now=100.0)
    assert ok == c.WRITE_LIMIT * 3
