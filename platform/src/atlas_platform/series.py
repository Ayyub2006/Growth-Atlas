"""Index series (NHB, RBI): source ledger seed, series import and per-area coverage.

Measures stay in separate layers: a point is stored under its own source, measure type, base and
area, and is never spliced or rescaled. Only exact scopes are reported: an All India point is
evidence for the country area, never for a state or city.
"""

import csv
import hashlib
import io
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4

import psycopg
import yaml
from psycopg.types.json import Jsonb

from atlas_platform.areas import get_or_create_area as _area
from atlas_platform.guard import GuardReport
from atlas_platform.importer import SERIES_PROVENANCE, ImportFailed, _ledger

DEFAULT_OVERLAP_TOLERANCE = Decimal("1.0")
_NHB_COL = re.compile(r"^(mar|jun|sep|dec)(\d\d)$")


def load_sources(conn: psycopg.Connection, yaml_path: Path) -> int:
    """Upsert sources, geography and source-specific city aliases. Returns the source count."""
    doc = yaml.safe_load(Path(yaml_path).read_text())
    for src in doc["sources"]:
        conn.execute(
            "INSERT INTO source_registry(id, origin_family, measure_type, routes, licence_note, "
            "allowed_area_levels, enabled) VALUES (%s,%s,%s,%s,%s,%s::area_level[],%s) "
            # Operator-owned state (enabled, saved routes/mapping, independence) is NEVER
            # overwritten by a re-seed (Codex 2026-11-25): seed only fills reference metadata
            # and adds route keys the operator has not set (existing keys win).
            "ON CONFLICT (id) DO UPDATE SET origin_family=EXCLUDED.origin_family, "
            "measure_type=EXCLUDED.measure_type, "
            "routes=EXCLUDED.routes || source_registry.routes, "
            "licence_note=EXCLUDED.licence_note, "
            "allowed_area_levels=EXCLUDED.allowed_area_levels",
            (
                src["id"],
                src["origin_family"],
                src["measure_type"],
                Jsonb(src.get("routes", {})),
                src.get("licence_note"),
                src["allowed_area_levels"],
                src.get("enabled", True),
            ),
        )
    country = _area(conn, "country", doc["country"], None)
    for source_id, labels in doc.get("country_aliases", {}).items():
        for label in labels:
            _alias(conn, label, country, source_id)
    for entry in doc["cities"]:
        state = _area(conn, "state", entry["state"], country)
        city = _area(conn, "city", entry["city"], state)
        for source_id, label in entry["aliases"].items():
            _alias(conn, label, city, source_id)
    return len(doc["sources"])


def _alias(conn, label: str, area_id: int, source_id: str) -> None:
    conn.execute(
        "INSERT INTO area_alias(alias, area_id, source_id) VALUES (%s,%s,%s) "
        "ON CONFLICT (alias, source_id) DO UPDATE SET area_id=EXCLUDED.area_id",
        (label, area_id, source_id),
    )


def _lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.strip() and not line.startswith("#")]


def _num(text: str | None) -> Decimal | None:
    try:
        return Decimal((text or "").strip())
    except InvalidOperation:
        return None


def _nhb_period(col: str) -> str:
    month, year = _NHB_COL.match(col).groups()
    return f"{month.capitalize()}-20{year}"


def parse_series(text: str, base: str | None) -> list[dict]:
    """Rows of {label, period, base, value, provisional}. Layout is detected from the header."""
    rows = list(csv.DictReader(io.StringIO("\n".join(_lines(text)))))
    header = list(rows[0].keys()) if rows else []
    out: list[dict] = []
    if "base_year" in header:  # RBI long layout, base carried per row
        for r in rows:
            out.append(
                {
                    "label": r["city"].strip(),
                    "period": r["fiscal_quarter"].strip(),
                    "base": r["base_year"].strip(),
                    "value": _num(r["hpi"]),
                    "provisional": (r.get("flag") or "").strip() == "provisional",
                }
            )
    elif header and header[0] == "quarter":  # RBI wide layout: a row per quarter
        for r in rows:
            period = r["quarter"].strip()
            provisional = period.endswith("p")
            for label in header[1:]:
                out.append(
                    {
                        "label": label.strip(),
                        "period": period.removesuffix("p"),
                        "base": base,
                        "value": _num(r[label]),
                        "provisional": provisional,
                    }
                )
    elif "city" in header and any(_NHB_COL.match(c) for c in header):  # NHB: a row per city
        cols = [c for c in header if _NHB_COL.match(c)]
        for r in rows:
            for col in cols:
                out.append(
                    {
                        "label": r["city"].strip(),
                        "period": _nhb_period(col),
                        "base": base,
                        "value": _num(r[col]),
                        "provisional": False,
                    }
                )
    else:
        raise ImportFailed(f"unrecognised series layout; header: {header}")
    if any(p["base"] is None for p in out):
        raise ImportFailed("a base is required for this file (it carries no base_year column)")
    return out


def import_series(
    conn: psycopg.Connection,
    path: Path,
    source_id: str,
    measure_type: str,
    base: str | None,
) -> GuardReport:
    """Import an index file straight into series_point; contradictions are held, not stored."""
    batch_id = uuid4()
    sha = None
    try:
        data = Path(path).read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        with conn.transaction():
            return _import(
                conn, batch_id, sha, data.decode("utf-8-sig"), source_id, measure_type, base
            )
    except (ImportFailed, OSError, UnicodeDecodeError, KeyError, psycopg.Error) as exc:
        reason = str(exc) if isinstance(exc, ImportFailed) else f"{type(exc).__name__}: {exc}"
        _ledger(
            conn,
            batch_id,
            source_id,
            sha,
            None,
            "failed",
            reason,
            GuardReport(),
            "series",
            SERIES_PROVENANCE,
        )
        raise ImportFailed(reason) from exc


