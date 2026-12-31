"""GujRERA detail JSON -> typed `project` row. Pure function; the database wiring lives in project_store."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from atlas_engine.formats.values.inventory import parse_inventory
from atlas_engine.formats.values.names import parse_name
from atlas_engine.formats.values.rera import parse_rera
from atlas_engine.formats.values.vocab import Vocab, map_vocab
from atlas_engine.geo.resolve import StateGeo, resolve_geo
from atlas_engine.redact import redact_contacts

PARSER_VERSION = 1
SUSPECT = 0.3
REVIEW_PREFIXES = (
    "geo:conflict",
    "rera:unparsed",
    "type:unmapped",
    "status:unmapped",
    "date:",
    "json:",
)
ISO_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2})")
# Carpet and land areas look like square metres; inferred, so rows carry the flag `area:unit_inferred`.
AREA_UNIT = "sqm"


@dataclass(frozen=True)
class ProjectContext:
    geo: dict[str, StateGeo]
    project_type: Vocab
    status: Vocab
    today: date
    state_code: str = "GJ"


def _clean(text: object) -> str | None:
    if text is None or not str(text).strip():
        return None
    return redact_contacts(str(text).strip())[0]


MAX_MONEY = Decimal(10) ** 15
MAX_COUNT = 10**9


def _money(value: object, field: str, flags: list[str]) -> Decimal | None:
    if value is None or value == "":
        flags.append(f"{field}:missing")
        return None
    try:
        number = Decimal(str(value))
    except ArithmeticError:
        flags.append(f"{field}:invalid")
        return None
    if not number.is_finite() or number < 0 or number >= MAX_MONEY:
        flags.append(f"{field}:invalid")
        return None
    if number == 0:
        flags.append(f"{field}:source_zero")
        return None
    return number


def _int(value: object, field: str, flags: list[str]) -> int | None:
    """A whole, bounded, non-negative count; anything else is NULL with `<field>:invalid`."""
    if value is None or value == "":
        return None
    try:
        number = Decimal(str(value).strip())
    except ArithmeticError:
        number = None
    if number is None or not number.is_finite() or number != number.to_integral_value():
        flags.append(f"{field}:invalid")
        return None
    if number < 0 or number > MAX_COUNT:
        flags.append(f"{field}:invalid")
        return None
    return int(number)


def _iso(value: object, field: str, flags: list[str]) -> date | None:
    match = ISO_DATE.match(str(value or ""))
    if not match:
        if value:
            flags.append(f"date:{field}_invalid")
        return None
    try:
        return date.fromisoformat(match.group(1))
    except ValueError:
        flags.append(f"date:{field}_invalid")
        return None


def _units(data: dict, flags: list[str]) -> list[dict]:
    units = []
    for dev in data.get("dev") or []:
        for item in dev.get("internalDev") or []:
            kind = parse_inventory(item.get("typeOfInventory"))
            units.append(
                {
                    "raw": redact_contacts(kind.raw)[0],
                    "class": kind.unit_class,
                    "label": kind.label,
                    "bhk": float(kind.bhk) if kind.bhk is not None else None,
                    "count": item.get("noOfInventory"),
                    "booked": item.get("noOfInventoryBooked"),
                    "completed": item.get("noOfInventoryCompleted"),
                    "carpet_area": _unit_area(item.get("carpetArea"), flags),
                    "area_unit_src": AREA_UNIT,
                    "area_basis": "carpet",
                }
            )
    return units


def _unit_area(value: object, flags: list[str]) -> float | None:
    """Unit carpet area as given: blank stays NULL, a source zero is NULL with `unit_area:source_zero`."""
    local: list[str] = []
    number = _money(value, "unit_area", local)
    flags += [f for f in local if not f.endswith(":missing")]
    return float(number) if number is not None else None


def project_from_detail(
    data: dict,
    *,
    snapshot_sha256: str,
    observed_at: datetime,
    ctx: ProjectContext,
    search: dict | None = None,
    repaired: bool = False,
) -> dict | None:
    detail = (data or {}).get("projectDetail")
    if not isinstance(detail, dict):
        return None
    flags: list[str] = []
    project_id = _int(detail.get("prjRegId"), "prj_reg_id", flags)
    if not project_id:
        return None
    confidences: list[float] = []
    search = search or {}

    rera = parse_rera(search.get("reg_no"), today=ctx.today)
    if not search.get("reg_no"):
        flags.append("rera:missing")
    elif not rera.ok:
        flags.append("rera:unparsed")
    else:
        confidences.append(rera.confidence)
        flags += [f"rera:{n}" for n in rera.notes]

    geo = resolve_geo(
        ctx.geo,
        ctx.state_code,
        district=detail.get("distName") or search.get("district"),
        dist_code=search.get("dist_code"),
        rera_district=rera.district,
        taluka=detail.get("subDistName") or search.get("taluka"),
        pin=detail.get("pinCode") or search.get("pin_code"),
    )
    flags += geo.notes
    confidences.append(geo.confidence)

    name = parse_name(_clean(detail.get("projectName")))
    kind = map_vocab(detail.get("projectType"), ctx.project_type)
    status = map_vocab(detail.get("projectStatus"), ctx.status)
    if not kind.ok:
        flags.append("type:unmapped")
    if not status.ok:
        flags.append("status:unmapped")
    confidences += [c.confidence for c in (kind, status) if c.ok]

    start = _iso(detail.get("startDate"), "start", flags)
    completion = _iso(detail.get("completionDate"), "completion", flags)
    if start and completion and completion < start:
        flags.append("date:order")
    estimated = _money(detail.get("estimatedCost"), "cost", flags)
    total = _money(detail.get("totalProjectCost"), "cost", flags)
    if estimated and total and total < estimated:
        flags.append("cost:inverted")
    units = _units(data, flags)
    land = _money(detail.get("totAreaOfLand"), "land_area", flags)
    if land is not None or any(u["carpet_area"] is not None for u in units):
        flags.append("area:unit_inferred")
    if repaired:
        flags.append("json:repaired")
        confidences.append(SUSPECT)

    address = " ".join(
        filter(None, (_clean(detail.get("projectAddress")), _clean(detail.get("projectAddress2"))))
    )
    return {
        "prj_reg_id": project_id,
        "source_id": "gujrera",
        "rera_no": rera.raw if rera.ok else None,
        "rera_state": rera.state_code,
        "rera_kind": rera.kind,
        "rera_serial": rera.serial,
        "registered_on": rera.registered_on,
        "extended_to": rera.extended_to,
        "amendments": list(rera.amendments),
        "extensions": list(rera.extensions),
        "state_code": geo.state_code,
        "district_id": geo.district_id,
        "taluka_id": geo.taluka_id,
        "pin": geo.pin,
        "name": name.raw or None,
        "name_norm": name.norm or None,
        "name_key": name.key or None,
        "phase": name.phase,
        "address": address or None,
        "project_class": kind.canonical,
        "status": status.canonical,
        "status_raw": status.raw or None,
        "estimated_cost": estimated,
        "total_cost": total,
        "land_area": land,
        "area_unit_src": AREA_UNIT if land is not None else None,
        "start_date": start,
        "completion_date": completion,
        "months_delayed": _int(detail.get("noOfMonthDelayed"), "months_delayed", flags),
        "reason_delayed": _clean(detail.get("reasonForDelayed")),
        "units": units,
        "flags": sorted(set(flags)),
        "confidence": min(confidences) if confidences else 0.0,
        "needs_review": any(f.startswith(REVIEW_PREFIXES) for f in flags),
        "usable": bool(name.key),
        "parser_version": PARSER_VERSION,
        "observed_at": observed_at,
        "snapshot_sha256": snapshot_sha256,
    }
