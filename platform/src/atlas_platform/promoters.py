"""Developers / builders rollup: MacPc's public GujRERA promoter batches joined to Atlas's stored register on the EXACT reg_no.

Pure (no I/O): the CLI in scripts/build_promoter_rollup.py feeds it CSV rows and Atlas project rows and writes web/data/promoters.json.
Rules (docs/platform/GUJRERA_PROMOTER_PILOT_20261128.md):
- Coverage is stated against Atlas's stored snapshot only: a lookup whose reg_no Atlas does not hold is dropped, never shown.
- Three states per project: named (company/LLP/firm), individual (type kept, NAME WITHHELD by design), not read yet.
- No contacts, no PAN, no individuals' names ever leave this function.
"""

import re
from collections import Counter, defaultdict

_ABBREV = {"PVT": "PRIVATE", "LTD": "LIMITED", "CO": "COMPANY"}


def norm_name(name: str) -> str:
    """Registered name, comparable: upper case, punctuation to spaces, PVT/LTD/CO spelled out, M/S prefixes dropped, spaces collapsed."""
    n = re.sub(r"[^A-Z0-9 ]", " ", name.upper())
    n = re.sub(r"\b(M S|MS)\b", " ", n)
    return re.sub(r"\s+", " ", " ".join(_ABBREV.get(w, w) for w in n.split())).strip()


def _truthy(v) -> bool:
    return str(v).strip().lower() in ("true", "1", "yes")


def rollup(batch: list[dict], projects: list[dict], as_of: str, keep_projects: int = 6) -> dict:
    by_reg = {p["reg_no"]: p for p in projects}
    looked: dict[str, dict] = {}
    for r in batch:
        if r.get("reg_no") in by_reg:
            looked[r["reg_no"]] = r
    districts: dict[str, dict] = {}
    area_coverage: dict[str, dict] = {}
    for p in projects:
        r = looked.get(p["reg_no"])
        if r is None:
            state = "not_read"
        elif _truthy(r.get("name_withheld")) or not (r.get("promoter_name") or "").strip():
            state = "withheld"
        else:
            state = "named"
        d = districts.setdefault(
            p["district"], {"total": 0, "named": 0, "withheld": 0, "not_read": 0}
        )
        d["total"] += 1
        d[state] += 1
        if p.get("locality_slug"):
            c = area_coverage.setdefault(
                p["locality_slug"], {"total": 0, "named": 0, "withheld": 0, "not_read": 0}
            )
            c["total"] += 1
            c[state] += 1
    # GujRERA creates one promoter record per registration, so one company appears under many promoter_id values and in different letter case.
    # Group by NORMALISED registered name + constitution (no PAN / company number in the data): the same name with a different constitution is NOT merged.
    groups: dict[tuple[str, str, str], dict] = {}
    for reg, r in looked.items():
        if _truthy(r.get("name_withheld")) or not (r.get("promoter_name") or "").strip():
            continue  # an individual / proprietor: counted above, never listed by name
        p = by_reg[reg]
        ptype = (r.get("promoter_type") or "").strip()
        key = (p["district"], norm_name(r["promoter_name"]), ptype)
        g = groups.setdefault(
            key,
            {
                "id": norm_name(r["promoter_name"]).replace(" ", "-").lower()
                + "|"
                + ptype.lower().replace(" ", "-"),
                "type": ptype,
                "district": p["district"],
                "projects": 0,
                "areas": defaultdict(int),
                "starts": [],
                "list": [],
                "spell": Counter(),
                "recs": set(),
            },
        )
        g["spell"][re.sub(r"\s+", " ", r["promoter_name"]).strip()] += 1
        g["recs"].add(str(r["promoter_id"]))
        g["projects"] += 1
        if p.get("locality_slug"):
            g["areas"][p["locality_slug"]] += 1
        if p.get("start_year"):
            g["starts"].append(int(p["start_year"]))
        g["list"].append(
            {
                "reg_no": reg,
                "name": p["name"],
                "area": p.get("locality_slug"),
                "start": p.get("start_year"),
            }
        )
    promoters = []
    for g in groups.values():
        starts = g.pop("starts")
        spell = g.pop("spell")
        # displayed spelling: the most frequent; ties prefer the one with more capitals (the register's own upper case)
        g["name"] = min(
            spell.items(), key=lambda kv: (-kv[1], -sum(c.isupper() for c in kv[0]), kv[0])
        )[0]
        g["records"] = len(g.pop("recs"))
        g["areas"] = dict(sorted(g["areas"].items(), key=lambda kv: (-kv[1], kv[0])))
        g["first_start"], g["last_start"] = (min(starts), max(starts)) if starts else (None, None)
        g["list"] = sorted(g["list"], key=lambda x: (-(x["start"] or 0), x["name"]))[:keep_projects]
        g["listed"] = len(g["list"])
        promoters.append(g)
    promoters.sort(key=lambda g: (g["district"], -g["projects"], g["name"].lower()))
    by_area: dict[str, list[dict]] = defaultdict(list)
    for g in promoters:
        for slug, n in g["areas"].items():
            by_area[slug].append(
                {
                    "id": g["id"],
                    "name": g["name"],
                    "type": g["type"],
                    "projects": n,
                    "district": g["district"],
                }
            )
    trimmed = {
        slug: sorted(rows, key=lambda x: (-x["projects"], x["name"].lower()))[:12]
        for slug, rows in by_area.items()
    }
    return {
        "as_of": as_of,
        "districts": districts,
        "promoters": promoters,
        "by_area": trimmed,
        "area_coverage": area_coverage,
    }


def coverage_regressions(old: dict, new: dict) -> list[str]:
    """Districts whose read promoters (named + withheld) shrank between two rollups: a refresh built from fewer batch files than the shipped JSON would
    silently drop coverage, so the build refuses it. Pure."""
    out = []
    for d, o in (old.get("districts") or {}).items():
        n = (new.get("districts") or {}).get(d, {"named": 0, "withheld": 0})
        before, after = o.get("named", 0) + o.get("withheld", 0), n.get("named", 0) + n.get("withheld", 0)
        if after < before:
            out.append(f"{d}: {before} read promoters in the shipped file, {after} in the rebuild")
    return out


def overflow_lists(full: dict, cap: int = 6) -> dict[str, list[dict]]:
    """Builders whose project list is longer than the shipped cap, with the FULL list, keyed `{id}|{district}`.

    The city page shows a builder's newest few projects (rollup keep_projects); a builder's own page needs every project. `full` is a rollup() built with
    a keep_projects large enough to keep them all.
    """
    return {f"{g['id']}|{g['district']}": g["list"] for g in full["promoters"] if len(g["list"]) > cap}
