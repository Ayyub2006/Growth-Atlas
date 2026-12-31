"""Data-public scope: with COMMERCIAL_LIVE off, every accounts and ads endpoint refuses, reads and writes alike."""

import pytest
from fastapi.testclient import TestClient

from atlas_platform.api.app import create_app

COMMERCIAL = [
    ("post", "/api/v1/me/login"),
    ("post", "/api/v1/me/verify"),
    ("post", "/api/v1/me/alerts"),
    ("post", "/api/v1/me/phone"),
    ("post", "/api/v1/me/interest"),
    ("put", "/api/v1/me/consent/alerts"),
    ("delete", "/api/v1/me"),
    ("post", "/api/v1/ads/events"),
    ("post", "/api/v1/ads/hold/renew"),
    ("post", "/api/v1/webhooks/mailgun"),
]


@pytest.fixture
def client(pg):
    def factory():
        yield pg

    return TestClient(create_app(conn_factory=factory))


@pytest.mark.parametrize(("method", "path"), COMMERCIAL)
def test_commercial_endpoints_refuse_when_commercial_is_off(client, monkeypatch, method, path):
    monkeypatch.setenv("COMMERCIAL_LIVE", "false")
    r = getattr(client, method)(path)
    assert r.status_code == 403  # accounts masks the detail by design ({"error": "request_failed"})


def test_commercial_is_off_unless_explicitly_true(client, monkeypatch):
    monkeypatch.delenv("COMMERCIAL_LIVE", raising=False)
    assert client.post("/api/v1/me/login", json={"email": "a@b.c"}).status_code == 403


def test_commercial_endpoints_answer_when_on(client):
    # conftest turns it on: the gate steps aside (the endpoint's own validation answers)
    assert client.post("/api/v1/me/login", json={}).status_code != 403


def test_data_endpoints_never_depend_on_the_switch(client, monkeypatch):
    monkeypatch.setenv("COMMERCIAL_LIVE", "false")
    assert client.get("/healthz").status_code == 200
    assert client.get("/api/v1/states/gujarat/districts").status_code != 403


def test_ad_feed_answers_quietly_with_house_slots_when_commercial_is_off(client, monkeypatch):
    """A 403 here put a console error on every page view; the feed now says "nothing sold" with a 200 and touches no database."""
    monkeypatch.setenv("COMMERCIAL_LIVE", "false")
    r = client.get("/api/v1/pages/gujarat/surat/ads?sid=abc")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    body = r.json()
    assert body["slots"] and all(s["kind"] == "house" for s in body["slots"])
    assert client.post("/api/v1/ads/events").status_code == 403  # writes still refuse
