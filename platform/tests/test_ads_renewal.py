# ruff: noqa: F811, F401, RUF059
"""Codex: a slot the reader reaches after its 2 minute hold lapsed stays billable by renewal,
under the exact cap rules, with a new one-use token."""

import threading

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg_pool import ConnectionPool

from atlas_platform.ads import api as ads_api
from atlas_platform.ads import policy, tokens
from atlas_platform.api.app import create_app
from tests.test_ads_delivery import PAGE, beacon, client, clock, live, make_line_item, view
from tests.test_ads_holds import BOT, PHONE, capped_item, expire_holds, holds, live_holds, served
from tests.test_ads_model import adb, advertiser
from tests.test_ads_reservation import committed

HDR = {"user-agent": PHONE}


def renew(client, slot, ua=PHONE, **override):
    body = {
        "page": PAGE, "slot": slot["slot"], "placement_id": slot["placement_id"],
        "issued_at": slot["issued_at"], "hold_id": slot["hold_id"],
        "view_token": slot["view_token"],
    }  # fmt: skip
    body.update(override)
    return client.post("/api/v1/ads/hold/renew", json=body, headers={"user-agent": ua}).json()


def renewed_view(slot, answer):
    """The slot as the page holds it after a successful renewal."""
    keys = ("hold_id", "issued_at", "view_token")
    return {"strip": {**slot, **{k: answer[k] for k in keys}}}


def expires_in(conn, hold_id):
    return conn.execute(
        "SELECT extract(epoch FROM expires_at - now()) FROM ads.serve_hold WHERE id=%s", (hold_id,)
    ).fetchone()[0]


def test_a_live_hold_is_extended_and_the_new_token_counts_once(adb, client, clock):
    li, pid = capped_item(adb, cap=5)
    _, v = view(client, sid="sess-0001")
    adb.execute("UPDATE ads.serve_hold SET expires_at = now() + interval '10 seconds'")
    answer = renew(client, v["strip"])
    assert answer["status"] == "renewed" and answer["hold_id"] == v["strip"]["hold_id"]
    assert expires_in(adb, answer["hold_id"]) > 100  # two more minutes
    assert beacon(client, pid, clock, via=renewed_view(v["strip"], answer)) is True
    assert beacon(client, pid, clock, via=renewed_view(v["strip"], answer)) is False
    assert served(adb, li) == 1 and live_holds(adb) == 0


def test_a_view_three_minutes_in_counts_once_after_the_hold_was_reacquired(adb, client, clock):
    li, pid = capped_item(adb, cap=5)
    _, v = view(client, sid="sess-0001")
    expire_holds(adb)
    clock["now"] += 180
    assert beacon(client, pid, clock, via=v) is False  # without renewal the view is not billable
    answer = renew(client, v["strip"])
    assert answer["status"] == "reacquired" and answer["hold_id"] != v["strip"]["hold_id"]
    assert beacon(client, pid, clock, via=renewed_view(v["strip"], answer)) is True
    assert beacon(client, pid, clock, via=renewed_view(v["strip"], answer)) is False
    assert served(adb, li) == 1


def test_a_view_ten_minutes_in_after_two_renewals_counts_once(adb, client, clock):
    li, pid = capped_item(adb, cap=5)
    _, v = view(client, sid="sess-0001")
    first = renew(client, v["strip"])  # at the viewport edge: live, extended
    assert first["status"] == "renewed"
    expire_holds(adb)  # the reader dawdles; it lapses again
    clock["now"] += 600
    second = renew(client, renewed_view(v["strip"], first)["strip"])
    assert second["status"] == "reacquired"
    assert beacon(client, pid, clock, via=renewed_view(v["strip"], second)) is True
    assert served(adb, li) == 1 and live_holds(adb) == 0


def test_a_hold_chain_allows_at_most_three_renewals(adb, client, clock):
    _, pid = capped_item(adb, cap=5)
    _, v = view(client, sid="sess-0001")
    slot = v["strip"]
    for _ in range(3):
        answer = renew(client, slot)
        assert answer["status"] in ("renewed", "reacquired")
        slot = renewed_view(slot, answer)["strip"]
        expire_holds(adb)
    assert renew(client, slot) == {"status": "unavailable"}


def test_renewal_when_the_cap_is_exhausted_is_unavailable_and_not_billable(adb, client, clock):
    li, pid = capped_item(adb, cap=1)
    _, a = view(client, sid="visitor-aaa")
    expire_holds(adb)
    assert view(client, sid="visitor-bbb")[1]["strip"]["kind"] == "sponsored"  # took the freed unit
    assert renew(client, a["strip"]) == {"status": "unavailable"}
    assert beacon(client, pid, clock, sid="visitor-aaa", via=a) is False  # shown, not billable
    ads_api.flush_app(client.app)
    got = adb.execute(
        "SELECT sum(n) FROM ads.delivery_daily WHERE reason='expired_cap_exhausted'"
    ).fetchone()[0]
    assert got == 1


