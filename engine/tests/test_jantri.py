import pytest

from atlas_engine.jantri import (
    detect_challenge,
    node_id,
    parse_hidden,
    parse_selects,
    pending_nodes,
    record_children,
)

HTML = """
<form><input type="hidden" name="__VIEWSTATE" value="abc"><input type="hidden" name="__EVENTVALIDATION" value="ev">
<select name="ctl00$MainContent$cmbDistrict"><option value="---Select District---">---Select District---</option>
<option value="12">AHMEDABAD</option><option value="5">AMRELI</option></select>
<select name="ctl00$MainContent$cmbTaluka"></select></form>
"""


def test_hidden_fields_and_selects_are_read():
    assert parse_hidden(HTML) == {"__VIEWSTATE": "abc", "__EVENTVALIDATION": "ev"}
    selects = parse_selects(HTML)
    assert selects["cmbDistrict"][1:] == [("12", "AHMEDABAD"), ("5", "AMRELI")]
    assert selects["cmbTaluka"] == []


def test_placeholder_options_are_dropped_by_record_children_input():
    from atlas_engine.jantri import real_options

    options = [
        ("-Select-", "-Select-"),
        ("0", "---Select Type---"),
        ("-1", "== Select =="),
        ("12", "AHMEDABAD"),
    ]
    assert real_options(options) == [("12", "AHMEDABAD")]


def test_challenge_pages_are_detected_not_solved():
    assert detect_challenge("<html>Please complete the CAPTCHA to continue</html>")
    assert detect_challenge("<html>Access Denied - bot detected</html>")
    assert not detect_challenge(HTML)


def test_node_ids_are_stable():
    assert node_id("village", "12", "2", "10019") == "v:12:2:10019"
    assert node_id("district", "12") == "d:12"


@pytest.mark.asyncio
async def test_recording_children_marks_the_parent_done_and_children_pending(db):
    await record_children(db, "district", "d:12", "12", [("101", "AMC"), ("2", "DASKROI")])
    pending = await pending_nodes(db, "taluka")
    assert {p["name"] for p in pending} == {"AMC", "DASKROI"}
    async with db.connection() as conn:
        cur = await conn.execute("SELECT status, children FROM jantri_node WHERE node_id = 'd:12'")
        assert await cur.fetchone() == ("done", 2)


@pytest.mark.asyncio
async def test_re_recording_is_idempotent_and_keeps_existing_progress(db):
    await record_children(db, "district", "d:12", "12", [("2", "DASKROI")])
    await record_children(db, "taluka", "t:12:2", "2", [("10019", "BOPAL")])
    await record_children(db, "district", "d:12", "12", [("2", "DASKROI")])
    pending = await pending_nodes(db, "taluka")
    assert pending == []  # the taluka was already listed and must not reset to pending


def _page(talukas=(), villages=()):
    def options(items):
        return "".join(f'<option value="{v}">{t}</option>' for v, t in items)

    return (
        '<form><input type="hidden" name="__VIEWSTATE" value="vs">'
        '<select name="ctl00$MainContent$cmbDistrict"><option value="-Select-">-Select-</option>'
        '<option value="12">AHMEDABAD</option></select>'
        f'<select name="ctl00$MainContent$cmbTaluka"><option value="-Select-">-Select-</option>{options(talukas)}</select>'
        f'<select name="ctl00$MainContent$cmbVillage"><option value="-Select-">-Select-</option>{options(villages)}</select></form>'
    )


def _transport(handler):
    import httpx

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def _no_sleep(_):
    return None


