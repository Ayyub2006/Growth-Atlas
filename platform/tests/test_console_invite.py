# ruff: noqa: F811, F401
"""Console advertiser invite (P0-2): an admin issues a one-time link, the invited MEMBER accepts it inside the console and is bound to the advertiser.

Pinned: the link works once, expires, is bound to the invited address, is refused for admins / advertisers / anonymous / cross-origin, every refusal gives
the same answer, the token is never stored (only its hash) or logged, and the database functions refuse a bad or stale session on their own.
"""

import hashlib
import re

import psycopg
import pytest
from fastapi.testclient import TestClient

from tests.test_ads_model import adb, advertiser
from tests.test_console_admin_write import _ops  # the ops-role stand-in for the onboard route
from tests.test_members import BASE, _env, client, enrol, login, make_admin, reg

API = "/api/v1/auth"
OWNER = "owner@sky.example"
TOKEN_RE = re.compile(r"^/account/accept-invite\?token=([\w-]{20,})$")


def admin_client(client, pg):
    reg(client)
    make_admin(pg)
    login(client)
    enrol(client)


def issue(client, adv, email=OWNER):
    r = client.post(f"{API}/admin/pilot/advertisers/{adv}/invite", json={"email": email})
    assert r.status_code == 200, r.text
    return TOKEN_RE.match(r.json()["invite_url"]).group(1)


def member(client, email=OWNER):
    other = TestClient(client.app, base_url=BASE)
    assert reg(other, email=email).status_code == 201
    return other


def accept(c, token, **kw):
    return c.post(f"{API}/advertiser/invite/accept", json={"token": token}, **kw)


def test_onboarding_returns_a_console_invite_that_binds_the_member(client, adb):
    admin_client(client, adb)
    r = client.post(
        f"{API}/admin/pilot/advertisers",
        json={"name": "Sky Builders", "kind": "broker", "email": OWNER},
    )
    assert r.status_code == 200 and "/advertiser/setup" not in r.text
    token = TOKEN_RE.match(r.json()["invite_url"]).group(1)
    adv = r.json()["advertiser_id"]
    owner = member(client)
    assert owner.get(f"{API}/advertiser/summary").status_code == 403  # a plain member, before
    assert accept(owner, token).status_code == 200
    me = owner.get(f"{API}/me").json()["user"]
    assert me["role"] == "advertiser"
    assert owner.get(f"{API}/advertiser/summary").json()["advertiser"] == "Sky Builders"
    assert (
        adb.execute(
            "SELECT advertiser_id FROM members.member WHERE role = 'advertiser'"
        ).fetchone()[0]
        == adv
    )
    # the audit rows name the advertiser, never the token or the address
    dump = str(adb.execute("SELECT route, target, detail FROM members.admin_write_log").fetchall())
    assert token not in dump and "sky.example" not in dump
    stored = adb.execute("SELECT token_hash FROM members.advertiser_invite").fetchone()[0]
    assert bytes(stored) == hashlib.sha256(token.encode()).digest()


def test_an_invite_works_once(client, adb):
    adv = advertiser(adb, kind="broker")
    admin_client(client, adb)
    token = issue(client, adv)
    first = member(client)
    assert accept(first, token).status_code == 200
    again = member(client, email="second@sky.example")
    r = accept(again, token)
    assert r.status_code == 400 and r.json()["error"] == "invalid_invite"
    assert again.get(f"{API}/me").json()["user"]["role"] == "member"


def test_an_invite_for_another_address_or_an_unknown_token_is_the_same_refusal(client, adb):
    adv = advertiser(adb, kind="broker")
    admin_client(client, adb)
    token = issue(client, adv)
    stranger = member(client, email="stranger@example.com")
    wrong_account = accept(stranger, token)
    unknown = accept(stranger, "x" * 43)
    assert wrong_account.status_code == unknown.status_code == 400
    assert wrong_account.json() == unknown.json()
    assert stranger.get(f"{API}/me").json()["user"]["role"] == "member"
    assert (
        adb.execute(
            "SELECT count(*) FROM members.advertiser_invite WHERE used_at IS NOT NULL"
        ).fetchone()[0]
        == 0
    )


