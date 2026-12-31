"""Console parity, slice A: the old admin's READ pages as admin-only API routes under /api/v1/auth/admin/*.

Each route needs a live admin session with a fresh authenticator step-up (checked here, then AGAIN inside the SQL function that reads the data,
members.admin_* from migration 0072). Nothing here writes. Two privacy rules hold throughout:
  * no contact data is ever returned: the import report reads counts and the redacted, contact-column-free staged rows, and the group CSV
    additionally drops any contact-looking column and redacts every cell;
  * a listing-site name never reaches the browser: source ids, families and free text are shown as "Source A", "Source B", ...
"""

import csv
import io
import json
import logging
import re
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request, Response
from psycopg.errors import InsufficientPrivilege

from atlas_platform import guard
from atlas_platform import perf_report as performance
from atlas_platform.accounts.api import NoStoreRoute, _json
from atlas_platform.accounts.conn import account_conn
from atlas_platform.members.api import _admin
from atlas_platform.members.console_portal import _cell

_LOG = logging.getLogger("atlas.console")
router = APIRouter(prefix="/api/v1/auth", route_class=NoStoreRoute)

GROUPS = ("new", "exact_dupe", "present", "version", "held", "quarantined", "linked")
# What the expansion view checks a state/city against: (label, measure_type). Same list as the old admin page.
CHECKLIST = (
    ("NHB RESIDEX (lender valuation index)", "lender_valuation_index"),
    ("RBI HPI (registered transactions index)", "registered_txn_index"),
    ("State RERA (supply)", "supply"),
    ("Statutory rate (jantri)", "statutory_rate"),
    ("Asking-price portals", "asking_price"),
    ("Rent", "rent"),
    ("Reports and context", "context"),
)
_PORTALS = {  # listing-site token -> the label shown instead (fixed, so a label means the same thing on every page)
    "magicbricks": "Source A",
    "squareyards": "Source B",
    "99acres": "Source C",
    "housing": "Source D",
    "proptiger": "Source E",
    "indiaproperty": "Source F",
    "nobroker": "Source G",
    "makaan": "Source H",
    "commonfloor": "Source I",
}
# "housing" is also an everyday word, so it only counts when it is the whole id or its first part (housing, housing_rates, Housing.com).
_SPLIT = {  # token -> where a space, dot, dash or underscore may sit inside the name (square_yards, Magic Bricks, no-broker)
    "magicbricks": ("magic", "bricks"),
    "squareyards": ("square", "yards"),
    "99acres": ("99", "acres"),
    "proptiger": ("prop", "tiger"),
    "indiaproperty": ("india", "property"),
    "nobroker": ("no", "broker"),
    "commonfloor": ("common", "floor"),
}
_SEP = r"[_ .\-]?"
_PORTAL_RE = re.compile(
    "|".join(
        r"(?<![a-z])housing(?=[_.:\-]|$)"
        if t == "housing"
        else _SEP.join(re.escape(w) for w in _SPLIT.get(t, (t,)))
        for t in _PORTALS
    ),
    re.IGNORECASE,
)
_NOT_NAME = re.compile(r"[_ .\-]")
_TEXT = re.compile(
    r"^[\w .:'-]{0,80}$"
)  # a filter or area name: letters, digits, space and a few marks


def mask(value: Any) -> Any:
    """Replace every listing-site name in a string (and in every string inside a list/dict) with its Source label."""
    if isinstance(value, str):
        return _PORTAL_RE.sub(lambda m: _PORTALS[_NOT_NAME.sub("", m.group(0).lower())], value)
    if isinstance(value, list):
        return [mask(v) for v in value]
    if isinstance(value, dict):
        return {k: mask(v) for k, v in value.items()}
    return value


