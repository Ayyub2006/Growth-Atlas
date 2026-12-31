"""Admin portal screens (Plan 2 Task 5): server-rendered Jinja, no SPA.

Every handler runs on a connection opened AS THE SIGNED-IN ADMIN'S OWN DB ROLE (Pools.as_admin),
so ledger rows, the vault log and publish_run all name the real person. Library functions never
commit; each state-changing handler wraps them in manual_tx() and commits explicitly (keeping the
ledgered failure row, exactly like the CLI).
"""

import csv
import io
import logging
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

import psycopg
from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from psycopg.types.json import Jsonb

from atlas_platform import guard, gujrera, importer, locality, publish, report
from atlas_platform import perf_report as performance
from atlas_platform.admin.auth import Admin
from atlas_platform.importer import ImportFailed
from atlas_platform.normalise import PTYPES, PUBLISH_BASES

log = logging.getLogger("atlas.admin")
IST = ZoneInfo("Asia/Kolkata")
REFRESH_LOCK = 7_261_125  # advisory lock: one publish at a time
GROUPS = ("new", "exact_dupe", "present", "version", "held", "quarantined", "linked")
TRANSFORMS = {"gujrera": gujrera.transform}  # sources whose rows need their own transform
CHECKLIST = (
    ("NHB RESIDEX (lender valuation index)", "lender_valuation_index"),
    ("RBI HPI (registered transactions index)", "registered_txn_index"),
    ("State RERA (supply)", "supply"),
    ("Statutory rate (jantri)", "statutory_rate"),
    ("Asking-price portals", "asking_price"),
    ("Rent", "rent"),
    ("Reports and context", "context"),
)
MIN_EVIDENCE_CHARS = 5
UPLOAD_HEADROOM = 1024 * 1024  # an upload is read no further than limit + this
BATCH_KEYS = (
    "batch_id", "source_id", "outcome", "reason", "as_of", "date_basis", "sha", "operator",
    "created_at", "rows_in", "evidence_note", "acquired_at",
)  # fmt: skip


@contextmanager
def manual_tx(conn: psycopg.Connection) -> Iterator[psycopg.Connection]:
    """Explicit commit/rollback on a pooled (autocommit) connection; autocommit is restored."""
    conn.autocommit = False
    try:
        yield conn
    except BaseException:
        conn.rollback()
        raise
    else:
        conn.commit()
    finally:
        conn.autocommit = True


def ist_time(value) -> str:
    return value.astimezone(IST).strftime("%d %b %Y %H:%M IST") if value else ""


def like(text: str) -> str:
    """Literal substring pattern: LIKE wildcards in user input are escaped."""
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def latest_refresh(conn) -> dict | None:
    row = conn.execute(
        "SELECT status, requested_at, finished_at, reason, changed_pages FROM publish_run "
        "ORDER BY id DESC LIMIT 1"
    ).fetchone()
    keys = ("status", "requested_at", "finished_at", "reason", "changed_pages")
    return dict(zip(keys, row, strict=True)) if row else None


def refresh_public(conn) -> None:
    """Recompute the public pages now. A failure leaves the run 'pending' with its reason shown."""
    with manual_tx(conn):
        run_id = conn.execute("INSERT INTO publish_run DEFAULT VALUES RETURNING id").fetchone()[0]
    try:
        with manual_tx(conn):
            locked = conn.execute("SELECT pg_try_advisory_xact_lock(%s)", (REFRESH_LOCK,))
            if not locked.fetchone()[0]:
                raise RuntimeError("another refresh is running")
            rep = publish.publish(conn)
            conn.execute(
                "UPDATE publish_run SET status='done', finished_at=now(), changed_pages=%s "
                "WHERE id=%s",
                (len(rep.changed_pages), run_id),
            )
    except Exception as exc:  # noqa: BLE001 - any refresh failure must fail closed, never raise
        log.error("public refresh failed: %s", type(exc).__name__)
        with manual_tx(conn):  # the suppression made with the change keeps the prices hidden
            conn.execute(
                "UPDATE publish_run SET status='failed', finished_at=now(), reason=%s WHERE id=%s",
                (type(exc).__name__, run_id),
            )


