"""RBI Handbook of Statistics on the Indian Economy 2025, Table 10: per capita net state domestic product at constant prices, by state -> reference extract.

  extract_rbi_state_income.py

The page lists the table in three blocks of states; each block has year rows under a price-base heading ("Base : 1999-2000", 2004-05, 2011-12).
Cells of "." are not available and are dropped. Values at different bases are NOT comparable, so the base is kept on every row. Reads DATABASE_URL.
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
URL = "https://rbi.org.in/Scripts/PublicationsView.aspx?id=23184"
YEAR = re.compile(r"^\d{4}-\d{2}$")
BASE = re.compile(r"Base\s*:\s*([\d-]+)")


def cells(row) -> list[str]:
    return [re.sub(r"\s+", " ", c.text()).strip() for c in row.css("td,th")]


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        path = Path(
            conn.execute(
                "SELECT path FROM document WHERE url = %s ORDER BY fetched_at DESC LIMIT 1", (URL,)
            ).fetchone()[0]
        )
    tables = [
        t
        for t in LexborHTMLParser(path.read_text(errors="ignore")).css("table")
        if any(cells(r)[:1] == ["State / Union Territory"] for r in t.css("tr"))
    ]
    rows, problems, states_seen = [], [], set()
    for table in tables:
        names, base = [], None
        for row in table.css("tr"):
            c = cells(row)
            if c[:1] == ["State / Union Territory"]:
                names = c[1:]
            elif len(c) == 1 and (m := BASE.search(c[0])):
                base = m[1]
            elif c and YEAR.match(c[0]):
                if base is None or len(c) - 1 != len(names):
                    problems.append(
                        f"row {c[0]} has {len(c) - 1} cells for {len(names)} states (base {base})"
                    )
                    continue
                for name, value in zip(names, c[1:], strict=True):
                    if value.isdigit():
                        rows.append(
                            {
                                "state": name,
                                "price_base": base,
                                "year": c[0],
                                "per_capita_nsdp_rs": int(value),
                            }
                        )
                        states_seen.add(name)
    if not any(
        r["state"] == "Gujarat" and r["year"] == "2023-24" and r["price_base"] == "2011-12"
        for r in rows
    ):
        problems.append("Gujarat 2023-24 (2011-12 base) missing")
    write_extract(ROOT, "rbi", "per_capita_nsdp_constant_prices", ["state", "price_base", "year", "per_capita_nsdp_rs"], rows, document_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), document_url=URL,
                  method="HTML tables of the RBI publication page, year rows by state, '.' cells dropped", validation=problems,
                  note="RBI Handbook of Statistics on the Indian Economy 2025, Table 10, per capita NSDP in rupees at constant prices. Series at different price bases are not comparable; All-India per capita NNI is included as a state row. 2024-25 is partly missing.")  # fmt: skip
    print(
        f"{len(rows)} rows, {len(states_seen)} states/series, bases {sorted({r['price_base'] for r in rows})}; problems: {problems or 'none'}"
    )


if __name__ == "__main__":
    main()