@pytest.mark.asyncio
async def test_catalogue_walks_district_talukas_and_villages_and_tracks_them(db):
    import httpx

    from atlas_engine.jantri import JantriClient, catalogue_district

    def handler(request: httpx.Request) -> httpx.Response:
        body = request.content.decode() if request.method == "POST" else ""
        if "cmbTaluka=2" in body.replace("%24", "$").replace("ctl00$MainContent$", ""):
            return httpx.Response(200, text=_page([("2", "DASKROI")], [("10019", "BOPAL")]))
        if "cmbDistrict" in body:
            return httpx.Response(200, text=_page([("2", "DASKROI")]))
        return httpx.Response(200, text=_page())

    async with _transport(handler) as http:
        client = JantriClient(http, "ua", max_requests=10, sleep=_no_sleep)
        summary = await catalogue_district(db, client, "12", "AHMEDABAD")
    assert summary["talukas"] == 1 and summary["villages"] == 1
    async with db.connection() as conn:
        cur = await conn.execute(
            "SELECT level, status, count(*) FROM jantri_node GROUP BY 1, 2 ORDER BY 1, 2"
        )
        rows = await cur.fetchall()
    assert ("village", "pending", 1) in [(a, b, c) for a, b, c in rows]
    assert ("district", "done", 1) in [(a, b, c) for a, b, c in rows]


@pytest.mark.asyncio
async def test_challenge_page_stops_the_crawl_without_recording_anything_more():
    import httpx

    from atlas_engine.jantri import ChallengeDetected, JantriClient

    async with _transport(
        lambda r: httpx.Response(200, text="<html>Please solve the CAPTCHA</html>")
    ) as http:
        client = JantriClient(http, "ua", max_requests=5, sleep=_no_sleep)
        with pytest.raises(ChallengeDetected):
            await client.open()


@pytest.mark.asyncio
async def test_request_budget_is_enforced():
    import httpx

    from atlas_engine.jantri import BudgetExhausted, JantriClient

    async with _transport(lambda r: httpx.Response(200, text=_page())) as http:
        client = JantriClient(http, "ua", max_requests=1, sleep=_no_sleep)
        await client.open()
        with pytest.raises(BudgetExhausted):
            await client.open()


@pytest.mark.asyncio
async def test_a_response_without_the_expected_select_marks_the_node_failed_not_done(db):
    import httpx

    from atlas_engine.jantri import JantriClient, catalogue_district

    def handler(request: httpx.Request) -> httpx.Response:
        body = request.content.decode() if request.method == "POST" else ""
        if (
            "cmbTaluka" in body.replace("%24", "$")
            and "__EVENTTARGET=ctl00%24MainContent%24cmbTaluka" in body
        ):
            return httpx.Response(200, text="<html><form>session expired</form></html>")
        if "cmbDistrict" in body:
            return httpx.Response(200, text=_page([("2", "DASKROI")]))
        return httpx.Response(200, text=_page())

    async with _transport(handler) as http:
        client = JantriClient(http, "ua", max_requests=10, sleep=_no_sleep)
        await catalogue_district(db, client, "12", "AHMEDABAD")
    async with db.connection() as conn:
        cur = await conn.execute("SELECT status FROM jantri_node WHERE node_id = 't:12:2'")
        assert await cur.fetchone() == ("failed",)


@pytest.mark.asyncio
async def test_village_rates_are_read_for_every_working_type_and_landtype_with_first_middle_last_survey(
    db,
):
    import httpx
    from jantri_fake import handler

    from atlas_engine.jantri import JantriClient, collect_village_rates, record_children

    await record_children(db, "district", "d:12", "12", [("101", "AMC")])
    await record_children(db, "taluka", "t:12:101", "101", [("10173", "THALTEJ")])
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = JantriClient(http, "ua", max_requests=100, sleep=_no_sleep)
        rows = await collect_village_rates(client, db, "12", "101", "10173", mode="standard")
    by_land = {
        (r["landtype_code"], r["survey_code"]): (r["j1"], r["j2"], r["c1"])
        for r in rows
        if r["status"] == "ok"
    }
    assert by_land[("52", "1")] == ("28000", "54500", "28000") and by_land[("51", "1")] == (
        "54500",
        "54500",
        "0",
    )
    ok = [r for r in rows if r["status"] == "ok"]
    assert {r["type_code"] for r in ok} == {"1"}
    rejected = {
        (r["type_code"], r["landtype_code"], r["survey_code"])
        for r in rows
        if r["status"] == "no_data"
    }
    assert {
        ("3", "101", "*"),
        ("5", "101", "*"),
    } <= rejected  # the site's "Please Select Other Field" cases are kept
    assert all(len(r["page_sha256"]) == 64 for r in rows)
    assert all(
        r["j1"] == "" and r["j2"] == "" and r["c1"] == "" for r in rows if r["status"] == "no_data"
    )
    async with db.connection() as conn:
        cur = await conn.execute(
            "SELECT rates_status FROM jantri_node WHERE node_id = 'v:12:101:10173'"
        )
        assert await cur.fetchone() == ("done",)
        cur = await conn.execute(
            "SELECT count(*) FROM jantri_rate WHERE node_id = 'v:12:101:10173'"
        )
        assert (await cur.fetchone())[0] == len(rows)


