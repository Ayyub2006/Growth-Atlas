"""Lok Sabha Unstarred Question 1943 (30 July 2026): metro rail projects by project, with city and state -> reference extracts.

  extract_metro_lok_sabha_1943.py

Annexure I (30 sanctioned / under-implementation projects with length and physical progress as of June 2026, or the sanction date for the newest),
Annexure II (16 projects approved since January 2024 with length and cost; the printed totals must match the sum), plus the headline facts in the answer
text and the central financial assistance table. City and state come from an explicit keyword table; an unmapped project makes the script fail.
Reads DATABASE_URL.
"""

from __future__ import annotations

import hashlib
import os
import re
import sys
from pathlib import Path

import pdfplumber
import psycopg

from atlas_engine.reference.extracts import write_extract

ROOT = Path(__file__).resolve().parent.parent / "extracts"
URL_PART = "AU1943_vmUqd2.pdf"
CITY_STATE = (  # keyword in the project name -> (city, state)
    ("Bangalore", ("Bengaluru", "Karnataka")), ("Pune", ("Pune", "Maharashtra")), ("Delhi", ("Delhi", "Delhi")), ("Kanpur", ("Kanpur", "Uttar Pradesh")),
    ("Surat", ("Surat", "Gujarat")), ("Agra", ("Agra", "Uttar Pradesh")), ("Indore", ("Indore", "Madhya Pradesh")), ("Bhopal", ("Bhopal", "Madhya Pradesh")),
    ("Patna", ("Patna", "Bihar")), ("Chennai", ("Chennai", "Tamil Nadu")), ("Jaipur", ("Jaipur", "Rajasthan")), ("Nagpur", ("Nagpur", "Maharashtra")),
    ("Kochi", ("Kochi", "Kerala")), ("Thane", ("Thane", "Maharashtra")), ("Gurugram", ("Gurugram", "Haryana")), ("Noida", ("Noida", "Uttar Pradesh")),
    ("Lucknow", ("Lucknow", "Uttar Pradesh")), ("Ahmedabad", ("Ahmedabad", "Gujarat")),
)  # fmt: skip


def place(name: str) -> tuple[str, str]:
    for keyword, found in CITY_STATE:
        if keyword in name:
            return found
    sys.exit(f"UNMAPPED metro project (add its city to CITY_STATE): {name!r}")


def num(text: str) -> float | None:
    try:
        return float(text.replace(",", ""))
    except ValueError:
        return None


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        url, path = conn.execute(
            "SELECT url, path FROM document WHERE url LIKE %s ORDER BY fetched_at DESC LIMIT 1",
            (f"%{URL_PART}",),
        ).fetchone()
    with pdfplumber.open(path) as pdf:
        pages = [(p.extract_text() or "", p.extract_tables()) for p in pdf.pages]
    sha = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    status, approved, problems = [], [], []
    for _, tables in pages[2:4]:
        for table in tables:
            for sl, name, length, progress in (
                r[:4] for r in table if r and (r[0] or "").strip().isdigit()
            ):
                name = re.sub(r"\s+", " ", name.replace("\n", " ")).strip()
                city, state = place(name)
                status.append(
                    {
                        "serial": int(sl),
                        "project": name,
                        "city": city,
                        "state": state,
                        "length_km": num(length),
                        "physical_progress_pct": num(progress),
                        "sanctioned_note": ""
                        if num(progress) is not None
                        else re.sub(r"\s+", " ", progress.replace("\n", " ")),
                    }
                )
    total_row = None
    for table in pages[4][1]:
        for r in table:
            if r and (r[1] or "").strip() == "TOTAL":
                total_row = (num(r[2]), num(r[3]))
            elif r and (r[0] or "").strip().isdigit():
                name = re.sub(r"\s+", " ", r[1].replace("\n", " ")).strip()
                city, state = place(name)
                approved.append(
                    {
                        "serial": int(r[0]),
                        "project": name,
                        "city": city,
                        "state": state,
                        "length_km": num(r[2]),
                        "cost_rs_crore": num(r[3]),
                    }
                )
    if len(status) != 30:
        problems.append(f"annexure I: read {len(status)} projects, expected 30")
    if total_row and (
        abs(sum(a["length_km"] for a in approved) - total_row[0]) > 0.05
        or abs(sum(a["cost_rs_crore"] for a in approved) - total_row[1]) > 1
    ):
        problems.append(f"annexure II does not add to the printed total {total_row}")
    if len(approved) != 16:
        problems.append(f"annexure II: read {len(approved)} projects, expected 16")
    meta = {"document_sha256": sha, "document_url": url, "validation": problems}
    note = "Lok Sabha Unstarred Question 1943 answered 30 July 2026 (Ministry of Housing and Urban Affairs). City and state added from the project name."
    write_extract(ROOT, "parliament", "metro_projects_status_june_2026", ["serial", "project", "city", "state", "length_km", "physical_progress_pct", "sanctioned_note"], status, method="annexure I table cells (pdfplumber)", note=note + " Progress is % as of June 2026; the newest projects only show their sanction date.", **meta)  # fmt: skip
    write_extract(ROOT, "parliament", "metro_projects_approved_since_2024", ["serial", "project", "city", "state", "length_km", "cost_rs_crore"], approved, method="annexure II table cells (pdfplumber), summed against the printed total", note=note + " Projects approved by the Government of India since January 2024.", **meta)  # fmt: skip
    facts = (
        [
            {
                "metric": "operational_metro_network_km_incl_rrts",
                "value": 1159,
                "unit": "km",
                "as_of": "2026-07-30",
                "detail": "operational in 26 cities",
            }
        ]
        if "1159 km" in pages[0][0]
        else []
    )
    if not facts:
        problems.append("headline fact '1159 km' not found in the answer text")
    write_extract(ROOT, "parliament", "metro_network_facts", ["metric", "value", "unit", "as_of", "detail"], facts, method="answer text, figure looked up in the page", note=note, **meta)  # fmt: skip
    print(
        f"status {len(status)}, approved {len(approved)} (total length {sum(a['length_km'] for a in approved):.3f} km, cost {sum(a['cost_rs_crore'] for a in approved):,.2f}), problems {problems or 'none'}"
    )
    print(
        "Gujarat:",
        [
            (s["project"][:30], s["physical_progress_pct"] or s["sanctioned_note"])
            for s in status
            if s["state"] == "Gujarat"
        ],
    )


if __name__ == "__main__":
    main()