def csv_cell(value: Any) -> str:
    """A CSV cell a spreadsheet will not run as a formula (a leading = + - @ tab or CR gets a quote) and with phone/email text redacted."""
    text = "" if value is None else str(guard.redact(str(value)))
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def checklist_gaps(sources: list[dict]) -> list[str]:
    covered = {s["measure"] for s in sources if s["records"] and s["enabled"]}
    gaps = [label for label, measure in CHECKLIST if measure not in covered]
    gaps.append("IGR registrations (no source in the registry yet)")
    return gaps


def _read(request: Request, sql: str, *args: Any) -> tuple[Any, Response | None]:
    """Admin check, then one admin_* function call. Returns (data, error_response)."""
    with account_conn(request) as conn:
        _, h, err = _admin(conn, request, need_mfa=True, write=False)
        if err:
            return None, err
        try:
            with conn.transaction():  # a savepoint: the refusal rolls back to it, so the outer transaction stays usable
                return conn.execute(sql, (h, *args)).fetchone()[0], None
        except InsufficientPrivilege:  # the database's own gate refused: an analyst asking for an admin-only read (audit log)
            _LOG.warning("admin read refused by the database gate: %s", sql.split("(")[0].replace("SELECT ", ""))
            return None, _json({"error": "forbidden"}, 403)


def _source_ids(request: Request) -> list[str]:
    """The registry ids (for turning a shown Source label back into the real filter). Admin-checked like everything else."""
    data, err = _read(request, "SELECT members.admin_sources(%s)")
    return [] if err or not data else [s["id"] for s in data["sources"]]


@router.get("/admin/ledger")
def admin_ledger(request: Request, source: str = "") -> Response:
    """Newest 200 import-ledger lines, optionally one source (given as shown: a Source label or a plain id)."""
    source = source.strip()
    if source and not _TEXT.fullmatch(source):
        return _json({"error": "bad_source"}, 400)
    real = ""
    if source:
        ids = _source_ids(request)
        real = next((i for i in ids if mask(i) == source), "")
        if not real:
            return _json({"rows": [], "source": source})
    rows, err = _read(request, "SELECT members.admin_ledger(%s, %s)", real)
    return err or _json({"rows": mask(rows), "source": source})


@router.get("/admin/sources")
def admin_sources(request: Request) -> Response:
    """The source registry: family, measure, on/off, mapping present, last committed import; and the newest public refresh."""
    data, err = _read(request, "SELECT members.admin_sources(%s)")
    return err or _json(mask(data))


@router.get("/admin/expansion")
def admin_expansion(request: Request, area: str = "Ahmedabad") -> Response:
    """Every source with the records it holds for a state or city, and the gaps against the checklist."""
    area = area.strip()
    if not _TEXT.fullmatch(area):
        return _json({"error": "bad_area"}, 400)
    data, err = _read(request, "SELECT members.admin_expansion(%s, %s)", area)
    if err:
        return err
    data["gaps"] = checklist_gaps(data["sources"]) if data["found"] else []
    return _json({**mask(data), "area": area})


@router.get("/admin/coverage")
def admin_coverage(request: Request, city: str = "Ahmedabad") -> Response:
    """Coverage per property type and area basis for one city, from the last public refresh, with the address QA and export lines."""
    city = city.strip()
    if not _TEXT.fullmatch(city):
        return _json({"error": "bad_city"}, 400)
    data, err = _read(request, "SELECT members.admin_coverage(%s, %s)", city)
    if err:
        return err
    return (
        _json(data)
        if data["known"]
        else _json({"error": "unknown_city", "cities": data["cities"]}, 404)
    )


@router.get("/admin/performance")
def admin_performance(request: Request) -> Response:
    """The Lighthouse results (files under PERF_DIR, written by web/scripts/lh-summary.mjs). Admin check first; the data is not in the database."""
    _, err = _read(request, "SELECT members.admin_read_gate(%s)")
    return err or _json(performance.load())


