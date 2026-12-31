"""RBI Handbook of Statistics on Indian States: urban population (Table 3) and construction GSVA (Table 39) by state -> reference extracts.

  extract_rbi_state_tables.py

Both pages hold their tables as HTML. Urban population is in thousands for census years 1951-2011; construction gross state value added is
in rupees lakh at current prices, in blocks per price base (2004-05, 2011-12). '-' cells are not available and are dropped; values at
different bases are not comparable, so the base is kept on every row. Reads DATABASE_URL.
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

import psycopg
from selectolax.lexbor import LexborHTMLParser

from atlas_engine.reference.extracts import write_extract

ROOT = Path(__file__).resolve().parent.parent / "extracts"
URBAN_URL = "https://www.rbi.org.in/Scripts/PublicationsView.aspx?id=21393"
GSVA_URL = "https://rbi.org.in/scripts/PublicationsView.aspx?id=22103"
YEAR = re.compile(r"^\d{4}(-\d{2})?$")
BASE = re.compile(r"Base\s*:\s*([\d-]+)")


def cells(row) -> list[str]:
    return [re.sub(r"\s+", " ", c.text()).strip() for c in row.css("td,th")]


def load(conn: psycopg.Connection, url: str) -> tuple[list, str]:
    path = Path(
        conn.execute(
            "SELECT path FROM document WHERE url ILIKE %s ORDER BY fetched_at DESC LIMIT 1", (url,)
        ).fetchone()[0]
    )
    return LexborHTMLParser(path.read_text(errors="ignore")).css("table"), hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def blocks(tables: list, value_key: str, default_base: str | None = None) -> list[dict]:
    """Rows {state, base, period, value} from tables whose year header row precedes state rows of the same width."""
    out = []
    for table in tables:
        rows = [cells(r) for r in table.css("tr")]
        if len(rows) > 100:  # the page repeats everything as one flattened table
            continue
        base, years = default_base, None
        for row in rows:
            joined = " ".join(row)
            if m := BASE.search(joined):
                base = m[1]
            head = [c for c in row if YEAR.match(c)]
            if len(head) >= 4 and len(head) >= len(row) - 1:
                years = head
            elif years and len(row) == len(years) + 1 and not YEAR.match(row[0]):
                out += [
                    {"state": row[0], "price_base": base or "", "period": y, value_key: int(v)}
                    for y, v in zip(years, row[1:], strict=True)
                    if v.isdigit()
                ]
    seen: dict[tuple, dict] = {}
    for row in out:  # a page may repeat a table: keep the first of each (state, base, period)
        seen.setdefault((row["state"], row["price_base"], row["period"]), row)
    return list(seen.values())


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        urban_tables, urban_sha = load(conn, URBAN_URL)
        gsva_tables, gsva_sha = load(conn, GSVA_URL)
    urban = blocks(urban_tables, "urban_population_thousands")
    gsva = blocks(gsva_tables, "construction_gsva_rs_lakh")
    for name, rows, sha, url, key, note in (
        (
            "urban_population_census",
            urban,
            urban_sha,
            URBAN_URL,
            "urban_population_thousands",
            "RBI Handbook of Statistics on Indian States Table 3: urban population by state, census years 1951-2011, thousands. Boundaries are as at each census.",
        ),
        (
            "construction_gsva_current_prices",
            gsva,
            gsva_sha,
            GSVA_URL,
            "construction_gsva_rs_lakh",
            "RBI Handbook of Statistics on Indian States Table 39: gross state value added of construction, current prices, rupees lakh, by price base. Different bases are not comparable; recent years may be provisional or missing.",
        ),
    ):
        states = {r["state"] for r in rows}
        problems = (
            []
            if any("Gujarat" == s for s in states) and len(states) >= 30
            else [
                f"{len(states)} states read; Gujarat {'present' if 'Gujarat' in states else 'missing'}"
            ]
        )
        write_extract(
            ROOT,
            "rbi",
            name,
            ["state", "price_base", "period", key],
            rows,
            document_sha256=sha,
            document_url=url,
            method="HTML tables of the RBI publication page; '-' cells dropped",
            validation=problems,
            note=note,
        )
        print(
            f"{name}: {len(rows)} rows, {len(states)} states/series; problems {problems or 'none'}"
        )


if __name__ == "__main__":
    main()
