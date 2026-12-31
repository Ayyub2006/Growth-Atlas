"""Lead management for the signed-in advertiser (own leads only), under /api/v1/auth/advertiser.

GET  /advertiser/leads-search?q=&status=&ad_id=&from=&to=&page=   a page of 25 with the total (newest first)
POST /advertiser/leads-bulk-status {ids, status}                  one status on up to 100 own leads, audited per lead
GET  /advertiser/leads-export.csv?(same filters)                  the filtered leads as a download (at most 50,000 rows)
The advertiser is read from the session in the database; no id of an advertiser is accepted. The rows are the same fields the leads list already shows:
no name, phone or address is added, returned, searched or exported here.
"""

import csv
import io
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from atlas_platform.accounts.api import NoStoreRoute, _json
from atlas_platform.accounts.conn import account_conn
from atlas_platform.members.api import _advertiser, _same_origin
from atlas_platform.members.console_api import LEAD_STATUSES, _limited, _write_allowed
from atlas_platform.members.console_portal import CSV_COLUMNS, IST, Window, _cell

router = APIRouter(prefix="/api/v1/auth", route_class=NoStoreRoute)
PAGE_SIZE = 25
MAX_PAGE = 100_000
EXPORT_CAP = 50_000
_csv = Window(10)
_STATUS = ("new", "contacted", "site_visit", "won", "lost")


def _filters(request: Request) -> dict | Response:
    """The validated filters from the query string, or a 400 response."""
    qs = request.query_params
    out: dict = {
        "q": (qs.get("q") or "").strip()[:100] or None,
        "status": qs.get("status") or None,
        "ad": None,
        "from": None,
        "to": None,
    }
    if out["status"] is not None and out["status"] not in _STATUS:
        return _json({"error": "bad_filter", "message": "Unknown status."}, 400)
    try:
        if qs.get("ad_id"):
            out["ad"] = int(qs["ad_id"])
            if not 0 < out["ad"] < 2**62:
                raise ValueError
        out["from"] = date.fromisoformat(qs["from"]) if qs.get("from") else None
        out["to"] = date.fromisoformat(qs["to"]) if qs.get("to") else None
    except ValueError:
        return _json(
            {"error": "bad_filter", "message": "Check the creative and the dates (2027-01-31)."},
            400,
        )
    if out["from"] and out["to"] and out["from"] > out["to"]:
        return _json(
            {"error": "bad_filter", "message": "The start date must not be after the end date."},
            400,
        )
    return out


def _search(conn, h, f: dict, limit: int, offset: int) -> dict:
    return conn.execute(
        "SELECT members.advertiser_leads_search(%s, %s, %s, %s, %s, %s, %s, %s)",
        (h, f["q"], f["status"], f["ad"], f["from"], f["to"], limit, offset),
    ).fetchone()[0]


@router.get("/advertiser/leads-search")
def advertiser_leads_search(request: Request) -> Response:
    f = _filters(request)
    if isinstance(f, Response):
        return f
    try:
        page = int(request.query_params.get("page", "1"))
    except ValueError:
        page = 0
    if not 1 <= page <= MAX_PAGE:
        return _json({"error": "bad_filter", "message": "Unknown page."}, 400)
    with account_conn(request) as conn:
        _, h, err = _advertiser(conn, request)
        if err:
            return err
        got = _search(conn, h, f, PAGE_SIZE, (page - 1) * PAGE_SIZE)
    return _json(
        {
            **got,
            "page": page,
            "page_size": PAGE_SIZE,
            "pages": max(1, -(-got["total"] // PAGE_SIZE)),
        }
    )


class BulkBody(BaseModel):
    ids: list[Annotated[int, Field(gt=0, lt=2**62)]] = Field(min_length=1, max_length=100)
    status: Annotated[str, Field(pattern=LEAD_STATUSES)]


@router.post("/advertiser/leads-bulk-status")
def advertiser_leads_bulk_status(body: BulkBody, request: Request) -> Response:
    if not _same_origin(request):
        return _json({"error": "bad_origin"}, 403)
    if not _write_allowed(request):
        return _limited()
    with account_conn(request) as conn:
        _, h, err = _advertiser(conn, request)
        if err:
            return err
        changed = conn.execute(
            "SELECT members.advertiser_leads_bulk_status(%s, %s, %s)",
            (h, sorted(set(body.ids)), body.status),
        ).fetchone()[0]
    return _json({"ok": True, "changed": changed})


@router.get("/advertiser/leads-export.csv")
def advertiser_leads_export_csv(request: Request) -> Response:
    """The filtered leads as a download. Same-origin GET only; 10 a minute."""
    if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        return _json({"error": "bad_origin"}, 403)
    f = _filters(request)
    if isinstance(f, Response):
        return f
    if not _csv.allow(request):
        return _limited()
    with account_conn(request) as conn:
        _, h, err = _advertiser(conn, request)
        if err:
            return err
        rows = _search(conn, h, f, EXPORT_CAP, 0)["leads"]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    # nosemgrep: python.django.security.injection.csv-writer-injection.csv-writer-injection -- the header is the fixed CSV_COLUMNS, no user data
    w.writerow(CSV_COLUMNS)
    for r in rows:
        got = datetime.fromisoformat(r["received_at"]).astimezone(IST).isoformat(timespec="minutes")
        # nosemgrep: python.django.security.injection.csv-writer-injection.csv-writer-injection -- every cell passes through _cell (formula guard, tested)
        w.writerow(
            [
                _cell(v)
                for v in (
                    r["lead_id"],
                    got,
                    r["headline"],
                    r["page_path"],
                    r["status"],
                    r["notes"],
                    r["follow_up"],
                )
            ]
        )
    return Response(
        buf.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="leads-filtered.csv"', "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )  # fmt: skip
