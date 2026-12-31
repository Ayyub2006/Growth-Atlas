"""Dataset contracts (platform/intake/contracts/*.yaml): how to recognise a table, its key, typing, privacy drops and what the site may read."""

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

CONTRACTS_DIR = Path(__file__).resolve().parents[3] / "intake" / "contracts"
THRESHOLD = 0.6


@dataclass
class Contract:
    id: str
    title: str
    match_table: str
    require: list[str]
    key: list[str]
    mode: str  # replace (full snapshot) | upsert (delta by key)
    columns: dict[str, str] = field(
        default_factory=dict
    )  # explicit cast rules; everything else follows the profile
    drop: list[str] = field(default_factory=list)  # privacy: never copied past staging
    match_path: str = ""  # optional regex on the file's relative path (reference/...): a contract may match by name, by path or both
    pii_reviewed: list[str] = field(
        default_factory=list
    )  # columns a reviewer inspected and cleared of private data (advisory flags only)
    link_by: str = "none"  # reg_no | locality_text | district | none
    publish: dict = field(default_factory=dict)  # view, grain, geo, caveats


@dataclass
class Classification:
    contract: str | None
    score: float
    reason: str
    basis: str = "none"  # "shape" = required columns / known columns were checked | "family" = routed by file name or path ONLY (not validated)


def load_contracts(directory: Path | str = CONTRACTS_DIR) -> list[Contract]:
    out = []
    for p in sorted(Path(directory).glob("*.yaml")):
        d = yaml.safe_load(p.read_text(encoding="utf-8"))
        m = d.get("match", {})
        out.append(
            Contract(
                id=d["id"],
                title=d.get("title", d["id"]),
                match_table=m.get("table", ""),
                match_path=m.get("path", ""),
                require=list(m.get("require", [])),
                key=list(d.get("key", [])),
                mode=d.get("mode", "replace"),
                columns=dict(d.get("columns", {})),
                drop=list(d.get("drop", [])),
                pii_reviewed=list(d.get("pii_reviewed", [])),
                link_by=(d.get("link") or {}).get("by", "none"),
                publish=dict(d.get("publish", {})),
            )
        )
    return out


def classify(
    table: str, columns: list[str], contracts: list[Contract], path: str = ""
) -> Classification:
    """Score every contract: its table-name OR path pattern must match AND every required column must exist, else it is not that dataset.
    The score rises with the share of the contract's known columns present, so a drifted or look-alike table scores lower."""
    best = Classification(
        None, 0.0, "no contract matches this table name, path and required columns"
    )
    have = set(columns)
    for c in contracts:
        hit_name = bool(c.match_table) and re.search(c.match_table, table)
        hit_path = bool(c.match_path) and re.search(c.match_path, path)
        if not (hit_name or hit_path) or not set(c.require) <= have:
            continue
        known = set(c.require) | set(c.columns)
        how = f"name /{c.match_table}/" if hit_name else f"path /{c.match_path}/"
        if not known:
            # nothing to check the shape against: this is a ROUTING match (family), scored at the threshold, never as validated
            cand = Classification(
                c.id,
                THRESHOLD,
                f"{how} matches; routing only, the shape is NOT validated (add required/known columns to the contract)",
                "family",
            )
        else:
            score = 0.6 + 0.4 * (len(known & have) / len(known))
            cand = Classification(
                c.id,
                round(score, 3),
                f"{how} matches, required columns present, {len(known & have)}/{len(known)} known columns",
                "shape",
            )
        if cand.score > best.score or (
            cand.score == best.score and cand.basis == "shape" and best.basis != "shape"
        ):
            best = cand
    return best if best.score >= THRESHOLD else Classification(None, best.score, best.reason)