def test_a_consumed_forged_or_foreign_hold_is_not_renewable(adb, client, clock):
    _, pid = capped_item(adb, cap=5)
    _, v = view(client, sid="sess-0001")
    assert renew(client, v["strip"], view_token="0" * 64) == {"status": "unavailable"}  # forged
    assert renew(client, v["strip"], hold_id="f" * 32) == {"status": "unavailable"}
    assert beacon(client, pid, clock, via=v) is True
    assert renew(client, v["strip"]) == {"status": "unavailable"}  # already a counted view


def test_renewals_pass_the_same_bot_and_burst_filters_as_a_page_view(
    adb, client, clock, monkeypatch
):
    _, pid = capped_item(adb, cap=5)
    _, v = view(client, sid="sess-0001")
    adb.execute("UPDATE ads.serve_hold SET expires_at = now() + interval '10 seconds'")
    assert renew(client, v["strip"], ua=BOT) == {"status": "unavailable"}
    assert expires_in(adb, v["strip"]["hold_id"]) < 20  # untouched
    monkeypatch.setattr(ads_api, "client_ip", lambda request: "10.9.9.9")
    answers = [renew(client, v["strip"])["status"] for _ in range(35)]
    assert answers[0] in ("renewed", "limit") and answers[-1] == "unavailable"


def test_concurrent_renewals_never_pass_the_cap(committed, public_login_dsn, migrated):
    with psycopg.connect(migrated, autocommit=True) as owner:
        ids = [
            owner.execute(
                "INSERT INTO ads.serve_hold (placement_id, line_item_id, ad_id, day, expires_at)"
                " SELECT p.id, p.line_item_id, p.ad_id, CURRENT_DATE, now() - interval '1 minute'"
                " FROM ads.placement p WHERE p.id=%s RETURNING id",
                (committed["pid"],),
            ).fetchone()[0]
            for _ in range(10)
        ]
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
    import time

    issued = int(time.time()) // 60 * 60
    answers, gate = [], threading.Barrier(10)

    def go(hold_id):
        slot = {
            "slot": "strip", "placement_id": committed["pid"], "issued_at": issued,
            "hold_id": hold_id,
            "view_token": tokens.sign(committed["pid"], "res/test/page", "strip", issued, hold_id),
        }  # fmt: skip
        c = TestClient(app)
        gate.wait()
        answers.append(renew(c, slot, page="res/test/page")["status"])

    ts = [threading.Thread(target=go, args=(h,)) for h in ids]
    [t.start() for t in ts]
    [t.join() for t in ts]
    pool.close()
    assert answers.count("reacquired") == 1 and answers.count("unavailable") == 9
    with psycopg.connect(migrated, autocommit=True) as c:
        live_holds = c.execute(
            "SELECT count(*) FROM ads.serve_hold WHERE consumed_at IS NULL AND expires_at > now()"
            " AND placement_id=%s",
            (committed["pid"],),
        ).fetchone()[0]
    assert live_holds == 1  # cap of 1: exactly one live hold, however many renewed at once