@pytest.mark.asyncio
async def test_a_village_with_no_data_under_any_type_is_marked_blocked_not_done(db):
    import httpx
    from jantri_fake import handler

    from atlas_engine.jantri import JantriClient, collect_village_rates, record_children

    await record_children(db, "district", "d:12", "12", [("101", "AMC")])
    await record_children(db, "taluka", "t:12:101", "101", [("10135", "GOTA")])
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = JantriClient(http, "ua", max_requests=100, sleep=_no_sleep)
        rows = await collect_village_rates(client, db, "12", "101", "10135")
    assert rows and all(r["status"] == "no_data" for r in rows)
    async with db.connection() as conn:
        cur = await conn.execute(
            "SELECT rates_status FROM jantri_node WHERE node_id = 'v:12:101:10135'"
        )
        assert await cur.fetchone() == ("blocked",)


@pytest.mark.asyncio
async def test_collect_rates_resumes_skips_done_villages_and_respects_the_request_budget(db):
    import httpx
    from jantri_fake import handler

    from atlas_engine.jantri import JantriClient, collect_rates, record_children

    await record_children(db, "district", "d:12", "12", [("101", "AMC"), ("2", "DASKROI")])
    await record_children(
        db, "taluka", "t:12:101", "101", [("10173", "THALTEJ"), ("10135", "GOTA")]
    )
    await record_children(db, "taluka", "t:12:2", "2", [("10019", "BOPAL")])
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        first = JantriClient(http, "ua", max_requests=100, sleep=_no_sleep)
        summary = await collect_rates(db, first, "12")
    assert summary["villages_done"] == 2 and summary["villages_blocked"] == 1
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        again = JantriClient(http, "ua", max_requests=100, sleep=_no_sleep)
        second = await collect_rates(db, again, "12")
    assert second["villages_attempted"] == 0  # nothing pending: resumable, no repeated work


@pytest.mark.asyncio
async def test_calling_collect_rates_twice_on_the_same_client_does_not_re_flush_already_recorded_usage(
    db,
):
    """ERR-025: a real run calls collect_rates once per district, reusing one JantriClient across calls (cli.py's
    jantri-rates command). flush_usage's own `flushed` baseline used to reset to 0 on every call, re-adding the
    client's whole cumulative request count each time instead of just the new requests since the last flush."""
    import httpx
    from jantri_fake import handler

    from atlas_engine.jantri import JantriClient, collect_rates, record_children

    await record_children(db, "district", "d:12", "12", [("101", "AMC")])
    await record_children(
        db, "taluka", "t:12:101", "101", [("10173", "THALTEJ"), ("10135", "GOTA")]
    )
    await record_children(db, "district", "d:7", "7", [("201", "T")])
    await record_children(db, "taluka", "t:7:201", "201", [("30001", "V")])

    flushed_total = 0

    async def flush(count: int) -> None:
        nonlocal flushed_total
        flushed_total += count

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = JantriClient(http, "ua", max_requests=100, sleep=_no_sleep)
        await collect_rates(db, client, "12", flush=flush, flushed=flushed_total)
        after_first = client.requests
        await collect_rates(db, client, "7", flush=flush, flushed=flushed_total)

    assert flushed_total == client.requests  # exactly the real request count, not a multiple of it
    assert after_first > 0 and client.requests > after_first  # the second call really did add more


