"""Mailgun email transport, signed delivery webhook and delivery receipts.

A provider API 200 is NOT a receipt: only a signed `delivered` webhook is (Codex 2026-11-25). Mailgun
test mode emits a `delivered` event (code 650) although nothing is sent, so that never counts either.
No address is stored in a receipt. No real key or request: httpx MockTransport and a fake key.
"""

import hashlib
import hmac
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from atlas_platform.accounts import mailgun_webhook, outbox
from atlas_platform.accounts.mailgun import MailgunConfigError, MailgunSendError, MailgunTransport
from atlas_platform.accounts.transport import OutMail, get_transport
from atlas_platform.api.app import create_app
from tests.test_accounts import ALICE, BASE, KEY, link_from, login, newest_body  # noqa: F401
from tests.test_accounts import _env as _accounts_env  # noqa: F401

SIGNING = "test-signing-key-not-a-secret"
MSG_ID = "20261125120000.abc123@mg.example.test"


@pytest.fixture(autouse=True)
def _mg_env(monkeypatch):
    monkeypatch.setenv("MAILGUN_WEBHOOK_SIGNING_KEY", SIGNING)
    monkeypatch.setattr(mailgun_webhook, "RATE_LIMIT", 10_000)
    mailgun_webhook.reset_rate_limit()


@pytest.fixture
def client(pg):
    pg.execute("DELETE FROM accounts.login_attempt")
    pg.execute("DELETE FROM accounts.webhook_seen")

    def factory():
        pg.execute("SET LOCAL ROLE atlas_public")
        try:
            yield pg
        finally:
            pg.execute("RESET ROLE")

    return TestClient(create_app(conn_factory=factory), base_url=BASE)


def transport(handler, **kw) -> MailgunTransport:
    return MailgunTransport(
        api_key="key-fake",
        domain="mg.example.test",
        region=kw.pop("region", "us"),
        sender="Realty Atlas <hello@mg.example.test>",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        sleep=lambda s: None,
        **kw,
    )