@router.get("/admin/review")
def admin_review(request: Request, q: str = "") -> Response:
    """The locality review queue (newest 200 unmatched names), an optional literal name filter, the total, and locality names per city."""
    q = q.strip()
    if len(q) > 80:
        return _json({"error": "bad_filter"}, 400)
    data, err = _read(request, "SELECT members.admin_review(%s, %s)", q)
    return err or _json({**mask(data), "q": q})


@router.get("/admin/imports/{batch_id}")
def admin_import_report(batch_id: UUID, request: Request) -> Response:
    """One import batch: ledger line plus the counts (rows, duplicates, held, quarantined, links, to insert). Counts only, no row contents."""
    data, err = _read(request, "SELECT members.admin_import_report(%s, %s)", batch_id)
    if err:
        return err
    return (
        _json({**mask(data), "groups": list(GROUPS)})
        if data
        else _json({"error": "unknown_batch"}, 404)
    )


@router.get("/admin/imports/{batch_id}/groups/{group}.csv")
def admin_import_group_csv(batch_id: UUID, group: str, request: Request) -> Response:
    """The staged rows of one verdict group as a CSV download (admin + fresh step-up; formulas neutralised; contact-looking columns dropped)."""
    if group not in GROUPS:
        return _json({"error": "unknown_group"}, 404)
    data, err = _read(request, "SELECT members.admin_import_group(%s, %s, %s)", batch_id, group)
    if err:
        return err
    if data is None:
        return _json({"error": "unknown_batch"}, 404)
    rows = data["rows"]
    columns = sorted({c for r in rows for c in r["raw"] if not guard.is_contact_column(c)})
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["row_no", "verdict", "reason", *[csv_cell(c) for c in columns]])
    for r in rows:
        # nosemgrep: csv-writer-injection -- every free-text cell goes through csv_cell (leading = + - @ tab CR quoted, phone/email redacted); row_no is an int
        writer.writerow(
            [
                r["row_no"],
                group,
                csv_cell(mask(r["reason"])),
                *[csv_cell(r["raw"].get(c)) for c in columns],
            ]
        )
    headers = {
        "Content-Disposition": f'attachment; filename="{batch_id}-{group}.csv"',
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    }
    if data["truncated"]:
        headers["X-Rows-Truncated"] = "100000"
    return Response(out.getvalue(), media_type="text/csv", headers=headers)


# ---- listing explorer (migration 0077): every individual listing, admin-only; listing-site names masked; contacts only through the reveal route ----
_LISTING_SORTS = {"recent", "price_asc", "price_desc"}
_REF = re.compile(r"[0-9a-f]{32}")


def _redact_deep(value: Any) -> Any:
    if isinstance(value, str):
        return guard.redact(value)
    if isinstance(value, list):
        return [_redact_deep(v) for v in value]
    if isinstance(value, dict):
        return {k: _redact_deep(v) for k, v in value.items()}
    return value


def _facet_sources(request: Request) -> tuple[dict | None, Response | None]:
    return _read(request, "SELECT members.admin_listing_facets(%s)")


@router.get("/admin/listings/facets")
def admin_listing_facets(request: Request) -> Response:
    data, err = _facet_sources(request)
    if err:
        return err
    data = dict(data)
    data["sources"] = sorted({mask(i) for i in data.get("sources", [])})
    return _json(data)


@router.get("/admin/listings")
def admin_listings(request: Request, q: str = "", city: str = "", type: str = "", source: str = "", min: str = "", max: str = "", bhk: str = "",
                   usable: str = "", sort: str = "recent", page: int = 1, size: int = 50) -> Response:
    for v in (q, city, type, source, bhk):
        if len(v) > 80 or not _TEXT.fullmatch(v):
            return _json({"error": "bad_filter"}, 400)
    if usable not in ("", "yes", "no") or sort not in _LISTING_SORTS or not (1 <= page <= 10000) or not (1 <= size <= 200):
        return _json({"error": "bad_filter"}, 400)
    try:
        lo = float(min) if min else None
        hi = float(max) if max else None
    except ValueError:
        return _json({"error": "bad_filter"}, 400)
    real = ""
    if source:
        facets, err = _facet_sources(request)
        if err:
            return err
        real = next((i for i in facets.get("sources", []) if mask(i) == source), "")
        if not real:
            return _json({"total": 0, "rows": [], "page": page, "size": size})
    data, err = _read(request, "SELECT members.admin_listing_search(%s, %s, %s, %s, %s, %s::numeric, %s::numeric, %s, %s, %s, %s::int, %s::int)", q, city, type, real, lo, hi, bhk, usable, sort, size, (page - 1) * size)
    if err:
        return err
    data = mask(data)
    return _json({**data, "page": page, "size": size})