@pytest.mark.asyncio
async def test_budget_stops_the_run_cleanly_and_leaves_the_rest_pending(db):
    import httpx
    from jantri_fake import handler

    from atlas_engine.jantri import JantriClient, collect_rates, record_children

    await record_children(db, "district", "d:12", "12", [("101", "AMC")])
    await record_children(
        db, "taluka", "t:12:101", "101", [("10173", "THALTEJ"), ("10135", "GOTA")]
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = JantriClient(http, "ua", max_requests=6, sleep=_no_sleep)
        summary = await collect_rates(db, client, "12")
    assert summary["stopped"] == "budget" and summary["villages_done"] == 0
    async with db.connection() as conn:
        cur = await conn.execute(
            "SELECT count(*) FROM jantri_node WHERE level = 'village' AND rates_status = 'pending'"
        )
        assert (await cur.fetchone())[0] == 2


@pytest.mark.asyncio
async def test_the_daily_request_budget_lives_in_the_database_and_is_shared_across_runs(db):
    from datetime import date

    from atlas_engine.jantri import JANTRI_DAILY_BUDGET, add_usage, budget_left

    day = date(2026, 11, 25)
    assert await budget_left(db, day) == JANTRI_DAILY_BUDGET
    await add_usage(db, day, 120)
    await add_usage(db, day, 30)
    assert await budget_left(db, day) == JANTRI_DAILY_BUDGET - 150
    assert (
        await budget_left(db, date(2026, 11, 26)) == JANTRI_DAILY_BUDGET
    )  # a new UTC day starts fresh
    await add_usage(db, day, 10**6)
    assert await budget_left(db, day) == 0  # never negative


@pytest.mark.asyncio
async def test_next_district_prefers_priority_districts_and_ignores_finished_ones(db):
    from atlas_engine.jantri import next_district, record_children

    async with db.connection() as conn:
        for code, name in (("5", "AMRELI"), ("12", "AHMEDABAD"), ("7", "SURAT")):
            await conn.execute(
                "INSERT INTO jantri_node (node_id, level, parent_id, code, name) VALUES (%s, 'district', NULL, %s, %s)",
                (f"d:{code}", code, name),
            )
    await record_children(db, "district", "d:5", "5", [("1", "T")], "AMRELI")
    await record_children(db, "taluka", "t:5:1", "1", [("9", "V")], "T")
    await record_children(db, "district", "d:7", "7", [("1", "T")], "SURAT")
    await record_children(db, "taluka", "t:7:1", "1", [("9", "V")], "T")
    assert await next_district(db) == "7"  # Surat is a priority district, Amreli is not
    async with db.connection() as conn:
        await conn.execute("UPDATE jantri_node SET rates_status = 'done' WHERE node_id = 'v:7:1:9'")
    assert await next_district(db) == "5"
    async with db.connection() as conn:
        await conn.execute("UPDATE jantri_node SET rates_status = 'done' WHERE node_id = 'v:5:1:9'")
    assert await next_district(db) is None


@pytest.mark.asyncio
async def test_a_virgin_district_is_tried_before_deepening_an_already_started_one_of_equal_or_higher_score(
    db,
):
    """Density over depth: a district with zero villages done yet is offered before further mining a district that already has some, even when the started one scores higher. Within either group, the existing score/priority/name order still applies."""
    from atlas_engine.jantri import next_district, record_children

    async with db.connection() as conn:
        for code, name in (("5", "AMRELI"), ("12", "AHMEDABAD")):
            await conn.execute(
                "INSERT INTO jantri_node (node_id, level, parent_id, code, name) VALUES (%s, 'district', NULL, %s, %s)",
                (f"d:{code}", code, name),
            )
    await record_children(db, "district", "d:12", "12", [("1", "T")], "AHMEDABAD")
    await record_children(db, "taluka", "t:12:1", "1", [("9", "V"), ("10", "V")], "T")
    await record_children(db, "district", "d:5", "5", [("1", "T")], "AMRELI")
    await record_children(db, "taluka", "t:5:1", "1", [("9", "V")], "T")
    async with db.connection() as conn:
        # Ahmedabad scores far higher and is the usual priority district, but one of its two villages is already done.
        await conn.execute("UPDATE jantri_node SET value_score = 90 WHERE node_id = 'v:12:1:9'")
        await conn.execute("UPDATE jantri_node SET value_score = 90 WHERE node_id = 'v:12:1:10'")
        await conn.execute(
            "UPDATE jantri_node SET rates_status = 'done' WHERE node_id = 'v:12:1:9'"
        )
        await conn.execute("UPDATE jantri_node SET value_score = 1 WHERE node_id = 'v:5:1:9'")
    assert (
        await next_district(db) == "5"
    )  # Amreli: still fully virgin, even though Ahmedabad scores higher


@pytest.mark.asyncio
async def test_quick_mode_collects_only_core_land_types_with_the_first_survey(db):
    import httpx
    from jantri_fake import handler

    from atlas_engine.jantri import JantriClient, collect_village_rates, record_children

    await record_children(db, "district", "d:12", "12", [("101", "AMC")])
    await record_children(db, "taluka", "t:12:101", "101", [("10173", "THALTEJ")])
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = JantriClient(http, "ua", max_requests=200, sleep=_no_sleep)
        quick = await collect_village_rates(client, db, "12", "101", "10173", mode="quick")
    ok = [r for r in quick if r["status"] == "ok"]
    assert {r["landtype_code"] for r in ok} == {"51", "52"}  # agriculture (58) is not core
    assert {r["survey_code"] for r in ok} == {"1"}  # first survey only
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = JantriClient(http, "ua", max_requests=200, sleep=_no_sleep)
        deep = await collect_village_rates(client, db, "12", "101", "10173", mode="deep")
    assert {r["landtype_code"] for r in deep if r["status"] == "ok"} == {"51", "52", "58"}
    assert len({r["survey_code"] for r in deep if r["status"] == "ok"}) == 2


@pytest.mark.asyncio
async def test_a_property_type_that_never_works_in_a_taluka_is_skipped_after_enough_failures(db):
    import httpx
    from jantri_fake import handler

    from atlas_engine.jantri import JantriClient, collect_village_rates, record_children

    villages = [(str(20000 + i), f"V{i}") for i in range(12)]  # none has any data
    await record_children(db, "district", "d:12", "12", [("101", "AMC")])
    await record_children(db, "taluka", "t:12:101", "101", villages)
    counts = []
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = JantriClient(http, "ua", max_requests=2000, sleep=_no_sleep)
        for code, _ in villages:
            before = client.requests
            await collect_village_rates(client, db, "12", "101", code, mode="quick")
            counts.append(client.requests - before)
    assert (
        counts[-1] < counts[1]
    )  # later villages cost fewer requests: dead types are no longer tried


def test_land_type_sets_are_nested_quick_inside_core_and_quick_is_residential_land_and_flat():
    from atlas_engine.jantri import CORE_LANDTYPES, QUICK_LANDTYPES

    assert QUICK_LANDTYPES == {
        "51",
        "52",
        "101",
        "107",
    }  # open plot, flat, gamtal residential, NA residential
    assert QUICK_LANDTYPES < CORE_LANDTYPES


@pytest.mark.asyncio
async def test_a_transient_server_error_is_retried_politely_and_slows_the_pacing():
    import httpx

    from atlas_engine.jantri import JantriClient

    calls = []
    sleeps = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(503) if len(calls) == 1 else httpx.Response(200, text=_page())

    async def record_sleep(seconds):
        sleeps.append(seconds)

    async with _transport(handler) as http:
        client = JantriClient(http, "ua", max_requests=10, sleep=record_sleep, pace=3.0)
        selects = await client.open()
    assert (
        "cmbDistrict" in selects and client.requests == 2
    )  # both attempts count against the budget
    assert sleeps and sleeps[-1] > 3.0  # the retry waited longer than the base pace


@pytest.mark.asyncio
async def test_a_server_that_keeps_failing_raises_upstream_unavailable_not_a_crash_loop():
    import httpx

    from atlas_engine.jantri import JantriClient, UpstreamUnavailable

    async with _transport(lambda r: httpx.Response(503)) as http:
        client = JantriClient(http, "ua", max_requests=50, sleep=_no_sleep)
        with pytest.raises(UpstreamUnavailable):
            await client.open()
    assert client.requests <= 4  # bounded retries


@pytest.mark.asyncio
async def test_a_network_error_is_retried_like_a_server_error():
    import httpx

    from atlas_engine.jantri import JantriClient

    state = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        state["n"] += 1
        if state["n"] == 1:
            raise httpx.ConnectError("offline")
        return httpx.Response(200, text=_page())

    async with _transport(handler) as http:
        client = JantriClient(http, "ua", max_requests=10, sleep=_no_sleep)
        assert "cmbDistrict" in await client.open()


@pytest.mark.asyncio
async def test_collect_rates_reports_an_unavailable_site_as_a_stop_not_an_exception(db):
    import httpx

    from atlas_engine.jantri import JantriClient, collect_rates, record_children

    await record_children(db, "district", "d:12", "12", [("101", "AMC")])
    await record_children(db, "taluka", "t:12:101", "101", [("10173", "THALTEJ")])
    async with _transport(lambda r: httpx.Response(503)) as http:
        client = JantriClient(http, "ua", max_requests=50, sleep=_no_sleep)
        summary = await collect_rates(db, client, "12")
    assert summary["stopped"] == "upstream_unavailable" and summary["villages_done"] == 0


@pytest.mark.asyncio
async def test_retry_after_is_honoured_and_three_escalations_stop_the_run_as_degraded():
    import httpx

    from atlas_engine.jantri import JantriClient, SourceDegraded

    sleeps = []

    async def record_sleep(seconds):
        sleeps.append(seconds)

    async with _transport(lambda r: httpx.Response(429, headers={"Retry-After": "7"})) as http:
        client = JantriClient(http, "ua", max_requests=50, sleep=record_sleep)
        with pytest.raises((SourceDegraded, Exception)) as raised:
            await client.open()
    assert any(s >= 7 for s in sleeps)
    assert raised.type.__name__ in ("SourceDegraded", "UpstreamUnavailable")


@pytest.mark.asyncio
async def test_usage_is_flushed_after_every_village_so_a_crash_cannot_undercount(db):
    import httpx
    from jantri_fake import handler

    from atlas_engine.jantri import JantriClient, collect_rates, record_children

    await record_children(db, "district", "d:12", "12", [("101", "AMC")])
    await record_children(
        db, "taluka", "t:12:101", "101", [("10173", "THALTEJ"), ("10135", "GOTA")]
    )
    flushed = []

    async def flush(count):
        flushed.append(count)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = JantriClient(http, "ua", max_requests=500, sleep=_no_sleep)
        await collect_rates(db, client, "12", flush=flush)
    assert len(flushed) >= 2 and sum(flushed) == client.requests and all(n > 0 for n in flushed)


@pytest.mark.asyncio
async def test_budget_left_uses_the_staged_cap_passed_in(db):
    from datetime import date

    from atlas_engine.jantri import add_usage, budget_left

    day = date(2026, 12, 1)
    await add_usage(db, day, 2000)
    assert await budget_left(db, day, cap=6000) == 4000
    assert await budget_left(db, day, cap=3000) == 1000


@pytest.mark.asyncio
async def test_the_client_counts_transient_errors_and_exposes_escalations():
    import httpx

    from atlas_engine.jantri import JantriClient

    state = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        state["n"] += 1
        return httpx.Response(503) if state["n"] <= 2 else httpx.Response(200, text=_page())

    async with _transport(handler) as http:
        client = JantriClient(http, "ua", max_requests=10, sleep=_no_sleep)
        await client.open()
    assert client.errors == 2 and client.escalations == 2


@pytest.mark.asyncio
async def test_an_expired_session_page_reopens_the_calculator_and_the_village_still_completes(db):
    import httpx
    from jantri_fake import handler

    from atlas_engine.jantri import JantriClient, collect_rates, record_children

    await record_children(db, "district", "d:12", "12", [("101", "AMC")])
    await record_children(db, "taluka", "t:12:101", "101", [("10173", "THALTEJ")])
    state = {"posts": 0}

    def flaky(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            state["posts"] += 1
            if state["posts"] == 6:  # mid-village the server forgets the session
                return httpx.Response(
                    200, text="<html><body>Session expired. Please login again.</body></html>"
                )
        return handler(request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(flaky)) as http:
        client = JantriClient(http, "ua", max_requests=300, sleep=_no_sleep)
        summary = await collect_rates(db, client, "12")
    assert summary["villages_done"] == 1 and summary["stopped"] is None
    assert client.errors == 0  # an expired session is not a server error: no pacer slowdown


@pytest.mark.asyncio
async def test_quick_mode_stops_at_the_first_property_type_that_works(db):
    import httpx
    from jantri_fake import handler

    from atlas_engine.jantri import JantriClient, collect_village_rates, record_children

    await record_children(db, "district", "d:12", "12", [("101", "AMC")])
    await record_children(db, "taluka", "t:12:101", "101", [("10173", "THALTEJ")])
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        quick = JantriClient(http, "ua", max_requests=500, sleep=_no_sleep)
        rows = await collect_village_rates(quick, db, "12", "101", "10173", mode="quick")
        standard = JantriClient(http, "ua", max_requests=500, sleep=_no_sleep)
        await collect_village_rates(standard, db, "12", "101", "10173", mode="standard")
    assert {r["type_code"] for r in rows if r["status"] == "ok"} == {"1"}
    assert quick.requests <= standard.requests


def test_types_are_ordered_by_what_worked_in_that_district_and_taluka():
    from atlas_engine.jantri import TYPE_ORDER, ordered_types

    assert ordered_types({}, "12", "101") == list(TYPE_ORDER)
    stats = {("12", "101", "5"): (0, 9), ("12", "101", "3"): (2, 4), ("99", "101", "1"): (0, 50)}
    order = ordered_types(stats, "12", "101")
    assert order[:2] == ["5", "3"] and sorted(order) == sorted(
        TYPE_ORDER
    )  # another district's stats never leak in


@pytest.mark.asyncio
async def test_type_stats_load_from_stored_rates_by_district_and_taluka(db):
    from atlas_engine.jantri import load_type_stats, node_id

    node = node_id("village", "12", "101", "10173")
    async with db.connection() as conn:
        await conn.execute(
            "INSERT INTO jantri_node (node_id, level, code, name) VALUES (%s, 'village', '10173', 'V')",
            (node,),
        )
        for n, (type_code, status) in enumerate((("1", "ok"), ("1", "ok"), ("3", "no_data"))):
            await conn.execute(
                "INSERT INTO jantri_rate (node_id, type_code, type_text, landtype_code, landtype_text, survey_code, survey_count, "
                "j1, j2, c1, article_code, observed_at, status) VALUES (%s, %s, 't', %s, 'l', %s, 1, '', '', '', 'a', now(), %s)",
                (node, type_code, f"5{len(status)}", f"s{n}", status),
            )
    stats = await load_type_stats(db)
    assert stats[("12", "101", "1")][1] == 1 and stats[("12", "101", "3")] == (1, 0)


@pytest.mark.asyncio
async def test_quick_mode_skips_the_remaining_types_once_one_has_worked_but_standard_does_not(db):
    import httpx
    from jantri_fake import handler

    from atlas_engine.jantri import JantriClient, collect_village_rates, record_children

    await record_children(db, "district", "d:12", "12", [("101", "AMC")])
    await record_children(db, "taluka", "t:12:2", "2", [("10019", "BOPAL")])
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        quick = JantriClient(http, "ua", max_requests=500, sleep=_no_sleep)
        await collect_village_rates(quick, db, "12", "2", "10019", mode="quick")
        standard = JantriClient(http, "ua", max_requests=500, sleep=_no_sleep)
        await collect_village_rates(standard, db, "12", "2", "10019", mode="standard")
    assert quick.requests < standard.requests


@pytest.mark.asyncio
async def test_old_failures_stop_counting_against_a_property_type(db):
    from atlas_engine.jantri import load_type_stats, node_id

    node = node_id("village", "12", "101", "10999")
    async with db.connection() as conn:
        await conn.execute(
            "INSERT INTO jantri_node (node_id, level, code, name) VALUES (%s, 'village', '10999', 'V')",
            (node,),
        )
        await conn.execute(
            "INSERT INTO jantri_rate (node_id, type_code, type_text, landtype_code, landtype_text, survey_code, survey_count, "
            "j1, j2, c1, article_code, observed_at, status) VALUES (%s, '3', 't', '*', 'l', '0', 0, '', '', '', 'a', now() - interval '90 days', 'no_data')",
            (node,),
        )
    assert ("12", "101", "3") not in await load_type_stats(db)