def mail(**kw) -> OutMail:
    base = {
        "id": 7,
        "to": ALICE,
        "subject": "Hi",
        "body": "Body",
        "headers": {
            "List-Unsubscribe": "<https://atlas.test/u>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        },
    }
    return OutMail(**{**base, **kw})


# ---- send ------------------------------------------------------------------------------------


def test_send_builds_the_mailgun_request_and_returns_the_message_id():
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, json={"id": f"<{MSG_ID}>", "message": "Queued. Thank you."})

    assert transport(handler).send(mail()) == MSG_ID  # angle brackets stripped
    (req,) = seen
    assert req.method == "POST"
    assert str(req.url) == "https://api.mailgun.net/v3/mg.example.test/messages"
    assert req.headers["authorization"].startswith("Basic ")
    import base64

    assert base64.b64decode(req.headers["authorization"][6:]) == b"api:key-fake"
    form = dict(httpx.QueryParams(req.content.decode()))
    assert form["from"] == "Realty Atlas <hello@mg.example.test>"
    assert form["to"] == ALICE and form["subject"] == "Hi" and form["text"] == "Body"
    assert form["v:atlas_outbox_id"] == "7"
    assert form["h:List-Unsubscribe"] == "<https://atlas.test/u>"
    assert form["h:List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert "o:testmode" not in form


def test_eu_region_uses_the_eu_endpoint():
    seen = []

    def handler(req):
        seen.append(str(req.url))
        return httpx.Response(200, json={"id": "<a@b>"})

    transport(handler, region="eu").send(mail())
    assert seen == ["https://api.eu.mailgun.net/v3/mg.example.test/messages"]


def test_a_transient_failure_is_retried_with_backoff_then_succeeds():
    codes = iter([503, 429, 200])
    sleeps = []

    def handler(req):
        c = next(codes)
        return httpx.Response(c, json={"id": "<a@b>"} if c == 200 else {})

    t = transport(handler)
    t._sleep = sleeps.append
    assert t.send(mail()) == "a@b"
    assert len(sleeps) == 2 and sleeps[1] > sleeps[0]


def test_a_client_error_is_not_retried_and_carries_no_address():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(400, json={"message": f"bad address {ALICE}"})

    with pytest.raises(MailgunSendError) as exc:
        transport(handler).send(mail())
    assert len(calls) == 1 and ALICE not in repr(exc.value) and ALICE not in str(exc.value)


def test_gives_up_after_the_retry_budget():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(500)

    with pytest.raises(MailgunSendError):
        transport(handler).send(mail())
    assert len(calls) == 3


def test_sms_is_refused_by_the_mailgun_transport():
    with pytest.raises(MailgunSendError, match="sms"):
        transport(lambda r: httpx.Response(200, json={"id": "<a@b>"})).send(mail(channel="sms"))


def test_a_response_without_a_message_id_is_a_failure():
    with pytest.raises(MailgunSendError):
        transport(lambda r: httpx.Response(200, json={"message": "Queued"})).send(mail())


# ---- fail closed ---------------------------------------------------------------------------------


@pytest.mark.parametrize("missing", ["MAILGUN_API_KEY", "MAILGUN_DOMAIN", "MAILGUN_FROM"])
def test_missing_env_fails_closed_naming_the_variable_not_a_file_fallback(monkeypatch, missing):
    monkeypatch.setenv("ATLAS_MAIL_TRANSPORT", "mailgun")
    for k, v in {
        "MAILGUN_API_KEY": "key-fake",
        "MAILGUN_DOMAIN": "mg.example.test",
        "MAILGUN_FROM": "a@mg.example.test",
    }.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv(missing)
    with pytest.raises(MailgunConfigError, match=missing) as exc:
        get_transport()
    assert "key-fake" not in str(exc.value)


def test_bad_region_fails_closed(monkeypatch):
    monkeypatch.setenv("ATLAS_MAIL_TRANSPORT", "mailgun")
    for k in ("MAILGUN_API_KEY", "MAILGUN_DOMAIN", "MAILGUN_FROM"):
        monkeypatch.setenv(k, "x")
    monkeypatch.setenv("MAILGUN_REGION", "mars")
    with pytest.raises(MailgunConfigError, match="MAILGUN_REGION"):
        get_transport()


def test_complete_env_selects_mailgun(monkeypatch):
    monkeypatch.setenv("ATLAS_MAIL_TRANSPORT", "mailgun")
    for k in ("MAILGUN_API_KEY", "MAILGUN_DOMAIN", "MAILGUN_FROM"):
        monkeypatch.setenv(k, "x")
    assert isinstance(get_transport(), MailgunTransport)


def test_the_app_refuses_to_start_without_a_signing_key_when_mailgun_is_selected(monkeypatch):
    monkeypatch.setenv("ATLAS_MAIL_TRANSPORT", "mailgun")
    monkeypatch.delenv("MAILGUN_WEBHOOK_SIGNING_KEY")
    with pytest.raises(MailgunConfigError, match="MAILGUN_WEBHOOK_SIGNING_KEY"):
        create_app(conn_factory=lambda: iter(()))


# ---- the outbox worker stores the provider id; a send is not a receipt -----------------------------


class FakeMailgun:
    """The first message of a test gets MSG_ID (what the events carry); later ones get their own."""

    def __init__(self):
        self.sent = 0

    def send(self, m):
        self.sent += 1
        return MSG_ID if self.sent == 1 else f"{self.sent}.{MSG_ID}"


def queue_and_send(client, pg) -> int:
    global FAKE
    FAKE = FakeMailgun()
    login(client, pg)
    (oid,) = pg.execute("SELECT id FROM accounts.outbox ORDER BY id DESC LIMIT 1").fetchone()
    assert outbox.deliver_pending(pg, FAKE) == 1
    return oid


FAKE = FakeMailgun()


def receipts(pg) -> int:
    return pg.execute("SELECT count(*) FROM accounts.delivery_receipt").fetchone()[0]


def test_the_provider_message_id_is_stored_on_the_outbox_row_but_no_receipt(client, pg):
    oid = queue_and_send(client, pg)
    row = pg.execute(
        "SELECT provider, provider_message_id, delivery_status FROM accounts.outbox WHERE id=%s",
        (oid,),
    ).fetchone()
    assert row == ("mailgun", MSG_ID, "accepted")
    assert receipts(pg) == 0  # a provider 200 is not a receipt


# ---- webhook ---------------------------------------------------------------------------------------


def signed(event: dict, *, token="tok-1", ts=None, key=SIGNING, sig=None) -> dict:
    ts = str(int(time.time()) if ts is None else ts)
    sig = sig or hmac.new(key.encode(), (ts + token).encode(), hashlib.sha256).hexdigest()
    return {"signature": {"timestamp": ts, "token": token, "signature": sig}, "event-data": event}


def ev(oid, event="delivered", **extra) -> dict:
    return {
        "event": event,
        "timestamp": time.time(),
        "message": {"headers": {"message-id": MSG_ID}},
        "user-variables": {"atlas_outbox_id": str(oid)},
        "delivery-status": {"code": 250},
        "flags": {},
        **extra,
    }


def post(client, payload):
    return client.post("/api/v1/webhooks/mailgun", json=payload)


def test_a_valid_delivered_event_records_one_receipt_without_an_address(client, pg):
    oid = queue_and_send(client, pg)
    r = post(client, signed(ev(oid)))
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    rows = pg.execute(
        "SELECT outbox_id, channel, kind, provider, provider_message_id, event, confirmed_at, "
        "raw_event_hash FROM accounts.delivery_receipt"
    ).fetchall()
    assert len(rows) == 1
    o, ch, kind, prov, pmid, event, at, h = rows[0]
    assert (o, ch, kind, prov, pmid, event) == (
        oid,
        "email",
        "login",
        "mailgun",
        MSG_ID,
        "delivered",
    )
    assert at is not None and len(bytes(h)) == 32
    cols = {
        c[0]
        for c in pg.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema='accounts' AND table_name='delivery_receipt'"
        )
    }
    assert not {c for c in cols if "mail" in c and c not in ("provider_message_id",)} - {"id"}
    assert pg.execute(
        "SELECT delivery_status FROM accounts.outbox WHERE id=%s", (oid,)
    ).fetchone() == ("delivered",)