def csv_cell(value) -> str:
    """A CSV cell that a spreadsheet will not run as a formula."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def build_router(pools, authed, guarded, templates) -> APIRouter:
    router = APIRouter(prefix="/admin")
    Authed = Annotated[Admin, Depends(authed)]
    Guarded = Annotated[Admin, Depends(guarded)]

    def render(request: Request, name: str, admin: Admin, conn, status_code: int = 200, **ctx):
        ctx |= {
            "admin": admin.name,
            "csrf_token": admin.csrf_token,
            "refresh": latest_refresh(conn),
        }
        return templates.TemplateResponse(request, name, ctx, status_code=status_code)

    # --- imports -------------------------------------------------------------------------------
    @router.get("/imports/new", response_class=HTMLResponse)
    def import_form(request: Request, admin: Authed):
        max_bytes, max_rows = importer.limits()
        with pools.as_admin(admin.db_role) as conn:
            sources = conn.execute(
                "SELECT id, origin_family, measure_type FROM source_registry "
                "WHERE enabled AND routes ? 'mapping' ORDER BY id"
            ).fetchall()
            return render(
                request,
                "import_new.html",
                admin,
                conn,
                sources=sources,
                max_mb=max_bytes // (1024 * 1024),
                max_rows=max_rows,
            )

    @router.post("/imports")
    def import_upload(
        request: Request,
        admin: Guarded,
        source_id: Annotated[str, Form()],
        file: UploadFile,
        date_known: Annotated[str, Form()] = "no",
        as_of: Annotated[str, Form()] = "",
        evidence: Annotated[str, Form()] = "",
    ):
        today = importer.today_ist()
        if date_known == "yes":  # the source's own collection date is known and evidenced
            try:
                as_of_date = date.fromisoformat(as_of)
            except ValueError as exc:
                raise HTTPException(400, "give the collection date (YYYY-MM-DD)") from exc
            if as_of_date > today:
                raise HTTPException(
                    400, f"the collection date cannot be in the future (today is {today})"
                )
            if len(evidence.strip()) < MIN_EVIDENCE_CHARS:
                raise HTTPException(400, "say how the collection date is known (evidence note)")
            provenance = {
                "date_basis": "source_observed",
                "acquired_at": today,
                "evidence_note": evidence.strip(),
            }
        else:  # the default: an undated file seeds levels only, never freshness
            as_of_date = today
            provenance = {"date_basis": "acquired_only", "acquired_at": today}
        max_bytes, _rows = importer.limits()
        with pools.as_admin(admin.db_role) as conn:
            row = conn.execute(
                "SELECT routes->'mapping' FROM source_registry WHERE id=%s", (source_id,)
            ).fetchone()
            if row is None or row[0] is None:
                raise HTTPException(400, f"source {source_id!r} has no saved mapping")
            with tempfile.TemporaryDirectory(prefix="atlas-upload-") as tmp:
                path = Path(tmp) / "upload.csv"
                written = 0
                with path.open("wb") as out:
                    while chunk := file.file.read(1024 * 1024):
                        written += len(chunk)
                        out.write(chunk)
                        if written > max_bytes + UPLOAD_HEADROOM:
                            break  # stage() blocks it as too_large; the rest is never read
                with manual_tx(conn):
                    try:
                        rep = importer.stage(
                            conn,
                            path,
                            source_id,
                            row[0],
                            as_of_date,
                            admin.db_role,
                            transform=TRANSFORMS.get(source_id),
                            **provenance,
                        )
                    except ImportFailed as exc:
                        conn.commit()  # keep the ledgered failed attempt
                        return render(
                            request, "import_failed.html", admin, conn, 422, reason=str(exc)
                        )
        return RedirectResponse(f"/admin/imports/{rep.batch_id}", status_code=303)

    def batch_row(conn, batch_id: UUID) -> dict:
        row = conn.execute(
            "SELECT batch_id, source_id, outcome, reason, as_of, date_basis, file_sha256, "
            "operator, created_at, rows_in, evidence_note, acquired_at FROM import_ledger "
            "WHERE batch_id=%s",
            (batch_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "unknown batch")
        return dict(zip(BATCH_KEYS, row, strict=True))

    @router.get("/imports/{batch_id}", response_class=HTMLResponse)
    def import_report(request: Request, batch_id: UUID, admin: Authed):
        with pools.as_admin(admin.db_role) as conn:
            batch = batch_row(conn, batch_id)
            rep = importer.report_for(conn, batch_id)
            ctx = {"batch": batch, "rep": rep, "groups": GROUPS}
            return render(request, "import_report.html", admin, conn, **ctx)

    @router.get("/imports/{batch_id}/groups/{group}.csv")
    def import_group_csv(batch_id: UUID, group: str, admin: Authed):
        if group not in GROUPS:
            raise HTTPException(404, "unknown group")
        with pools.as_admin(admin.db_role) as conn:
            batch_row(conn, batch_id)
            rows = conn.execute(
                "SELECT row_no, raw, norm->>'reason' FROM staging_row WHERE batch_id=%s "
                "AND verdict=%s ORDER BY row_no",
                (batch_id, group),
            ).fetchall()
        columns = sorted({c for _, raw, _ in rows for c in raw})
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["row_no", "verdict", "reason", *columns])
        for row_no, raw, reason in rows:
            cells = [csv_cell(raw.get(c)) for c in columns]
            writer.writerow([row_no, group, csv_cell(reason), *cells])
        return Response(
            out.getvalue(),
            media_type="text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="{batch_id}-{group}.csv"',
                "Cache-Control": "no-store",
            },
        )

    def act_on_batch(request, admin, batch_id: UUID, action):
        with pools.as_admin(admin.db_role) as conn:
            batch = batch_row(conn, batch_id)
            try:
                with manual_tx(conn):
                    publish.suppress_for_source(conn, batch["source_id"])  # before the change
                    action(conn, batch_id)
            except ImportFailed as exc:
                return render(request, "import_failed.html", admin, conn, 409, reason=str(exc))
            refresh_public(conn)
        return RedirectResponse(f"/admin/imports/{batch_id}", status_code=303)

    @router.post("/imports/{batch_id}/commit")
    def import_commit(request: Request, batch_id: UUID, admin: Guarded):
        return act_on_batch(request, admin, batch_id, importer.commit)

    @router.post("/imports/{batch_id}/rollback")
    def import_rollback(request: Request, batch_id: UUID, admin: Guarded):
        return act_on_batch(request, admin, batch_id, importer.rollback)

    # --- mapping -------------------------------------------------------------------------------
    @router.get("/sources/{source_id}/mapping", response_class=HTMLResponse)
    def mapping_form(request: Request, source_id: str, admin: Authed):
        with pools.as_admin(admin.db_role) as conn:
            row = conn.execute(
                "SELECT routes->'mapping' FROM source_registry WHERE id=%s", (source_id,)
            ).fetchone()
            if row is None:
                raise HTTPException(404, "unknown source")
            text = "\n".join(f"{k}={v}" for k, v in (row[0] or {}).items())
            ctx = {"source_id": source_id, "text": text, "error": None}
            return render(request, "mapping.html", admin, conn, **ctx)

    @router.post("/sources/{source_id}/mapping")
    def mapping_save(
        request: Request, source_id: str, admin: Guarded, mapping: Annotated[str, Form()] = ""
    ):
        parsed: dict[str, str] = {}
        for line in mapping.splitlines():
            if line.strip():
                key, _, column = line.partition("=")
                parsed[key.strip()] = column.strip()
        problem = None
        if "source_key" not in parsed:
            problem = "a mapping needs a source_key line (our field = file column)"
        elif any(not k or not c for k, c in parsed.items()):
            problem = "every line must be 'our_field=file column'"
        elif flagged := guard.contact_columns(parsed):
            problem = (
                f"column {flagged[0]!r} looks like contact data and cannot be mapped "
                "(contact_column_mapped)"
            )
        else:
            try:
                importer._check_mapping(parsed)  # the same contact-field rule the importer applies
            except ImportFailed as exc:
                problem = str(exc)
        with pools.as_admin(admin.db_role) as conn:
            if problem:
                ctx = {"source_id": source_id, "text": mapping, "error": problem}
                return render(request, "mapping.html", admin, conn, 400, **ctx)
            with manual_tx(conn):
                done = conn.execute(
                    "UPDATE source_registry SET routes = jsonb_set(routes, '{mapping}', %s) "
                    "WHERE id=%s RETURNING id",
                    (Jsonb(parsed), source_id),
                ).fetchone()
            if done is None:
                raise HTTPException(404, "unknown source")
        return RedirectResponse(f"/admin/sources/{source_id}/mapping", status_code=303)

    # --- locality review -----------------------------------------------------------------------
    @router.get("/review", response_class=HTMLResponse)
    def review_queue(request: Request, admin: Authed, q: str = "", attached: int | None = None):
        with pools.as_admin(admin.db_role) as conn:
            rows = conn.execute(
                "SELECT r.raw_name, r.city_area_id, c.name, r.source_id, r.first_seen "
                "FROM locality_review r LEFT JOIN area c ON c.id = r.city_area_id "
                "WHERE r.raw_name ILIKE %s ORDER BY r.first_seen DESC, r.raw_name LIMIT 200",
                (like(q),),
            ).fetchall()
            names = conn.execute(
                "SELECT parent_id, name FROM area WHERE level='locality' ORDER BY name"
            ).fetchall()
            total = conn.execute("SELECT count(*) FROM locality_review").fetchone()[0]
            ctx = {"rows": rows, "names": names, "total": total, "q": q, "attached": attached}
            return render(request, "review.html", admin, conn, **ctx)

    @router.post("/review/resolve")
    def review_resolve(
        admin: Guarded,
        raw_name: Annotated[str, Form()],
        action: Annotated[str, Form()],
        city_area_id: Annotated[str, Form()] = "",
        locality_name: Annotated[str, Form()] = "",
        alias: Annotated[str, Form()] = "",
    ):
        if action not in ("assign", "reject"):
            raise HTTPException(400, "action must be assign or reject")
        city_id = int(city_area_id) if city_area_id else None
        spaced = " ".join(locality.tokens(alias or raw_name))
        attached = 0
        with pools.as_admin(admin.db_role) as conn:
            with manual_tx(conn):
                if action == "reject":
                    conn.execute(
                        "INSERT INTO locality_reject(city_area_id, alias_spaced) VALUES (%s,%s) "
                        "ON CONFLICT DO NOTHING",
                        (city_id, " ".join(locality.tokens(raw_name))),
                    )
                else:
                    attached = assign_alias(conn, city_id, spaced, locality_name)
                conn.execute(
                    "DELETE FROM locality_review WHERE raw_name=%s AND "
                    "city_area_id IS NOT DISTINCT FROM %s",
                    (raw_name.strip()[:300], city_id),
                )
            if action == "assign":
                refresh_public(conn)
        return RedirectResponse(f"/admin/review?attached={attached}", status_code=303)

    def assign_alias(conn, city_id: int | None, spaced: str, locality_name: str) -> int:
        """Point an alias at a locality of this city, then attach the entities it now matches."""
        if city_id is None or not spaced:
            raise HTTPException(400, "assigning needs a city and a usable alias")
        target = conn.execute(
            "SELECT id FROM area WHERE level='locality' AND parent_id=%s "
            "AND lower(btrim(name)) = lower(btrim(%s))",
            (city_id, locality_name),
        ).fetchone()
        if target is None:
            raise HTTPException(400, f"no locality named {locality_name!r} in that city")
        clash = conn.execute(
            "SELECT area_id FROM locality_alias WHERE city_area_id=%s AND alias_spaced=%s",
            (city_id, spaced),
        ).fetchone()
        if clash and clash[0] != target[0]:
            raise HTTPException(409, "that alias already points at another locality")
        conn.execute(
            "INSERT INTO locality_alias(city_area_id, alias_spaced, alias_norm, area_id) "
            "VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            (city_id, spaced, spaced.replace(" ", ""), target[0]),
        )
        publish.suppress_areas(conn, [target[0]])
        return locality.rematch_entities(conn, city_id)

    # --- ledger, sources, expansion, coverage --------------------------------------------------
    @router.get("/ledger", response_class=HTMLResponse)
    def ledger(request: Request, admin: Authed, source: str = ""):
        with pools.as_admin(admin.db_role) as conn:
            rows = conn.execute(
                "SELECT batch_id, source_id, outcome, reason, file_sha256, as_of, date_basis, "
                "rows_in, inserted, quarantined, held, operator, created_at FROM import_ledger "
                "WHERE (%s = '' OR source_id = %s) ORDER BY created_at DESC LIMIT 200",
                (source, source),
            ).fetchall()
            return render(request, "ledger.html", admin, conn, rows=rows, source=source)

    @router.get("/sources", response_class=HTMLResponse)
    def sources(request: Request, admin: Authed):
        with pools.as_admin(admin.db_role) as conn:
            rows = conn.execute(
                "SELECT s.id, s.origin_family, s.measure_type::text, s.enabled, "
                "s.routes ? 'mapping', (SELECT max(created_at) FROM import_ledger l "
                "  WHERE l.source_id = s.id AND l.outcome='committed') FROM source_registry s "
                "ORDER BY s.id"
            ).fetchall()
            return render(request, "sources.html", admin, conn, rows=rows)

    @router.post("/sources/{source_id}/enabled")
    def source_switch(source_id: str, admin: Guarded, value: Annotated[str, Form()] = ""):
        if value not in ("on", "off"):
            raise HTTPException(400, "value must be on or off")
        with pools.as_admin(admin.db_role) as conn:
            with manual_tx(conn):  # one transaction: never switched off without the suppression
                if value == "off":
                    publish.suppress_for_source(conn, source_id)
                done = conn.execute(
                    "UPDATE source_registry SET enabled=%s WHERE id=%s RETURNING id",
                    (value == "on", source_id),
                ).fetchone()
            if done is None:
                raise HTTPException(404, "unknown source")
            refresh_public(conn)  # public pages must stop (or start) reflecting this source now
        return RedirectResponse("/admin/sources", status_code=303)

    @router.post("/refresh")
    def refresh_now(admin: Guarded):
        with pools.as_admin(admin.db_role) as conn:
            refresh_public(conn)
        return RedirectResponse("/admin/sources", status_code=303)

    @router.get("/expansion", response_class=HTMLResponse)
    def expansion(request: Request, admin: Authed, area: str = "Ahmedabad"):
        with pools.as_admin(admin.db_role) as conn:
            choices = [
                r[0]
                for r in conn.execute(
                    "SELECT name FROM area WHERE level IN ('state','city') ORDER BY name"
                )
            ]
            found = conn.execute(
                "SELECT id, level::text, name FROM area WHERE level IN ('state','city') "
                "AND lower(name)=lower(%s) ORDER BY level LIMIT 1",
                (area,),
            ).fetchone()
            sources_, gaps = expansion_rows(conn, found) if found else ([], [])
            ctx = {
                "area": area,
                "choices": choices,
                "found": found,
                "sources": sources_,
                "gaps": gaps,
            }
            return render(request, "expansion.html", admin, conn, **ctx)

    @router.get("/coverage", response_class=HTMLResponse)
    def coverage_page(request: Request, admin: Authed, city: str = "Ahmedabad"):
        with pools.as_admin(admin.db_role) as conn:
            cities = [
                r[0]
                for r in conn.execute(
                    "SELECT DISTINCT c.name FROM area c JOIN area l ON l.parent_id=c.id "
                    "AND l.level='locality' WHERE c.level='city' ORDER BY 1"
                )
            ]
            if city not in cities:
                raise HTTPException(404, "unknown city")
            reports = report.coverage_all(conn, city)
            qa = conn.execute(
                "SELECT q.projects_in_district, q.matched, q.unmatched_address, "
                "q.ambiguous_address, q.no_address FROM city_address_qa q JOIN area c "
                "ON c.id=q.city_area_id WHERE c.name=%s",
                (city,),
            ).fetchone()
            export = conn.execute(
                "SELECT rows_in_export, site_reported, as_of FROM published.export_coverage "
                "WHERE source='gujrera'"
            ).fetchone()
            rows = [reports[(p, b)] for p in PTYPES for b in PUBLISH_BASES]
            ctx = {"city": city, "cities": cities, "rows": rows, "qa": qa, "export": export}
            return render(request, "coverage.html", admin, conn, **ctx)

    @router.get("/performance", response_class=HTMLResponse)
    def performance_page(request: Request, admin: Authed):
        with pools.as_admin(admin.db_role) as conn:
            return render(request, "performance.html", admin, conn, **performance.load())

    return router


def expansion_rows(conn, found) -> tuple[list[dict], list[str]]:
    """Every registry source with the records it holds for this state/city, and checklist gaps."""
    area_id, level, name = found
    scope = (
        [area_id]
        if level == "city"
        else [r[0] for r in conn.execute("SELECT id FROM area WHERE parent_id=%s", (area_id,))]
    )
    series_n = dict(
        conn.execute(
            "SELECT source_id, count(*) FROM series_point WHERE area_id = ANY(%s) GROUP BY 1",
            (scope + [area_id],),
        ).fetchall()
    )
    entity_n = dict(
        conn.execute(
            "SELECT e.source_id, count(*) FROM entity e JOIN area l ON l.id=e.area_id "
            "WHERE l.parent_id = ANY(%s) GROUP BY 1",
            (scope,),
        ).fetchall()
    )
    district_n = conn.execute(
        "SELECT count(*) FROM gujrera_latest g JOIN district_alias da ON da.norm = "
        "g.fields->>'district_norm' JOIN area d ON d.id = da.area_id WHERE "
        + ("d.parent_id = %(a)s" if level == "state" else "d.name = %(n)s"),
        {"a": area_id, "n": name},
    ).fetchone()[0]
    rows = conn.execute(
        "SELECT s.id, s.measure_type::text, s.enabled, "
        "(SELECT max(created_at) FROM import_ledger WHERE source_id=s.id AND outcome='committed'), "
        "(SELECT route FROM import_ledger WHERE source_id=s.id AND outcome='committed' "
        "  ORDER BY created_at DESC LIMIT 1), "
        "(SELECT max(created_at) FROM import_ledger WHERE source_id=s.id "
        "  AND outcome IN ('failed','blocked')), "
        "(SELECT reason FROM import_ledger WHERE source_id=s.id "
        "  AND outcome IN ('failed','blocked') ORDER BY created_at DESC LIMIT 1) "
        "FROM source_registry s ORDER BY s.id"
    ).fetchall()
    sources_ = []
    for sid, measure, enabled, last_ok, route, last_fail, fail_reason in rows:
        records = series_n.get(sid, 0) + entity_n.get(sid, 0)
        records += district_n if sid == "gujrera" else 0
        sources_.append(
            {
                "id": sid,
                "measure": measure,
                "enabled": enabled,
                "records": records,
                "last_ok": last_ok,
                "route": route,
                "last_fail": last_fail,
                "fail_reason": fail_reason,
            }
        )
    covered = {s["measure"] for s in sources_ if s["records"] and s["enabled"]}
    gaps = [label for label, measure in CHECKLIST if measure not in covered]
    gaps.append("IGR registrations (no source in the registry yet)")
    return sources_, gaps