def test_an_expired_invite_is_refused(client, adb):
    adv = advertiser(adb, kind="broker")
    admin_client(client, adb)
    token = issue(client, adv)
    adb.execute("UPDATE members.advertiser_invite SET expires_at = now() - interval '1 minute'")
    owner = member(client)
    assert accept(owner, token).json()["error"] == "invalid_invite"
    assert owner.get(f"{API}/me").json()["user"]["role"] == "member"


def test_a_new_invite_ends_the_old_one_for_that_address(client, adb):
    adv = advertiser(adb, kind="broker")
    admin_client(client, adb)
    old, new = issue(client, adv), issue(client, adv)
    owner = member(client)
    assert accept(owner, old).status_code == 400
    assert accept(owner, new).status_code == 200


def test_accept_refuses_anonymous_admin_advertiser_and_cross_origin(client, adb):
    adv = advertiser(adb, kind="broker")
    admin_client(client, adb)
    token = issue(client, adv)
    anon = TestClient(client.app, base_url=BASE)
    assert accept(anon, token).status_code == 401
    assert accept(client, token).status_code == 403  # the admin
    assert accept(client, token).json()["error"] == "not_member"
    owner = member(client)
    evil = accept(owner, token, headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403 and evil.json()["error"] == "bad_origin"
    assert owner.get(f"{API}/me").json()["user"]["role"] == "member"
    assert accept(owner, token).status_code == 200
    other_adv = advertiser(adb, kind="broker", name="Other")
    token2 = issue(client, other_adv, email="again@sky.example")
    assert (
        accept(owner, token2).json()["error"] == "not_member"
    )  # an advertiser already: bound to ONE
    assert (
        adb.execute(
            "SELECT advertiser_id FROM members.member WHERE email_hash IS NOT NULL AND role = 'advertiser'"
        ).fetchone()[0]
        == adv
    )


def test_issue_refuses_anonymous_member_cross_origin_and_stale_stepup(client, adb):
    adv = advertiser(adb, kind="broker")
    url, body = f"{API}/admin/pilot/advertisers/{adv}/invite", {"email": OWNER}
    assert client.post(url, json=body).status_code == 401
    reg(client)
    assert client.post(url, json=body).status_code == 403
    make_admin(adb)
    login(client)
    enrol(client)
    evil = client.post(url, json=body, headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403 and evil.json()["error"] == "bad_origin"
    adb.execute("UPDATE members.session SET mfa_at = now() - interval '31 minutes'")
    stale = client.post(url, json=body)
    assert stale.status_code == 403 and stale.json()["error"] == "step_up_required"
    assert adb.execute("SELECT count(*) FROM members.advertiser_invite").fetchone()[0] == 0
    assert client.post(f"{API}/admin/pilot/advertisers/99999/invite", json=body).status_code in (
        403,
        404,
    )


def test_database_functions_refuse_without_the_right_session(client, adb):
    adv = advertiser(adb, kind="broker")
    admin_client(client, adb)
    h = adb.execute("SELECT token_hash FROM members.session").fetchone()[0]
    digest = hashlib.sha256(b"t" * 40).digest()
    with (
        pytest.raises(psycopg.errors.InsufficientPrivilege, match="not allowed"),
        adb.transaction(),
    ):
        adb.execute(
            "SELECT members.admin_issue_advertiser_invite(%s, %s, %s, %s)",
            (b"\x00" * 32, adv, OWNER, digest),
        )
    with (
        pytest.raises(psycopg.errors.InsufficientPrivilege, match="not allowed"),
        adb.transaction(),
    ):
        adb.execute("SELECT members.accept_advertiser_invite(%s, %s)", (b"\x00" * 32, digest))
    adb.execute("UPDATE members.session SET mfa_at = now() - interval '31 minutes'")
    with (
        pytest.raises(psycopg.errors.InsufficientPrivilege, match="not allowed"),
        adb.transaction(),
    ):
        adb.execute(
            "SELECT members.admin_issue_advertiser_invite(%s, %s, %s, %s)", (h, adv, OWNER, digest)
        )
    assert adb.execute("SELECT count(*) FROM members.advertiser_invite").fetchone()[0] == 0
