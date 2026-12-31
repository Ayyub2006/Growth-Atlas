"""Public ad endpoints. Both degrade silently: a page must never break because of an ad."""

import logging

from fastapi import APIRouter, BackgroundTasks, FastAPI, Request, Response

from atlas_platform.ads import delivery, delivery_log, events, serving, tokens
from atlas_platform.ads.conn import ad_conn, app_conn, writable
from atlas_platform.commercial import commercial_live

log = logging.getLogger("atlas.ads")
router = APIRouter(prefix="/api/v1")
feed_router = APIRouter(prefix="/api/v1")  # the one read that is never gated: it answers house slots while COMMERCIAL_LIVE is off
_TOTALS = "__totals__"


def _respond(page: str, slots: list[dict]) -> Response:
    """Per-view decisions (caps, pacing, reservations) must never be reused by a browser or CDN:
    no-store, no ETag, no 304. Only the candidate rows are cached, inside the process."""
    body = serving.encode(page, slots)
    return Response(body, media_type="application/json", headers={"Cache-Control": "no-store"})


def _state(app: FastAPI):
    state = app.state
    if not hasattr(state, "ad_cache"):
        state.ad_cache = serving.CandidateCache()
        state.delivery_log = delivery_log.DeliveryLog()
        state.measured = delivery_log.MinuteDedupe()
        state.burst = delivery_log.BurstLimiter()
    return state


def _session(request: Request) -> str | None:
    """The per-tab id the page sends (random, sessionStorage only, never persisted or linked to a
    visitor). It is used for frequency counting and beacon dedupe inside that tab. Under DNT /
    Sec-GPC the page sends a fresh tab id and nothing else changes: no cookie, no profile. A
    request without a valid id is simply sessionless (no frequency cap)."""
    sid = request.headers.get("x-atlas-session") or request.query_params.get("sid")
    if sid and 8 <= len(sid) <= 64 and sid.replace("-", "").replace("_", "").isalnum():
        return sid
    return None


def _device(request: Request) -> str:
    ua = (request.headers.get("user-agent") or "").lower()
    return "mobile" if any(m in ua for m in ("mobi", "android", "iphone")) else "desktop"


def flush_app(app: FastAPI) -> int:
    """Write pending delivery counters (also used by tests). Never raises."""
    st = _state(app)
    try:
        with app_conn(app) as conn:
            return delivery_log.flush(conn, st.delivery_log)
    except Exception as exc:  # noqa: BLE001 - counters are best effort and are kept for retry
        log.warning("delivery counters not flushed: %s", type(exc).__name__)
        return 0


def _flush_if_due(app: FastAPI) -> None:
    if _state(app).delivery_log.due():
        flush_app(app)


def _reserver(conn, ctx: delivery.Ctx, day, holds: dict, on_hold):
    """Take a HOLD for every pick (ads.place_hold): an unpredictable per-view id, valid for 2 min,
    counted against the caps while it lives. The view's beacon must consume exactly that hold
    to be counted, so a replayed or forged token counts nothing, and a GET that never becomes a
    view merely expires. Runs inside the caller's single write transaction; a database error
    propagates: serve nothing."""

    def reserve(c: dict) -> bool:
        freq = c.get("freq_cap") if ctx.session else None
        cap = c.get("impression_cap") if c.get("line_item_id") else None
        status, hold_id = conn.execute(
            "SELECT * FROM ads.place_hold(%s::text, %s::bigint, %s::integer, %s::bigint,"
            " %s::bigint, %s::bigint, %s::date)",
            (ctx.session, c["ad_id"], freq, c.get("line_item_id"), cap, c["placement_id"], day),
        ).fetchone()
        if status != "ok":
            return False
        holds[c["placement_id"]] = hold_id
        on_hold(c)
        return True

    return reserve


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _is_prefetch(request: Request) -> bool:
    return any(
        "prefetch" in request.headers.get(h, "").lower()
        for h in ("purpose", "sec-purpose", "x-moz", "x-purpose")
    )


def _not_a_view(request: Request, st, epoch: int, session: str | None) -> str | None:
    """Reason a request must never touch a cap: a bot, a browser prefetch, or a burst."""
    if events.is_bot(request.headers.get("user-agent")) or _is_prefetch(request):
        return "bot"
    ok_ip = st.burst.allow("ip:" + client_ip(request), epoch)
    ok_session = st.burst.allow("sid:" + session, epoch) if session else True
    return None if ok_ip and ok_session else "throttled"


