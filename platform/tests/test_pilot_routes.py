# ruff: noqa: F811, F401
"""Admin /admin/pilot/* screens: auth, CSRF on every POST, and the main flows end to end."""

import re
from datetime import timedelta

import psycopg
import pytest

from tests.portal_support import bopal_published, make_ad, make_advertiser, monday, su, wipe
from tests.test_admin_auth import (
    NAME,
    admin,
    auth_dsn,
    client,
    code,
    config,
    env_file,
    login,
    totp_key,
)


@pytest.fixture
def staff(client, admin, wipe):
    assert login(client, admin).status_code == 303
    token = client.get("/admin/session").json()["csrf_token"]
    return client, {"X-CSRF-Token": token}


def test_pilot_pages_need_a_signed_in_admin(client):
    for path in ("/admin/pilot/", "/admin/pilot/advertisers", "/admin/pilot/creatives",
                 "/admin/pilot/bookings", "/admin/pilot/funnels", "/admin/pilot/launch"):  # fmt: skip
        assert client.get(path).status_code == 401


def test_every_pilot_post_needs_csrf(staff):
    client, _ = staff
    paths = client.app.openapi()["paths"]  # includes routes of nested routers
    posts = [p for p, ops in paths.items() if "post" in ops and p.startswith("/admin/pilot")]
    assert len(posts) == 5  # advertisers, bookings, verify-agent, approve, reject
    for route in posts:
        path = re.sub(r"\{[a-z_]+\}", "1", route)
        assert client.post(path, data={"x": "y"}).status_code == 403, path
        assert client.post(path, data={}, headers={"X-CSRF-Token": "nope"}).status_code == 403, path


def test_all_pilot_pages_render(staff):
    client, _ = staff
    for path in ("/admin/pilot/", "/admin/pilot/advertisers", "/admin/pilot/creatives",
                 "/admin/pilot/bookings", "/admin/pilot/funnels", "/admin/pilot/launch"):  # fmt: skip
        r = client.get(path)
        assert r.status_code == 200 and "Realty Atlas" in r.text, path


def test_onboarding_shows_the_invite_link_once_and_it_works(staff, su):
    client, hdr = staff
    r = client.post(
        "/admin/pilot/advertisers",
        data={"name": "Sky Builders", "kind": "project", "email": "o@sky.example"},
        headers=hdr,
    )
    assert r.status_code == 200
    link = re.search(r"/advertiser/setup\?token=([A-Za-z0-9_\-]+)", r.text)
    assert link, "the one-time invite link is shown on the response"
    assert (
        su.execute("SELECT count(*) FROM ads.advertiser WHERE name='Sky Builders'").fetchone()[0]
        == 1
    )
    assert link.group(1) not in client.get("/admin/pilot/advertisers").text  # never shown again
    assert (
        su.execute("SELECT actor FROM ads.audit_log WHERE action='onboard'").fetchone()[0] == NAME
    )


def test_duplicate_email_is_a_400_not_a_crash(staff, su):
    client, hdr = staff
    data = {"name": "One", "kind": "broker", "email": "dup@x.example"}
    assert client.post("/admin/pilot/advertisers", data=data, headers=hdr).status_code == 200
    assert (
        client.post(
            "/admin/pilot/advertisers", data={**data, "name": "Two"}, headers=hdr
        ).status_code
        == 400
    )


def test_approval_is_blocked_until_the_agent_number_is_verified(staff, su):
    client, hdr = staff
    adv = make_advertiser(su, "Acme Brokers")
    a = make_ad(su, adv, status="submitted")
    blocked = client.post(f"/admin/pilot/creatives/{a}/approve", data={}, headers=hdr)
    assert blocked.status_code == 409 and "not verified" in blocked.text
    assert su.execute("SELECT status FROM ads.ad WHERE id=%s", (a,)).fetchone()[0] == "submitted"
    assert client.post(
        f"/admin/pilot/creatives/{a}/verify-agent", data={"confirm": "yes"}, headers=hdr
    ).status_code in (200, 303)
    ok = client.post(
        f"/admin/pilot/creatives/{a}/approve", data={}, headers=hdr, follow_redirects=False
    )
    assert ok.status_code == 303
    assert su.execute("SELECT status FROM ads.ad WHERE id=%s", (a,)).fetchone()[0] == "approved"
    assert (
        su.execute("SELECT actor FROM ads.ad_approval_log WHERE to_status='approved'").fetchone()[0]
        == NAME
    )


def test_reject_needs_a_reason(staff, su):
    client, hdr = staff
    a = make_ad(su, make_advertiser(su, "Acme Brokers"), status="submitted")
    assert (
        client.post(
            f"/admin/pilot/creatives/{a}/reject", data={"reason": ""}, headers=hdr
        ).status_code
        == 409
    )
    ok = client.post(
        f"/admin/pilot/creatives/{a}/reject",
        data={"reason": "Too vague"},
        headers=hdr,
        follow_redirects=False,
    )
    assert ok.status_code == 303
    assert su.execute("SELECT status, reject_reason FROM ads.ad WHERE id=%s", (a,)).fetchone() == (
        "rejected",
        "Too vague",
    )


def test_booking_through_the_screen_and_the_double_booking_refusal(staff, su, bopal_published):
    client, hdr = staff
    a = make_ad(su, make_advertiser(su, "Acme Brokers"), status="approved", slot="feature")
    b = make_ad(su, make_advertiser(su, "Bravo Brokers"), status="approved", slot="feature")
    form = {
        "page": "gujarat/ahmedabad/bopal",
        "lane": "0",
        "start": monday(2).isoformat(),
        "weeks": "2",
    }
    ok = client.post(
        "/admin/pilot/bookings", data={**form, "ad_id": a}, headers=hdr, follow_redirects=False
    )
    assert ok.status_code == 303
    clash = client.post("/admin/pilot/bookings", data={**form, "ad_id": b}, headers=hdr)
    assert clash.status_code == 409 and "already" in clash.text.lower()
    assert su.execute("SELECT count(*) FROM ads.placement").fetchone()[0] == 1
    page = client.get("/admin/pilot/bookings").text
    assert "gujarat/ahmedabad/bopal" in page and "Acme Brokers" in page


def test_funnels_show_every_advertiser(staff, su):
    client, _ = staff
    from tests.portal_support import make_placement

    for name in ("Acme Brokers", "Bravo Brokers"):
        adv = make_advertiser(su, name)
        a = make_ad(su, adv, status="approved", headline=f"{name} headline")
        make_placement(su, a, page=f"gujarat/ahmedabad/{name[:4].lower()}")
    page = client.get("/admin/pilot/funnels").text
    assert "Acme Brokers headline" in page and "Bravo Brokers headline" in page


def test_launch_page_shows_the_live_checklist(staff):
    client, _ = staff
    page = client.get("/admin/pilot/launch").text
    assert "Pilot advertisers" in page and "NOT READY" in page and "deploy/launch_check.sh" in page
