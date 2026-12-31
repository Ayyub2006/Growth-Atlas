"""Per-project facts for developer profile pages, keyed by the register's reg_no (plan 2026-12-12 Task 1).

Pure (no I/O): scripts/build_developer_facts.py feeds it rows read from the staged GujRERA tables and the published register and writes
web/data/developer-facts.json. Data findings that shaped the rules (live DB, delta 2026-12-10):
- carpet_area is NOT reliably per unit (see CARPET_SQM_MIN/MAX); only residential BHK lines inside the band give typical sizes.
- extensions is a JSON list text like '["EX1", "EX2"]'; area_unit_src is 'sqm'; units carpet_area is per unit, in sqm; bhk is '2.0' style.
- 9,747 of 17,129 staged projects have NO rera_no, so the exact reg_no join reaches only 7,379. Exact normalized name + start + completion date
  reaches 9,724 more, each unique both ways. Anything ambiguous is dropped, never guessed.
- units_booked on the units table is blank or partial (104k booked vs 924k on block inventory for the same projects), so booked and unbooked
  come ONLY from block inventory (deduped to the latest observation per block). The units table gives totals, classes, BHK and carpet area.
- units_completed and months_delayed are 0 everywhere (unverified): never emitted.
"""

import json
import re
from collections import defaultdict

SQM_TO_SQFT = 10.7639
# The units table's carpet_area is per unit on some lines and a line total on others (median flat line 4,899 sqm). A value is read as a per-unit size only
# inside this residential band; anything outside is dropped, never divided or guessed.
CARPET_SQM_MIN, CARPET_SQM_MAX = 15.0, 400.0


def _num(v) -> float | None:
    try:
        s = str(v).strip()
        return float(s) if s not in ("", "None", "null") else None
    except ValueError:
        return None


def _pos(v) -> float | None:
    n = _num(v)
    return n if n is not None and n > 0 else None


def _key(name: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def _d(v) -> str:
    return str(v or "")[:10]


def link_projects(register: list[dict], projects: list[dict]) -> dict[str, tuple[str, str]]:
    """prj_reg_id -> (reg_no, how). how is 'rera' (exact reg_no) or 'name_dates' (unique normalized name + start + completion)."""
    reg_nos = {r["reg_no"] for r in register}
    out: dict[str, tuple[str, str]] = {}
    claimed: set[str] = set()
    rest: list[dict] = []
    for p in projects:
        rn = p.get("rera_no")
        if rn and rn in reg_nos and rn not in claimed:
            out[p["prj_reg_id"]] = (rn, "rera")
            claimed.add(rn)
        else:
            rest.append(p)
    reg_by_key: dict[tuple, list[str]] = defaultdict(list)
    for r in register:
        if r["reg_no"] not in claimed:
            reg_by_key[(_key(r["name"]), _d(r["start_date"]), _d(r["completion_date"]))].append(r["reg_no"])
    proj_by_key: dict[tuple, list[str]] = defaultdict(list)
    for p in rest:
        proj_by_key[(_key(p["name"]), _d(p["start_date"]), _d(p["completion_date"]))].append(p["prj_reg_id"])
    for k, prjs in proj_by_key.items():
        if k[0] and len(prjs) == 1 and len(reg_by_key.get(k, [])) == 1:
            out[prjs[0]] = (reg_by_key[k][0], "name_dates")
    return out


def _bhk_label(v: str) -> str | None:
    n = _num(v)
    if n is not None:
        return f"{n:g} BHK" if n > 0 else None
    s = str(v or "").strip()
    return s or None


def build_facts(register: list[dict], projects: list[dict], units: list[dict], blocks: list[dict]) -> dict[str, dict]:
    links = link_projects(register, projects)
    reg_by_no = {r["reg_no"]: r for r in register}
    proj_by_id = {p["prj_reg_id"]: p for p in projects}
    units_by: dict[str, list[dict]] = defaultdict(list)
    for u in units:
        units_by[u["prj_reg_id"]].append(u)
    latest: dict[tuple[str, str], dict] = {}
    for b in blocks:
        k = (b["prj_reg_id"], b["block_key"])
        if k not in latest or str(b["observed_at"]) > str(latest[k]["observed_at"]):
            latest[k] = b
    inv: dict[str, list[dict]] = defaultdict(list)
    for (prj, _), b in latest.items():
        inv[prj].append(b)

    out: dict[str, dict] = {}
    for prj, (reg_no, how) in links.items():
        p, r = proj_by_id[prj], reg_by_no[reg_no]
        ul = units_by.get(prj, [])
        classes: dict[str, int] = defaultdict(int)
        bhk: dict[str, int] = defaultdict(int)
        sizes: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])  # label -> [sum(sqm*units), units]
        for u in ul:
            t = _pos(u.get("units_total"))
            if t is None:
                continue
            classes[u.get("unit_class") or "other"] += int(t)
            lab = _bhk_label(u.get("bhk"))
            if lab:
                bhk[lab] += int(t)
            c = _pos(u.get("carpet_area"))
            if lab and c is not None and u.get("unit_class") == "residential" and CARPET_SQM_MIN <= c <= CARPET_SQM_MAX:
                sizes[lab][0] += c * t
                sizes[lab][1] += t
        rows = inv.get(prj, [])
        if rows:
            booked = sum(int(_num(b["units_booked"]) or 0) for b in rows)
            unbooked = sum(int(_num(b["units_unbooked"]) or 0) for b in rows)
            total, basis = booked + unbooked, "block"
        else:
            booked = unbooked = None
            total = sum(classes.values()) or None
            basis = "units" if total else None
        try:
            ext = len(json.loads(p.get("extensions") or "[]"))
        except (ValueError, TypeError):
            ext = None
        land = _pos(p.get("land_area"))
        ok = r.get("price_quality") == "ok"
        out[reg_no] = {
            "link": how,
            "status": (p.get("status") or "").lower() or None,
            "start": _d(r["start_date"]) or None,
            "completion": _d(r["completion_date"]) or None,
            "units": total or None,
            "booked": booked,
            "unbooked": unbooked,
            "basis": basis,
            "blocks": len(rows) or None,
            "classes": dict(classes),
            "bhk": dict(bhk),
            "bhk_sqft": {k: [round(v[0] / v[1] * SQM_TO_SQFT), int(v[1])] for k, v in sizes.items() if v[1] > 0},
            "land_sqft": round(land * SQM_TO_SQFT) if land and p.get("area_unit_src") == "sqm" else None,
            "cost": _pos(p.get("total_cost")) or _pos(p.get("estimated_cost")),
            "ext": ext,
            "price_min": _pos(r.get("price_min")) if ok else None,
            "price_max": _pos(r.get("price_max")) if ok else None,
        }
    return out