@feed_router.get("/pages/{path:path}/ads")
def page_ads(path: str, request: Request, background: BackgroundTasks) -> Response:
    if not commercial_live():  # nothing is sold yet: a quiet 200 of house slots, no database, no console error in the visitor's browser
        return _respond(path[: serving.MAX_PAGE_LEN], serving.placeholders())
    page = serving.normalise_page(path)
    if page is None:
        return _respond(path[: serving.MAX_PAGE_LEN], serving.placeholders())
    session = _session(request)
    try:
        st = _state(request.app)
        day = serving.today_ist()
        epoch = serving.now_epoch()
        refused = _not_a_view(request, st, epoch, session)
        if refused:  # house ads, no decision, no hold: nothing a non-view does can burn a cap
            st.delivery_log.add(day, page, "*", 0, refused)
            return _respond(page, serving.placeholders())
        candidates = st.ad_cache.get(page)
        totals = st.ad_cache.get(_TOTALS)
        with ad_conn(request) as conn:
            if candidates is None:
                candidates = serving.fetch_candidates(conn, page, day)
                st.ad_cache.put(page, candidates)
            if totals is None:
                totals = serving.fetch_totals(conn, day)
                st.ad_cache.put(_TOTALS, totals)
            live = serving.fetch_live(conn, sorted({c["placement_id"] for c in candidates}))
            candidates = [
                c if c["placement_id"] in live else {**c, "killed": True} for c in candidates
            ]

            def held(c):
                st.delivery_log.add(day, page, c["slot"], c["placement_id"], "reserved")

            ctx = delivery.Ctx(
                epoch=epoch,
                device=_device(request),
                ptype=request.query_params.get("ptype"),
                session=session,
                line_totals=delivery.line_totals(totals),
            )
            holds: dict = {}
            reserve = _reserver(conn, ctx, day, holds, held)
            with writable(conn):  # one write transaction for all of this view's holds
                decision = delivery.decide_page(candidates, ctx, reserve=reserve)
        slots = serving.render(decision, epoch, page, holds)
    except Exception as exc:  # noqa: BLE001 - the contract is "never break the page"
        log.warning("ad server degraded to house slots: %s", type(exc).__name__)
        return _respond(page, serving.placeholders())
    for r in decision.reasons:
        st.delivery_log.add(day, page, r.slot, r.placement_id, r.reason)

    background.add_task(_flush_if_due, request.app)
    return _respond(page, slots)


@router.post("/ads/events", status_code=202)
def ad_event(beacon: events.Beacon, request: Request) -> dict:
    if events.is_bot(request.headers.get("user-agent")):
        return {"counted": False}
    now = events.now_epoch()
    if not tokens.verify(beacon.placement_id, beacon.page, beacon.slot, beacon.issued_at,
                         beacon.hold_id, beacon.view_token, now=now):  # fmt: skip
        return {"counted": False}
    st = _state(request.app)
    if beacon.event == "impression" and st.measured.first_time(
        beacon.hold_id, beacon.placement_id, now
    ):  # a measurable view, counted once per VIEW (hold), whatever session ids are replayed
        st.delivery_log.add(
            events.ist_day(now), beacon.page.strip("/").lower(), beacon.slot,
            beacon.placement_id, "measurable",
        )  # fmt: skip
    if not events.is_viewable(beacon):
        return {"counted": False}
    try:
        with ad_conn(request) as conn:
            return {"counted": events.record(conn, beacon)}
    except Exception as exc:  # noqa: BLE001 - a beacon is best effort
        log.warning("ad beacon dropped: %s", type(exc).__name__)
        return {"counted": False}


_RENEWED = ("renewed", "reacquired")


@router.post("/ads/hold/renew")
def renew_hold(req: events.RenewRequest, request: Request) -> dict:
    """Keep a slot billable as the reader approaches it. Same bot, prefetch and burst filters as
    the page GET; the old token must be genuine. A live hold is extended, an expired one is
    re-acquired under the exact cap rules and comes with a NEW one-use token. When the cap is
    exhausted the answer is {"status": "unavailable"}: the slot may stay on screen but cannot be
    billed (logged as expired_cap_exhausted). At most 3 renewals per hold chain."""
    unavailable = {"status": "unavailable"}
    now = events.now_epoch()
    st = _state(request.app)
    day = events.ist_day(now)
    page = req.page.strip("/").lower()
    if _not_a_view(request, st, now, None):
        return unavailable
    if not tokens.verify(req.placement_id, req.page, req.slot, req.issued_at, req.hold_id,
                         req.view_token, now=now):  # fmt: skip
        return unavailable
    try:
        with ad_conn(request) as conn, writable(conn):
            status, hold_id = conn.execute(
                "SELECT * FROM ads.renew_hold(%s::text, %s::bigint, %s::date)",
                (req.hold_id, req.placement_id, day),
            ).fetchone()
    except Exception as exc:  # noqa: BLE001 - a renewal is best effort; the page is unaffected
        log.warning("hold renewal failed: %s", type(exc).__name__)
        return unavailable
    if status == "killed":  # the ad was stopped: no token, the hold is already released
        return {"status": "killed"}
    if status not in _RENEWED:
        if status == "capped":
            st.delivery_log.add(day, page, req.slot, req.placement_id, "expired_cap_exhausted")
        return unavailable
    st.delivery_log.add(day, page, req.slot, req.placement_id, "renewed")
    issued = now // 60 * 60
    token = tokens.sign(req.placement_id, page, req.slot, issued, hold_id)
    return {"status": status, "hold_id": hold_id, "issued_at": issued, "view_token": token,
            "expires_in_s": 120}  # fmt: skip
