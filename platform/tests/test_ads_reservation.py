"""A2 accounting: the hard cap is an atomic reservation, not a cached read."""

import threading
from datetime import date

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg_pool import ConnectionPool

from atlas_platform.api.app import create_app

PAGE = "res/test/page"
WIDE = "[2026-01-01,2031-01-01)"


@pytest.fixture
def committed(migrated):
    """One live ad whose line item may serve exactly ONE more impression. Committed (the
    threads below use their own connections) and removed afterwards."""
    with psycopg.connect(migrated, autocommit=True) as owner:
        adv = owner.execute(
            "INSERT INTO ads.advertiser (name, kind) VALUES ('Res test', 'broker') RETURNING id"
        ).fetchone()[0]
        camp = owner.execute(
            "INSERT INTO ads.campaign (advertiser_id, name) VALUES (%s,'c') RETURNING id", (adv,)
        ).fetchone()[0]
        li = owner.execute(
            "INSERT INTO ads.line_item (campaign_id, name, flight, impression_cap, freq_cap_per_day)"
            " VALUES (%s,'li',%s::daterange, 1, NULL) RETURNING id",
            (camp, WIDE),
        ).fetchone()[0]
        a = owner.execute(
            "INSERT INTO ads.ad (advertiser_id, kind, slot, headline, cta_url, rera_agent_no,"
            " agent_verified_at, status) VALUES (%s,'broker','strip','h','https://e.com/x','A/1',"
            " now(),'approved') RETURNING id",
            (adv,),
        ).fetchone()[0]
        pid = owner.execute(
            "INSERT INTO ads.placement (ad_id, page_path, slot, during, line_item_id)"
            " VALUES (%s,%s,'strip',%s::daterange,%s) RETURNING id",
            (a, PAGE, WIDE, li),
        ).fetchone()[0]
        try:
            yield {"li": li, "pid": pid, "ad": a}
        finally:
            owner.execute("DELETE FROM ads.serve_hold WHERE placement_id=%s", (pid,))
            owner.execute("DELETE FROM ads.line_item_served WHERE line_item_id=%s", (li,))
            owner.execute("DELETE FROM ads.session_served WHERE ad_id=%s", (a,))
            owner.execute("DELETE FROM ads.delivery_daily WHERE page_path=%s", (PAGE,))
            owner.execute("DELETE FROM ads.placement WHERE id=%s", (pid,))
            owner.execute("DELETE FROM ads.line_item WHERE id=%s", (li,))
            owner.execute("DELETE FROM ads.campaign WHERE id=%s", (camp,))
            owner.execute("DELETE FROM ads.ad_approval_log WHERE ad_id=%s", (a,))
            owner.execute("DELETE FROM ads.ad WHERE id=%s", (a,))
            owner.execute("DELETE FROM ads.advertiser WHERE id=%s", (adv,))