def test_confirmed_at_is_the_event_time(client, pg):
    oid = queue_and_send(client, pg)
    when = time.time() - 120
    post(client, signed(ev(oid, timestamp=when)))
    (delta,) = pg.execute(
        "SELECT abs(extract(epoch from confirmed_at) - %s) FROM accounts.delivery_receipt", (when,)
    ).fetchone()
    assert delta < 1


def test_a_bad_signature_is_401_and_records_nothing(client, pg):
    oid = queue_and_send(client, pg)
    assert post(client, signed(ev(oid), key="wrong-key")).status_code == 401
    assert post(client, signed(ev(oid), sig="0" * 64)).status_code == 401
    assert receipts(pg) == 0


def test_a_missing_or_malformed_signature_block_is_401(client, pg):
    oid = queue_and_send(client, pg)
    assert client.post("/api/v1/webhooks/mailgun", json={"event-data": ev(oid)}).status_code == 401
    assert client.post("/api/v1/webhooks/mailgun", content=b"not json").status_code == 401
    assert post(client, signed(ev(oid), ts="abc")).status_code == 401
    assert receipts(pg) == 0


def test_an_old_timestamp_is_401_even_with_a_valid_signature(client, pg):
    oid = queue_and_send(client, pg)
    assert post(client, signed(ev(oid), ts=time.time() - 301)).status_code == 401
    assert post(client, signed(ev(oid), ts=time.time() + 301)).status_code == 401
    assert receipts(pg) == 0