def _import(conn, batch_id, sha, text, source_id, measure_type, base) -> GuardReport:
    src = conn.execute(
        "SELECT measure_type::text, origin_family, routes, enabled FROM source_registry "
        "WHERE id=%s",
        (source_id,),
    ).fetchone()
    if src is None:
        raise ImportFailed(f"unknown source {source_id!r}")
    src_measure, family, routes, enabled = src
    if not enabled:
        raise ImportFailed(f"source {source_id!r} is switched off")
    if src_measure != measure_type:
        raise ImportFailed(f"measure {measure_type!r} does not match source ({src_measure!r})")
    points = [p for p in parse_series(text, base) if p["value"] is not None]
    areas = _resolve_labels(conn, source_id, sorted({p["label"] for p in points}))
    tolerance = Decimal(str(routes.get("overlap_tolerance", DEFAULT_OVERLAP_TOLERANCE)))
    check_overlap = bool(routes.get("overlap_check", False))

    rep = GuardReport(rows_in=len(points), batch_id=batch_id)
    _ledger(
        conn, batch_id, source_id, sha, None, "committed", None, rep, "series", SERIES_PROVENANCE
    )
    held_rows = []
    for number, p in enumerate(points, start=1):
        area_id = areas[p["label"]]
        verdict = _judge(conn, source_id, family, area_id, p, check_overlap, tolerance)
        if verdict == "new":
            conn.execute(
                "INSERT INTO series_point(source_id, measure_type, area_id, source_label, period, "
                "base, value, batch_id, provisional) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    source_id,
                    measure_type,
                    area_id,
                    p["label"],
                    p["period"],
                    p["base"],
                    p["value"],
                    batch_id,
                    p["provisional"],
                ),
            )
            rep.to_insert += 1
        elif verdict == "present":
            rep.already_present += 1
        else:
            rep.held += 1
            rep.held_reasons[verdict] = rep.held_reasons.get(verdict, 0) + 1
            held_rows.append(
                (batch_id, number, Jsonb(_jsonable(p)), Jsonb({"reason": verdict}), "held")
            )
    if held_rows:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO staging_row(batch_id,row_no,raw,norm,verdict) VALUES (%s,%s,%s,%s,%s)",
                held_rows,
            )
    conn.execute(
        "UPDATE import_ledger SET inserted=%s, skipped=%s, held=%s WHERE batch_id=%s",
        (rep.to_insert, rep.already_present, rep.held, batch_id),
    )
    return rep


def _jsonable(p: dict) -> dict:
    return {k: (str(v) if isinstance(v, Decimal) else v) for k, v in p.items()}


def _resolve_labels(conn, source_id: str, labels: list[str]) -> dict[str, int]:
    found, unknown = {}, []
    for label in labels:
        row = conn.execute(
            "SELECT area_id FROM area_alias WHERE lower(alias)=lower(%s) AND "
            "(source_id=%s OR source_id IS NULL) ORDER BY source_id NULLS LAST LIMIT 1",
            (label, source_id),
        ).fetchone()
        if row:
            found[label] = row[0]
        else:
            unknown.append(label)
    if unknown:
        raise ImportFailed(
            "no area alias for city label(s): " + ", ".join(repr(u) for u in unknown)
        )
    return found


def _judge(conn, source_id, family, area_id, p, check_overlap, tolerance) -> str:
    same = conn.execute(
        "SELECT value FROM series_point WHERE source_id=%s AND area_id=%s AND period=%s AND base=%s",
        (source_id, area_id, p["period"], p["base"]),
    ).fetchone()
    if same:
        return "present" if same[0] == p["value"] else "revision"
    if check_overlap:
        others = conn.execute(
            "SELECT sp.value FROM series_point sp JOIN source_registry s ON s.id=sp.source_id "
            "WHERE s.origin_family=%s AND sp.area_id=%s AND sp.period=%s AND sp.base <> %s",
            (family, area_id, p["period"], p["base"]),
        ).fetchall()
        if any(abs(o[0] - p["value"]) > tolerance for o in others):
            return "overlap_mismatch"
    return "new"


def coverage(conn: psycopg.Connection, area_id: int) -> list[dict]:
    """Series evidence for exactly this area (no roll-up from or to any other level)."""
    rows = conn.execute(
        "SELECT source_id, measure_type::text, base, count(*), min(period), max(period) "
        "FROM series_point WHERE area_id=%s GROUP BY 1,2,3 ORDER BY 1,3",
        (area_id,),
    ).fetchall()
    return [
        {
            "source_id": r[0],
            "measure_type": r[1],
            "base": r[2],
            "points": r[3],
            "first": r[4],
            "last": r[5],
        }
        for r in rows
    ]


def load_published_stats(conn: psycopg.Connection, yaml_path: Path) -> int:
    """Upsert source-published statistics (they override index-derived values in the views)."""
    import yaml

    doc = yaml.safe_load(yaml_path.read_text())
    n = 0
    for st in doc.get("stats", []):
        area = st["area"]
        row = conn.execute(
            "SELECT id FROM area WHERE level=%s AND name=%s", (area["level"], area["name"])
        ).fetchone()
        if row is None:
            raise ValueError(f"published stat area not found: {area}")
        conn.execute(
            "INSERT INTO published_stat_input(source_id, area_id, period, base, metric, value, "
            "evidence) VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (source_id, area_id, period, "
            "base, metric) DO UPDATE SET value=EXCLUDED.value, evidence=EXCLUDED.evidence",
            (
                st["source_id"],
                row[0],
                st["period"],
                st.get("base") or "",
                st["metric"],
                st["value"],
                st["evidence"],
            ),
        )
        n += 1
    return n
