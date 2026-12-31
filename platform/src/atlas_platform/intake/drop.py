"""Profile every CSV of a drop directory, keeping each file's RELATIVE path (two subdirectories may hold the same file name)."""

import re
from pathlib import Path

from atlas_platform.intake.contracts import classify, load_contracts
from atlas_platform.intake.profile import profile_csv


def table_name(rel_path: str) -> str:
    """reference/nhb/x_2026-11-27.csv -> reference/nhb/x : the relative path without the extension and the trailing date (unique within a drop)."""
    return re.sub(r"_(\d{4}-\d{2}-\d{2})$", "", re.sub(r"\.csv$", "", rel_path))


def _date_of(rel_path: str) -> str:
    m = re.search(r"_(\d{4}-\d{2}-\d{2})\.csv$", rel_path)
    return m.group(1) if m else ""


def profile_drop(
    drop: Path, contracts: list | None = None, only: set[str] | None = None
) -> list[dict]:
    """Profile every CSV of a drop; `only` (table names) profiles just those files, so a one-table correction does not re-read the whole drop."""
    contracts = contracts if contracts is not None else load_contracts()
    files = sorted(drop.rglob("*.csv"))
    rels = [p.relative_to(drop).as_posix() for p in files]
    base = {rel: table_name(rel) for rel in rels}
    counts: dict[str, int] = {}
    for b in base.values():
        counts[b] = counts.get(b, 0) + 1
    out = []
    for p, rel in zip(files, rels, strict=True):
        # two dated snapshots of one table in a drop keep their date in the identity (both are loaded); a unique table keeps the stable name
        name = (
            base[rel]
            if counts[base[rel]] == 1 or not _date_of(rel)
            else f"{base[rel]}_{_date_of(rel)}"
        )
        if only is not None and name not in only and base[rel] not in only:
            continue
        pr = profile_csv(p)
        names = [c["name"] for c in pr["columns"]]
        cl = classify(base[rel].rsplit("/", 1)[-1], names, contracts, rel)
        reviewed = next((c.pii_reviewed for c in contracts if c.id == cl.contract), [])
        cleared = []
        for col in pr["columns"]:
            # a reviewed column loses ONLY the advisory "possible_mobile_numeric" flag; e-mails, mobiles in text and private names always stay
            if col["name"] in reviewed and "possible_mobile_numeric" in col["pii"]:
                col["pii"] = [f for f in col["pii"] if f != "possible_mobile_numeric"]
                cleared.append(
                    {
                        "column": col["name"],
                        "flag": "possible_mobile_numeric",
                        "reason": f"reviewed in contract {cl.contract}: a numeric id or price, not a mobile number",
                    }
                )
        pr["pii_columns"] = [col["name"] for col in pr["columns"] if col["pii"]]
        out.append(
            {
                "table": name,
                "file": rel,
                "bytes": p.stat().st_size,
                **pr,
                "pii_cleared": cleared,
                "classified_as": cl.contract,
                "score": cl.score,
                "basis": cl.basis,
                "reason": cl.reason,
            }
        )
    return out