def test_a_replayed_token_is_409_and_records_nothing_more(client, pg):
    oid = queue_and_send(client, pg)
    payload = signed(ev(oid), token="replay-me")
    assert post(client, payload).status_code == 200
    assert post(client, payload).status_code == 409
    assert receipts(pg) == 1
    # a replay of a token whose first use recorded nothing is also refused
    other = signed(ev(oid), token="x2")
    other["event-data"]["event"] = "accepted"
    assert post(client, other).status_code == 200
    assert post(client, other).status_code == 409


def test_a_missing_signing_key_fails_closed_with_503(client, pg, monkeypatch):
    oid = queue_and_send(client, pg)
    monkeypatch.delenv("MAILGUN_WEBHOOK_SIGNING_KEY")
    assert post(client, signed(ev(oid))).status_code == 503
    assert receipts(pg) == 0


@pytest.mark.parametrize(
    "extra",
    [
        {"delivery-status": {"code": 650}},
        {"delivery-status": {"code": "650"}},
        {"flags": {"is-test-mode": True}},
        {"flags": {"test-mode": True}},
        {"test-mode": True},
    ],
)
def test_a_test_mode_delivered_event_is_not_a_receipt(client, pg, extra):
    oid = queue_and_send(client, pg)
    r = post(client, signed(ev(oid, **extra)))
    assert r.status_code == 200 and r.json() == {
        "status": "ignored"
    }  # 200 so Mailgun stops retrying
    assert receipts(pg) == 0
    assert pg.execute(
        "SELECT delivery_status FROM accounts.outbox WHERE id=%s", (oid,)
    ).fetchone() == ("accepted",)


def test_accepted_is_queued_only_never_a_receipt(client, pg):
    oid = queue_and_send(client, pg)
    assert post(client, signed(ev(oid, "accepted"))).status_code == 200
    assert receipts(pg) == 0


def test_an_event_for_another_message_id_or_unknown_outbox_row_is_ignored(client, pg):
    oid = queue_and_send(client, pg)
    wrong = ev(oid)
    wrong["message"] = {"headers": {"message-id": "someone-else@elsewhere"}}
    assert post(client, signed(wrong, token="t-a")).json() == {"status": "ignored"}
    assert post(client, signed(ev(10**9), token="t-b")).json() == {"status": "ignored"}
    assert receipts(pg) == 0


def test_a_duplicate_delivered_event_with_a_new_token_makes_one_receipt(client, pg):
    oid = queue_and_send(client, pg)
    assert post(client, signed(ev(oid), token="d1")).status_code == 200
    assert post(client, signed(ev(oid), token="d2")).status_code == 200
    assert receipts(pg) == 1


@pytest.mark.parametrize("event,status", [("failed", "failed"), ("bounced", "bounced")])
def test_failures_update_the_outbox_status_without_a_receipt(client, pg, event, status):
    oid = queue_and_send(client, pg)
    assert post(client, signed(ev(oid, event, severity="permanent"))).status_code == 200
    assert receipts(pg) == 0
    assert pg.execute(
        "SELECT delivery_status FROM accounts.outbox WHERE id=%s", (oid,)
    ).fetchone() == (status,)


def queue_all_kinds(pg) -> dict[str, int]:
    (aid,) = pg.execute("SELECT id FROM accounts.account").fetchone()
    return {
        kind: pg.execute(
            "SELECT accounts.outbox_add(%s, %s, 's', 'b', NULL)", (aid, kind)
        ).fetchone()[0]
        for kind in ("login", "alerts_confirm", "weekly")
    }


def delivered_kinds(pg, ids: dict[str, int]) -> set[str]:
    """Run the worker, then say which of the queued kinds actually went out."""
    outbox.deliver_pending(pg, FAKE)
    return {
        k
        for k, i in ids.items()
        if pg.execute(
            "SELECT sent_at IS NOT NULL FROM accounts.outbox WHERE id=%s", (i,)
        ).fetchone()[0]
    }


