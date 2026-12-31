"""GujRERA project import: supply evidence with promoter-declared bounds.

Prices are recomputed from the RAW cost columns; the file's *_norm columns are ignored (the
export wrote 0 for blanks). GujRERA is supply evidence only and never enters a price blend.
"""

from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from pathlib import Path

import psycopg

from atlas_platform import importer
from atlas_platform.guard import GuardReport, clean, dec_str, to_decimal
from atlas_platform.normalise import normalise_name, parse_date

SOURCE_ID = "gujrera"
# Areas are square metres (inferred, high confidence); the unit is flagged, never assumed silently.
SQM_TO_SQFT = Decimal("10.7639")
AREA_UNIT = "sqm_inferred"
MAPPING = {
    "source_key": "entity_id",
    "title": "project_name",
    "reg_no": "reg_no",
    "ptype": "project_type",
    "district": "district",
    "taluka": "taluka",
    "pin_code": "pin_code",
    "address": "address",
    "min_cost_raw": "min_cost_raw",
    "max_cost_raw": "max_cost_raw",
    "min_area_raw": "min_area_raw",
    "max_area_raw": "max_area_raw",
    "start_date": "start_date",
    "completion_date": "completion_date",
}


def price_bounds(min_raw: str | None, max_raw: str | None) -> dict:
    """Quality, normalised bounds and the swap flag, from the raw cost text only."""
    lo, hi = clean(min_raw), clean(max_raw)
    lo_n, hi_n = to_decimal(lo), to_decimal(hi)
    out = {
        "min_cost_raw": lo or "",
        "max_cost_raw": hi or "",
        "min_cost": None,
        "max_cost": None,
        "bounds_swapped": False,
    }
    if lo_n is None and hi_n is None:
        quality = "missing"
    elif (lo_n is not None and lo_n == 0) or (hi_n is not None and hi_n == 0):
        quality = "source_zero"
    elif lo_n is None or hi_n is None or lo_n < 0 or hi_n < 0:
        quality = "missing"
    else:
        quality = "ok"
        swapped = lo_n > hi_n
        lo_n, hi_n = (hi_n, lo_n) if swapped else (lo_n, hi_n)
        out.update(min_cost=dec_str(lo_n), max_cost=dec_str(hi_n), bounds_swapped=swapped)
    out["price_quality"] = quality
    return out


def _sqft(raw: str | None) -> str | None:
    value = to_decimal(raw)
    return None if value is None else dec_str(value * SQM_TO_SQFT)


def _iso(text: str | None) -> str | None:
    parsed = parse_date(clean(text))
    return parsed.isoformat() if parsed else None


def transform(raw: Mapping[str, str], mapping: Mapping[str, str]) -> tuple[str | None, dict]:
    g = {ours: raw.get(col) for ours, col in mapping.items()}
    district = clean(g.get("district"))
    fields = {
        "title": clean(g.get("title")),
        "reg_no": clean(g.get("reg_no")),
        "ptype": clean(g.get("ptype")),
        "district": district,
        "district_norm": normalise_name(district) if district else None,
        "taluka": clean(g.get("taluka")),
        "pin_code": clean(g.get("pin_code")),
        "address": clean(g.get("address")),  # project site address (used for locality matching)
        **price_bounds(g.get("min_cost_raw"), g.get("max_cost_raw")),
        "area_unit": AREA_UNIT,
        "area_unit_src": "sqm",
        "area_basis": "unknown",
        "min_area_raw": clean(g.get("min_area_raw")),
        "max_area_raw": clean(g.get("max_area_raw")),
        "min_area_sqft": _sqft(g.get("min_area_raw")),
        "max_area_sqft": _sqft(g.get("max_area_raw")),
        "start_date": _iso(g.get("start_date")),
        "completion_date": _iso(g.get("completion_date")),
    }
    return clean(g.get("source_key")), fields


def import_gujrera(conn: psycopg.Connection, path: Path, as_of: date) -> GuardReport:
    """Stage and commit a GujRERA export. quality counts every row by price_quality."""
    rep = importer.stage(
        conn,
        path,
        SOURCE_ID,
        MAPPING,
        as_of,
        "gujrera",
        transform=transform,
        date_basis="source_observed",  # the register export carries its own export date
        acquired_at=as_of,
        evidence_note=f"GujRERA register search export dated {as_of.isoformat()}",
    )
    if rep.blocked_reason:
        return rep
    quality = dict(
        conn.execute(
            "SELECT norm->'fields'->>'price_quality', count(*) FROM staging_row "
            "WHERE batch_id=%s GROUP BY 1",
            (rep.batch_id,),
        ).fetchall()
    )
    rep = importer.commit(conn, rep.batch_id)
    rep.quality = quality
    return rep


def priced_projects(conn: psycopg.Connection, only_swapped: bool = False) -> list[dict]:
    """Projects with usable declared prices (price_quality 'ok'): the only ones any price view may
    show. Missing and source_zero rows never appear."""
    rows = conn.execute(
        "SELECT e.id, e.source_key, o.fields FROM entity e JOIN LATERAL ("
        "  SELECT fields FROM observation WHERE entity_id=e.id ORDER BY as_of DESC, id DESC LIMIT 1"
        ") o ON true WHERE e.source_id=%s AND o.fields->>'price_quality'='ok' "
        "AND (NOT %s OR (o.fields->>'bounds_swapped')::boolean) ORDER BY e.id",
        (SOURCE_ID, only_swapped),
    ).fetchall()
    return [
        {
            "entity_id": r[0],
            "source_key": r[1],
            "min_cost": Decimal(r[2]["min_cost"]),
            "max_cost": Decimal(r[2]["max_cost"]),
            "district_norm": r[2]["district_norm"],
            "bounds_swapped": r[2]["bounds_swapped"],
        }
        for r in rows
    ]
