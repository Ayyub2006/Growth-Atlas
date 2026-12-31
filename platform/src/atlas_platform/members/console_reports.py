"""Advertiser analytics for the signed-in advertiser (own rows only), under /api/v1/auth/advertiser.

GET /advertiser/analytics?from=&to=  KPI totals for the range and for the previous period of the same length (with change), the per-day series, and the
                                    per-creative and per-page breakdowns. Dates are IST days; the default is the last 28 days, at most 366.
GET /advertiser/analytics.csv?view=daily|creatives|pages  the same numbers as a download (formula-safe cells).
The advertiser is read from the session in the database (members.advertiser_daily / _breakdown take only the session hash). Spend and invoices are NOT
reported: nothing in the database records a charge to the advertiser, so the answer says so instead of showing a number.
"""

import csv
import io
from datetime import timedelta

from fastapi import APIRouter, Request, Response

from atlas_platform.accounts.api import NoStoreRoute, _json
from atlas_platform.accounts.conn import account_conn
from atlas_platform.members.api import _advertiser
from atlas_platform.members.console_api import _limited
from atlas_platform.members.console_portal import Window, _cell, _range

router = APIRouter(prefix="/api/v1/auth", route_class=NoStoreRoute)
_csv = Window(10)
SUMS = ("served", "viewable", "clicks", "form_starts", "leads")
BILLING = {
    "status": "not_billed",
    "message": "Not billed yet. No charges or invoices are recorded for your account, so no spend is shown.",
}
VIEWS = {
    "daily": ("day", "served", "viewable", "clicks", "ctr", "form_starts", "leads"),
    "creatives": ("ad_id", "headline", "served", "viewable", "clicks", "ctr", "leads"),
    "pages": ("page_path", "served", "viewable", "clicks", "ctr", "leads"),
}


def ctr(clicks: int, viewable: int) -> float | None:
    """Clicks per viewable impression as a fraction, or None when nothing was viewable (never a made-up zero)."""
    return round(clicks / viewable, 4) if viewable else None


def totals(daily: list[dict]) -> dict:
    out = {k: sum(int(d[k]) for d in daily) for k in SUMS}
    return out | {"ctr": ctr(out["clicks"], out["viewable"])}


def change(cur: dict, prev: dict) -> dict:
    """Per metric: the previous value, the absolute change and the percent change (None when the previous period had none to compare with)."""
    out = {}
    for k in (*SUMS, "ctr"):
        a, b = cur[k], prev[k]
        diff = None if a is None or b is None else round(a - b, 4)
        pct = None if diff is None or not b else round(diff / b * 100, 1)
        out[k] = {"previous": b, "change": diff, "change_pct": pct}
    return out


def _with_ctr(rows: list[dict]) -> list[dict]:
    return [r | {"ctr": ctr(int(r["clicks"]), int(r["viewable"]))} for r in rows]


@router.get("/advertiser/analytics")
def advertiser_analytics(request: Request) -> Response:
    got = _range(request.query_params.get("from"), request.query_params.get("to"))
    if isinstance(got, str):
        return _json({"error": "bad_range", "message": got}, 400)
    frm, to = got
    days = (to - frm).days + 1
    prev_to = frm - timedelta(days=1)
    prev_from = prev_to - timedelta(days=days - 1)
    with account_conn(request) as conn:
        _, h, err = _advertiser(conn, request)
        if err:
            return err
        daily = conn.execute(
            "SELECT members.advertiser_daily(%s, %s, %s)", (h, frm, to)
        ).fetchone()[0]
        prev = conn.execute(
            "SELECT members.advertiser_daily(%s, %s, %s)", (h, prev_from, prev_to)
        ).fetchone()[0]
        parts = conn.execute(
            "SELECT members.advertiser_breakdown(%s, %s, %s)", (h, frm, to)
        ).fetchone()[0]
    cur_t, prev_t = totals(daily), totals(prev)
    return _json(
        {
            "from": frm.isoformat(),
            "to": to.isoformat(),
            "previous": {"from": prev_from.isoformat(), "to": prev_to.isoformat()},
            "totals": cur_t,
            "change": change(cur_t, prev_t),
            "daily": _with_ctr(daily),
            "creatives": _with_ctr(parts["creatives"]),
            "pages": _with_ctr(parts["pages"]),
            "billing": BILLING,
            "note": "Viewable impressions are reported by the visitor's browser (pilot). Clicks are opens of the ad. Days are IST.",
        }
    )


@router.get("/advertiser/analytics.csv")
def advertiser_analytics_csv(request: Request) -> Response:
    """The range as a download. Same-origin GET only; 10 a minute."""
    if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        return _json({"error": "bad_origin"}, 403)
    view = request.query_params.get("view", "daily")
    if view not in VIEWS:
        return _json({"error": "bad_view", "message": "Choose daily, creatives or pages."}, 400)
    got = _range(request.query_params.get("from"), request.query_params.get("to"))
    if isinstance(got, str):
        return _json({"error": "bad_range", "message": got}, 400)
    if not _csv.allow(request):
        return _limited()
    frm, to = got
    with account_conn(request) as conn:
        _, h, err = _advertiser(conn, request)
        if err:
            return err
        if view == "daily":
            rows = conn.execute(
                "SELECT members.advertiser_daily(%s, %s, %s)", (h, frm, to)
            ).fetchone()[0]
        else:
            rows = conn.execute(
                "SELECT members.advertiser_breakdown(%s, %s, %s)", (h, frm, to)
            ).fetchone()[0][view]
    cols = VIEWS[view]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    # nosemgrep: python.django.security.injection.csv-writer-injection.csv-writer-injection -- the header is fixed column names from VIEWS, no user data
    w.writerow(cols)
    for r in _with_ctr(rows):
        # nosemgrep: python.django.security.injection.csv-writer-injection.csv-writer-injection -- every cell passes through _cell (formula guard, tested)
        w.writerow([_cell("" if r.get(c) is None else r[c]) for c in cols])
    name = f"analytics-{view}-{frm.isoformat()}-{to.isoformat()}.csv"
    return Response(
        buf.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )  # fmt: skip