def test_unsubscribe_blocks_only_marketing_so_a_login_link_still_arrives(client, pg):
    oid = queue_and_send(client, pg)
    pg.execute("UPDATE accounts.account SET alerts_state='on'")
    assert post(client, signed(ev(oid, "unsubscribed"))).status_code == 200
    assert pg.execute("SELECT reason FROM accounts.email_suppression").fetchall() == [
        ("unsubscribe",)
    ]
    assert pg.execute("SELECT alerts_state FROM accounts.account").fetchone()[0] == "off"
    assert delivered_kinds(pg, queue_all_kinds(pg)) == {"login", "alerts_confirm"}  # weekly skipped
    login(client, pg)  # a real sign-in request after unsubscribing is delivered
    assert outbox.deliver_pending(pg, FAKE) == 1


def test_complaint_blocks_marketing_and_confirmations_but_not_a_requested_login(client, pg):
    oid = queue_and_send(client, pg)
    pg.execute("UPDATE accounts.account SET alerts_state='on'")
    assert post(client, signed(ev(oid, "complained"))).status_code == 200
    assert receipts(pg) == 0
    assert pg.execute("SELECT reason FROM accounts.email_suppression").fetchall() == [
        ("complaint",)
    ]
    assert pg.execute("SELECT alerts_state FROM accounts.account").fetchone()[0] == "off"
    assert delivered_kinds(pg, queue_all_kinds(pg)) == {"login"}


@pytest.mark.parametrize("event", ["failed", "bounced"])
def test_a_hard_bounce_blocks_all_email_to_that_account(client, pg, event):
    oid = queue_and_send(client, pg)
    assert post(client, signed(ev(oid, event, severity="permanent"))).status_code == 200
    assert pg.execute("SELECT reason FROM accounts.email_suppression").fetchall() == [("bounce",)]
    assert delivered_kinds(pg, queue_all_kinds(pg)) == set()


def test_a_temporary_failure_changes_nothing(client, pg):
    oid = queue_and_send(client, pg)
    r = post(client, signed(ev(oid, "failed", severity="temporary")))
    assert r.json() == {"status": "ignored"}
    assert pg.execute("SELECT count(*) FROM accounts.email_suppression").fetchone()[0] == 0
    assert delivered_kinds(pg, queue_all_kinds(pg)) == {"login", "alerts_confirm", "weekly"}


def test_the_endpoint_is_rate_limited(client, pg, monkeypatch):
    monkeypatch.setattr(mailgun_webhook, "RATE_LIMIT", 3)
    mailgun_webhook.reset_rate_limit()
    codes = [post(client, {"x": 1}).status_code for _ in range(5)]
    assert codes[:3] == [401, 401, 401] and codes[3:] == [429, 429]


def test_error_responses_are_no_store_and_leak_no_address(client, pg):
    queue_and_send(client, pg)
    r = post(client, {"signature": {}})
    assert r.status_code == 401 and r.headers["cache-control"] == "no-store"
    assert ALICE not in r.text


def test_the_webhook_role_cannot_read_the_outbox_or_receipts_directly(pg):
    pg.execute("SET LOCAL ROLE atlas_public")
    for table in (
        "accounts.delivery_receipt",
        "accounts.email_suppression",
        "accounts.webhook_seen",
    ):
        with pytest.raises(Exception, match="permission denied"), pg.transaction():
            pg.execute(f"SELECT 1 FROM {table}")
    pg.execute("RESET ROLE")


def test_an_oversized_body_is_refused_unread_and_records_nothing(client, pg):
    r = client.post(
        "/api/v1/webhooks/mailgun",
        content=b"{" + b" " * (70 * 1024) + b"}",
        headers={"content-type": "application/json"},
    )
    assert r.status_code == 401 and receipts(pg) == 0