def test_concurrent_renew_and_impression_on_one_hold_never_deadlock(committed, migrated):
    """50 races, a hold that is still live: the view counts exactly once, nothing deadlocks."""
    import datetime

    with psycopg.connect(migrated, autocommit=True) as owner:
        owner.execute(
            "UPDATE ads.line_item SET impression_cap = 1000 WHERE id=%s", (committed["li"],)
        )
    errors, results = [], []

    def race(i):
        with psycopg.connect(migrated, autocommit=True) as owner:
            hold = owner.execute(
                "INSERT INTO ads.serve_hold (placement_id, line_item_id, ad_id, session_id, day,"
                " expires_at) VALUES (%s, %s, %s, %s, CURRENT_DATE, now() + interval '2 minutes')"
                " RETURNING id",
                (committed["pid"], committed["li"], committed["ad"], f"sess-lock-{i:03d}"),
            ).fetchone()[0]
        gate = threading.Barrier(2)
        out = {}

        def renew_it():
            try:
                with psycopg.connect(migrated, autocommit=True) as c:
                    c.execute("SET lock_timeout = '2s'")
                    gate.wait()
                    out["renew"] = c.execute(
                        "SELECT status FROM ads.renew_hold(%s, %s, CURRENT_DATE)",
                        (hold, committed["pid"]),
                    ).fetchone()[0]
            except Exception as exc:  # noqa: BLE001 - the test reports every failure kind
                errors.append(("renew", i, repr(exc)))

        def view_it():
            try:
                with psycopg.connect(migrated, autocommit=True) as c:
                    c.execute("SET lock_timeout = '2s'")
                    gate.wait()
                    out["view"] = c.execute(
                        "SELECT ads.record_event(%s, 'res/test/page', 'strip', %s, 'impression',"
                        " now() + make_interval(mins => %s), 2000, 0.9, 'tok', CURRENT_DATE, %s)",
                        (f"sess-lock-{i:03d}", committed["pid"], i, hold),
                    ).fetchone()[0]
            except Exception as exc:  # noqa: BLE001
                errors.append(("view", i, repr(exc)))

        ts = [threading.Thread(target=renew_it), threading.Thread(target=view_it)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        results.append((hold, out))

    for i in range(50):
        race(i)
    assert errors == []
    assert all(out.get("view") is True for _, out in results)  # every view counted, once
    assert all(out["renew"] in ("renewed", "consumed") for _, out in results)
    with psycopg.connect(migrated, autocommit=True) as c:
        served_now = c.execute(
            "SELECT served FROM ads.line_item_served WHERE line_item_id=%s", (committed["li"],)
        ).fetchone()[0]
        stored = c.execute(
            "SELECT count(*) FROM ads.ad_event WHERE placement_id=%s AND event_type='impression'",
            (committed["pid"],),
        ).fetchone()[0]
        unconsumed = c.execute(
            "SELECT count(*) FROM ads.serve_hold WHERE placement_id=%s AND consumed_at IS NULL",
            (committed["pid"],),
        ).fetchone()[0]
        c.execute("DELETE FROM ads.ad_event WHERE placement_id=%s", (committed["pid"],))
    assert served_now == 50 and stored == 50 and unconsumed == 0


def test_concurrent_renew_and_late_impression_on_an_expired_hold_stay_consistent(
    committed, migrated
):
    """The hold lapsed: the renewal re-acquires, the late beacon on the OLD hold counts nothing."""
    with psycopg.connect(migrated, autocommit=True) as owner:
        owner.execute(
            "UPDATE ads.line_item SET impression_cap = 1000 WHERE id=%s", (committed["li"],)
        )
    errors, outcomes = [], []

    def one(i):
        with psycopg.connect(migrated, autocommit=True) as owner:
            hold = owner.execute(
                "INSERT INTO ads.serve_hold (placement_id, line_item_id, ad_id, session_id, day,"
                " expires_at) VALUES (%s, %s, %s, %s, CURRENT_DATE, now() - interval '1 minute')"
                " RETURNING id",
                (committed["pid"], committed["li"], committed["ad"], f"sess-late-{i:03d}"),
            ).fetchone()[0]
        gate, out = threading.Barrier(2), {}

        def renew_it():
            try:
                with psycopg.connect(migrated, autocommit=True) as c:
                    c.execute("SET lock_timeout = '2s'")
                    gate.wait()
                    out["renew"] = c.execute(
                        "SELECT status FROM ads.renew_hold(%s, %s, CURRENT_DATE)",
                        (hold, committed["pid"]),
                    ).fetchone()[0]
            except Exception as exc:  # noqa: BLE001
                errors.append(("renew", repr(exc)))

        def view_it():
            try:
                with psycopg.connect(migrated, autocommit=True) as c:
                    c.execute("SET lock_timeout = '2s'")
                    gate.wait()
                    out["view"] = c.execute(
                        "SELECT ads.record_event(%s, 'res/test/page', 'strip', %s, 'impression',"
                        " now() + make_interval(mins => %s), 2000, 0.9, 'tok', CURRENT_DATE, %s)",
                        (f"sess-late-{i:03d}", committed["pid"], 100 + i, hold),
                    ).fetchone()[0]
            except Exception as exc:  # noqa: BLE001
                errors.append(("view", repr(exc)))

        ts = [threading.Thread(target=renew_it), threading.Thread(target=view_it)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        outcomes.append(out)

    for i in range(25):
        one(i)
    assert errors == []
    assert all(o["view"] is False and o["renew"] == "reacquired" for o in outcomes)
    with psycopg.connect(migrated, autocommit=True) as c:
        counted = c.execute(
            "SELECT served FROM ads.line_item_served WHERE line_item_id=%s", (committed["li"],)
        ).fetchone()[0]
    assert counted == 0


@pytest.mark.parametrize("stop", ["kill-ad", "kill-advertiser", "kill-placement", "pause", "ended"])
def test_renewal_of_a_stopped_ad_gives_no_token_and_releases_the_hold(adb, client, clock, stop):
    adv = advertiser(adb)
    li = make_line_item(adb, adv, impression_cap=5)
    ad_id, pid = live(adb, adv, li=li)
    _, v = view(client, sid="sess-0001")
    assert holds(adb) == 1
    if stop.startswith("kill-"):
        scope, target = {"kill-ad": ("ad", ad_id), "kill-advertiser": ("advertiser", adv),
                         "kill-placement": ("placement", pid)}[stop]  # fmt: skip
        policy.kill(adb, scope, target, True, reason="complaint", actor="nash")
    elif stop == "pause":
        adb.execute("UPDATE ads.placement SET paused=true WHERE id=%s", (pid,))
    else:
        adb.execute("UPDATE ads.placement SET during='[2026-12-01,2027-01-15)' WHERE id=%s", (pid,))
    # the hold is still live (renewed "immediately before expiry"): it must not be extended
    answer = renew(client, v["strip"])
    assert answer == {"status": "killed"}  # no token, no hold id
    assert holds(adb) == 0  # released
    assert beacon(client, pid, clock, via=v) is False  # the old token counts nothing
    assert served(adb, li) == 0
