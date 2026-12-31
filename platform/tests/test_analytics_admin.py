# ruff: noqa: F401, F811
"""Plan 3 Task 7c: the admin read APIs. Admin session required; JSON only; read-only."""

import pytest
from fastapi.testclient import TestClient

from atlas_platform.admin.app import create_admin_app
from tests.test_admin_routes import client, config, portal_dsn, secret
from tests.test_analytics_reports import TODAY, ev

PATHS = [
    "/admin/api/analytics/traffic?by=page",
    "/admin/api/analytics/traffic?by=area",
    "/admin/api/analytics/traffic?by=source",
    "/admin/api/analytics/traffic?by=device",
    "/admin/api/analytics/searches",
    "/admin/api/analytics/funnel",
    "/admin/api/analytics/cohorts",
    "/admin/api/analytics/vitals",
    "/admin/api/analytics/locality-index",
    "/admin/api/analytics/dnt-events",
]


@pytest.mark.parametrize("path", PATHS)
def test_every_report_needs_an_admin_session(config, path):
    with TestClient(create_admin_app(config), base_url="https://testserver") as anon:
        assert anon.get(path).status_code == 401


@pytest.mark.parametrize("path", PATHS)
def test_a_signed_in_admin_gets_json(client, path):
    r = client.get(path)
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/json")
    assert r.headers["cache-control"] == "no-store"


def test_traffic_reads_the_rollup_and_rejects_a_bad_dimension(client, portal_dsn):
    import psycopg

    from atlas_platform.analytics import rollup

    with psycopg.connect(portal_dsn, autocommit=True) as conn:
        conn.execute("DELETE FROM analytics.event")
        conn.execute("DELETE FROM analytics.rollup_day")
        conn.execute("SELECT analytics.ensure_event_partitions(%s, 1)", (TODAY.replace(day=1),))
        ev(conn, page_path="/seen")
        rollup.run(conn, TODAY)
    r = client.get("/admin/api/analytics/traffic?by=page&days=400")
    assert {"key": "/seen", "events": 1, "visitors": 1} in r.json()["rows"]
    assert client.get("/admin/api/analytics/traffic?by=ip").status_code == 422


def test_the_reports_are_read_only_get(client):
    assert client.post("/admin/api/analytics/traffic?by=page").status_code == 405


def test_the_locality_index_is_labelled_experimental(client):
    body = client.get("/admin/api/analytics/locality-index").json()
    assert body["experimental"] is True and body["min_visitor_days"] == 20
