"""Pilot: look up the promoter (company) behind public GujRERA registration numbers.

  fetch_promoters.py <list.txt> <out.csv>      list lines: "<reg_no> ; <area label>" (duplicates are looked up once)

Access decision: docs/access_decisions/gujrera-promoters-2026-11-28.md (two public calls per number, 3 s apart, stop at any challenge).
Only reg_no, promoter id/name/type and project name/type are kept; contacts and every other field are dropped in memory. The NAME of an individual
or proprietor is withheld (type kept).
"""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx
import psycopg

from atlas_engine.redact import mask_contacts

BASE = "https://gujrera.gujarat.gov.in/project_reg/public"
PACE_SECONDS = 3.0
INDIVIDUAL_MARKERS = ("INDIVIDUAL", "PROPRIETOR")
FIELDS = [
    "reg_no",
    "promoter_id",
    "promoter_name",
    "promoter_type",
    "project_name",
    "project_type",
    "name_withheld",
]


def is_challenge(status: int, body: str) -> bool:
    return status in (403, 429) or body.lstrip()[:1] == "<"


def extract_promoter(payload: dict) -> dict | None:
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict) or not data.get("projRegNo"):
        return None
    kind = str(data.get("promoterType") or "")
    withheld = any(marker in kind.upper() for marker in INDIVIDUAL_MARKERS)
    name = "" if withheld else mask_contacts(str(data.get("promoterName") or ""))
    return {
        "reg_no": str(data["projRegNo"]),
        "promoter_id": str(data.get("promoterId") or ""),
        "promoter_name": name,
        "promoter_type": kind,
        "project_name": mask_contacts(str(data.get("projectName") or "")),
        "project_type": str(data.get("projectType") or ""),
        "name_withheld": withheld,
    }


def find_project_id(results: object, reg_no: str) -> int | None:
    """The id of the search hit whose registration number equals reg_no exactly."""
    stack = [results]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            number = item.get("regNo") or item.get("projRegNo")
            ident = item.get("entityId") or item.get("projRegId")
            if number == reg_no and ident is not None:
                return int(ident)
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
    return None


def _json(response: httpx.Response) -> dict:
    if is_challenge(response.status_code, response.text):
        raise SystemExit(
            f"STOPPED: challenge or block ({response.status_code}) at {response.request.url}"
        )
    response.raise_for_status()
    return response.json()


def lookup(client: httpx.Client, reg_no: str) -> tuple[dict | None, str]:
    search = _json(
        client.post(f"{BASE}/global-search", json={"query": reg_no, "startWith": 0, "dataSize": 25})
    )
    project_id = find_project_id(search, reg_no)
    if project_id is None:
        return None, f"{BASE}/global-search"
    time.sleep(PACE_SECONDS)
    url = f"{BASE}/alldatabyprojectid/{project_id}"
    return extract_promoter(_json(client.get(url))), url


def batches(ids: list[int], size: int):
    for start in range(0, len(ids), size):
        yield ids[start : start + size]


def done_ids(out_dir: Path) -> set[int]:
    seen: set[int] = set()
    for path in out_dir.glob("promoters_*.csv"):
        with path.open(newline="", encoding="utf-8") as fh:
            seen |= {int(r["prj_reg_id"]) for r in csv.DictReader(fh)}
    return seen


def engine_crawling_gujrera() -> bool:
    return (
        subprocess.run(
            ["pgrep", "-f", "cli run gujrera"], check=False, capture_output=True
        ).returncode
        == 0
    )


DISTRICT_ORDER: list[
    str
] = []  # filled from the DB at import time by district_order(); a plain list, biggest district first


def district_order(conn=None) -> list[str]:
    """Every GujRERA district, biggest project count first. Cached at module load; pass a connection only in tests."""
    global DISTRICT_ORDER
    owns_conn = conn is None
    conn = conn or psycopg.connect(os.environ["DATABASE_URL"])
    try:
        rows = conn.execute(
            "SELECT district_id FROM project GROUP BY district_id ORDER BY count(*) DESC"
        ).fetchall()
    finally:
        if owns_conn:
            conn.close()
    DISTRICT_ORDER = [d for (d,) in rows]
    return DISTRICT_ORDER


def bulk(out_dir: Path) -> None:
    """Every GujRERA project nationwide, one detail call each, CSV batches of 500 per district, biggest district first."""
    out_dir.mkdir(parents=True, exist_ok=True)
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        districts = district_order(conn)
        rows = conn.execute(
            "SELECT district_id, prj_reg_id FROM project ORDER BY prj_reg_id"
        ).fetchall()
    finished = done_ids(out_dir)
    errors = 0
    with httpx.Client(
        timeout=30, headers={"User-Agent": "Mozilla/5.0 (compatible; atlas-research)"}
    ) as client:
        for district in districts:
            todo = [pid for d, pid in rows if d == district and pid not in finished]
            for number, chunk in enumerate(
                batches(todo, 500), start=1 + len(list(out_dir.glob(f"promoters_{district}_*.csv")))
            ):
                out = []
                for pid in chunk:
                    while engine_crawling_gujrera():
                        time.sleep(30)
                    url = f"{BASE}/alldatabyprojectid/{pid}"
                    try:
                        row = extract_promoter(_json(client.get(url)))
                        errors = 0
                    except httpx.HTTPError as exc:
                        errors += 1
                        row = None
                        print(f"error {pid}: {type(exc).__name__}", flush=True)
                        if errors >= 3:
                            raise SystemExit("STOPPED: 3 consecutive errors") from exc
                    out.append(
                        {
                            "prj_reg_id": pid,
                            "district": district,
                            "matched": row is not None,
                            **(row or dict.fromkeys(FIELDS, "")),
                            "source_url": url,
                            "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
                        }
                    )
                    time.sleep(PACE_SECONDS)
                path = out_dir / f"promoters_{district}_{number:03d}.csv"
                with path.open("w", newline="", encoding="utf-8") as fh:
                    writer = csv.DictWriter(fh, fieldnames=list(out[0]))
                    writer.writeheader()
                    writer.writerows(out)
                print(
                    f"{path.name}: attempted {len(out)} matched {sum(r['matched'] for r in out)}",
                    flush=True,
                )


def main() -> None:
    if sys.argv[1] == "--bulk":
        return bulk(Path(sys.argv[2]))
    lines = [ln.split(";") for ln in Path(sys.argv[1]).read_text().splitlines() if ln.strip()]
    labels = {}
    for parts in lines:
        labels.setdefault(parts[0].strip(), parts[1].strip() if len(parts) > 1 else "")
    rows = []
    with httpx.Client(
        timeout=30, headers={"User-Agent": "Mozilla/5.0 (compatible; atlas-research)"}
    ) as client:
        for reg_no, label in labels.items():
            row, url = lookup(client, reg_no)
            rows.append(
                {
                    "requested_reg_no": reg_no,
                    "area_label": label,
                    "matched": row is not None,
                    **(row or dict.fromkeys(FIELDS, "")),
                    "source_url": url,
                    "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
                }
            )
            time.sleep(PACE_SECONDS)
    with Path(sys.argv[2]).open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({"attempted": len(rows), "matched": sum(r["matched"] for r in rows)}))


if __name__ == "__main__":
    main()