def test_twenty_concurrent_requests_for_the_last_unit_serve_exactly_one(
    committed, public_login_dsn
):
    pool = ConnectionPool(
        public_login_dsn,
        min_size=1,
        max_size=10,
        kwargs={"autocommit": True, "options": "-c default_transaction_read_only=on"},
        open=True,  # explicit: the library default changes to False in a future release
    )

    def factory():
        with pool.connection() as conn:
            yield conn

    app = create_app(conn_factory=factory)
    results, gate = [], threading.Barrier(20)

    def visit(i):
        client = TestClient(app)
        gate.wait()
        r = client.get(
            f"/api/v1/pages/{PAGE}/ads", headers={"user-agent": "Mozilla/5.0 (iPhone) Mobile"}
        )
        results.append(r.json()["slots"][0]["kind"])

    threads = [threading.Thread(target=visit, args=(i,)) for i in range(20)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    pool.close()
    assert results.count("sponsored") == 1 and results.count("house") == 19


def test_place_hold_is_atomic_and_never_goes_past_the_cap(committed, migrated):
    wins = []
    gate = threading.Barrier(12)

    def go(i):
        with psycopg.connect(migrated, autocommit=True) as c:
            gate.wait()
            r = c.execute(
                "SELECT status FROM ads.place_hold(NULL, %s, NULL, %s, 5, %s, %s)",
                (committed["ad"], committed["li"], committed["pid"], date(2027, 1, 15)),
            ).fetchone()[0]
            wins.append(r)

    ts = [threading.Thread(target=go, args=(i,)) for i in range(12)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    # the cap argument is 5: five holds are granted in total, the other seven are refused
    assert wins.count("ok") == 5 and wins.count("capped_total") == 7


def test_twenty_concurrent_requests_of_one_session_for_its_last_slot_take_one_hold(
    committed, migrated
):
    results = []
    gate = threading.Barrier(20)

    def go(i):
        with psycopg.connect(migrated, autocommit=True) as c:
            gate.wait()
            r = c.execute(
                "SELECT status FROM ads.place_hold('sess-concur-1', %s, 1, NULL, NULL, %s, %s)",
                (committed["ad"], committed["pid"], date(2027, 1, 15)),
            ).fetchone()[0]
            results.append(r)

    ts = [threading.Thread(target=go, args=(i,)) for i in range(20)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert results.count("ok") == 1 and results.count("capped_session") == 19
    with psycopg.connect(migrated, autocommit=True) as c:
        n = c.execute(
            "SELECT count(*) FROM ads.serve_hold WHERE placement_id=%s", (committed["pid"],)
        ).fetchone()[0]
    assert n == 1


def test_a_commit_and_a_new_hold_cannot_both_pass_a_frequency_cap_of_one(committed, migrated):
    """Uncapped line item, freq cap 1, one live hold. The view commits while another GET asks for
    a hold: the second hold must NEVER be granted (50 races)."""
    with psycopg.connect(migrated, autocommit=True) as owner:
        owner.execute(
            "UPDATE ads.line_item SET impression_cap = NULL WHERE id=%s", (committed["li"],)
        )
    errors, granted = [], []

    def race(i):
        sess = f"sess-freq-{i:03d}"
        with psycopg.connect(migrated, autocommit=True) as owner:
            hold = owner.execute(
                "INSERT INTO ads.serve_hold (placement_id, line_item_id, ad_id, session_id, day,"
                " expires_at) VALUES (%s, %s, %s, %s, CURRENT_DATE, now() + interval '2 minutes')"
                " RETURNING id",
                (committed["pid"], committed["li"], committed["ad"], sess),
            ).fetchone()[0]
        gate = threading.Barrier(2)
        out = {}

        def view_it():
            try:
                with psycopg.connect(migrated, autocommit=True) as c:
                    c.execute("SET lock_timeout = '2s'")
                    gate.wait()
                    out["view"] = c.execute(
                        "SELECT ads.record_event(%s, 'res/test/page', 'strip', %s, 'impression',"
                        " now() + make_interval(mins => %s), 2000, 0.9, 'tok', CURRENT_DATE, %s)",
                        (sess, committed["pid"], 200 + i, hold),
                    ).fetchone()[0]
            except Exception as exc:  # noqa: BLE001
                errors.append(("view", i, repr(exc)))

        def get_it():
            try:
                with psycopg.connect(migrated, autocommit=True) as c:
                    c.execute("SET lock_timeout = '2s'")
                    gate.wait()
                    out["get"] = c.execute(
                        "SELECT status FROM ads.place_hold(%s, %s, 1, %s, NULL, %s, CURRENT_DATE)",
                        (sess, committed["ad"], committed["li"], committed["pid"]),
                    ).fetchone()[0]
            except Exception as exc:  # noqa: BLE001
                errors.append(("get", i, repr(exc)))

        ts = [threading.Thread(target=view_it), threading.Thread(target=get_it)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        granted.append(out)

    for i in range(50):
        race(i)
    assert errors == []
    assert all(o["view"] is True for o in granted)  # the view always counts
    assert all(o["get"] == "capped_session" for o in granted)  # a second hold, never
    with psycopg.connect(migrated, autocommit=True) as c:
        extra = c.execute(
            "SELECT count(*) FROM ads.serve_hold WHERE placement_id=%s AND consumed_at IS NULL",
            (committed["pid"],),
        ).fetchone()[0]
        committed_views = c.execute(
            "SELECT coalesce(sum(n), 0) FROM ads.session_served WHERE ad_id=%s", (committed["ad"],)
        ).fetchone()[0]
        c.execute("DELETE FROM ads.ad_event WHERE placement_id=%s", (committed["pid"],))
    assert extra == 0 and committed_views == 50