@router.get("/admin/listings/{ref}")
def admin_listing(ref: str, request: Request) -> Response:
    if not _REF.fullmatch(ref):
        return _json({"error": "bad_ref"}, 400)
    data, err = _read(request, "SELECT members.admin_listing_get(%s, %s)", ref)
    if err:
        return err
    # captured text can hold a phone number or email the portal printed in a title or card: contact values come only from the audited reveal
    return _json(_redact_deep(mask(data))) if data is not None else _json({"error": "unknown_listing"}, 404)


_AUDIT_LOGS = ("all", "admin", "ads", "members")


@router.get("/admin/audit-log")
def admin_audit(request: Request, log: str = "all", q: str = "", frm: str = "", to: str = "", page: int = 1, size: int = 50, fmt: str = "json") -> Response:
    """Audit-log explorer: the admin-write, ads and members logs in one filtered, paged list (or a CSV of the same page)."""
    if log not in _AUDIT_LOGS or len(q) > 80 or not _TEXT.fullmatch(q) or fmt not in ("json", "csv") or not (1 <= page <= 10000) or not (1 <= size <= 500):
        return _json({"error": "bad_filter"}, 400)
    try:
        lo = date.fromisoformat(frm) if frm else None
        hi = date.fromisoformat(to) + timedelta(days=1) if to else None
    except ValueError:
        return _json({"error": "bad_filter"}, 400)
    data, err = _read(request, "SELECT members.admin_audit_search(%s, %s, %s, %s::timestamptz, %s::timestamptz, %s::int, %s::int)", log, q, lo, hi, size, (page - 1) * size)
    if err:
        return err
    data = _redact_deep(mask(data))
    if fmt == "json":
        return _json({**data, "page": page, "size": size})
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["log", "at", "actor", "action", "target", "detail"])
    for r in data["rows"]:
        # nosemgrep: python.django.security.injection.csv-writer-injection.csv-writer-injection -- every cell passes through _cell (formula guard, tested)
        w.writerow([_cell(r.get(c) if c != "detail" else json.dumps(r.get(c), sort_keys=True)) for c in ("log", "at", "actor", "action", "target", "detail")])
    return Response(buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="audit-log.csv"', "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})  # fmt: skip


@router.get("/admin/data-ops")
def admin_data_ops(request: Request) -> Response:
    """Data operations: recent deliveries (and any table that did not load cleanly) plus listing freshness per city."""
    data, err = _read(request, "SELECT members.admin_data_ops(%s)")
    if err:
        return err
    return _json(_redact_deep(mask(data)))


@router.get("/admin/search")
def admin_search(request: Request, q: str = "") -> Response:
    """Global search over members (name or id), advertisers and listings. Redacted and source-masked like every admin read."""
    if len(q) > 80 or not _TEXT.fullmatch(q):
        return _json({"error": "bad_filter"}, 400)
    data, err = _read(request, "SELECT members.admin_global_search(%s, %s)", q)
    if err:
        return err
    return _json(_redact_deep(mask(data)))


@router.get("/admin/attention")
def admin_attention(request: Request) -> Response:
    """What needs an admin now: ads waiting for review, stale cities, deliveries with a problem."""
    data, err = _read(request, "SELECT members.admin_attention(%s)")
    if err:
        return err
    return _json(_redact_deep(mask(data)))
