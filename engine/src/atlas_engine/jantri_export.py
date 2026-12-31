"""Daily Jantri rate export: names, per-value statuses (ok, no_data, not_applicable), page hash, inferred unit."""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

ARTICLES = {"74-5": "20(a) Conveyance - Immovable Property"}
UNIT = "inr_per_sqm_inferred"  # the page does not label a unit; the calculator area field is Sq.Mt
COLUMNS = (
    "village_node_id", "district_code", "district_name", "taluka_code", "taluka_name", "village_code", "village_name",
    "survey_code", "survey_count", "type_code", "type_text", "landtype_code", "landtype_text", "article_code",
    "article_text", "j1", "j1_status", "j2", "j2_status", "c1", "c1_status", "unit", "fetched_at", "page_sha256",
    "lineage_status",
)  # fmt: skip


def _rate_status(value: str) -> str:
    """ok, source_zero (the site shows 0, e.g. its 0/Others entries) or no_data (nothing shown)."""
    text = value.strip()
    if not text:
        return "no_data"
    return "source_zero" if text == "0" else "ok"


def value_statuses(
    status: str, landtype_text: str, j1: str, j2: str, c1: str
) -> tuple[str, str, str]:
    if status == "no_data":  # the site's "Please Select Other Field" alert
        return "no_data", "no_data", "no_data"
    is_plot = "plot" in landtype_text.casefold()
    return _rate_status(j1), _rate_status(j2), "not_applicable" if is_plot else _rate_status(c1)


def lineage_status(page_sha256: str | None) -> str:
    return "complete" if page_sha256 and len(page_sha256) == 64 else "lineage_incomplete"


_QUERY = """
    SELECT r.node_id, r.type_code, r.type_text, r.landtype_code, r.landtype_text, r.survey_code, r.survey_count,
           r.j1, r.j2, r.c1, r.article_code, r.observed_at, r.status, coalesce(r.page_sha256, ''),
           v.name, coalesce(t.name, ''), coalesce(d.name, '')
    FROM jantri_rate r
    JOIN jantri_node v ON v.node_id = r.node_id
    LEFT JOIN jantri_node t ON t.node_id = 't:' || split_part(r.node_id, ':', 2) || ':' || split_part(r.node_id, ':', 3)
    LEFT JOIN jantri_node d ON d.node_id = 'd:' || split_part(r.node_id, ':', 2)
    WHERE (r.observed_at AT TIME ZONE 'UTC')::date = %s
    ORDER BY r.node_id, r.type_code, r.landtype_code, r.survey_code
"""


def _write(records: list, out: Path) -> None:
    with open(out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(COLUMNS)
        for rec in records:
            (
                node,
                type_code,
                type_text,
                land_code,
                land_text,
                survey,
                count,
                j1,
                j2,
                c1,
                article,
                seen,
                status,
                sha,
                vname,
                tname,
                dname,
            ) = rec
            _, district, taluka, village = node.split(":")
            s1, s2, s3 = value_statuses(status, land_text, j1, j2, c1)
            writer.writerow(
                [node, district, dname, taluka, tname, village, vname, survey, count, type_code, type_text, land_code,
                 land_text, article, ARTICLES.get(article, article), j1, s1, j2, s2, c1, s3, UNIT, seen.isoformat(), sha, lineage_status(sha)]
            )  # fmt: skip


async def export_rates_csv(pool, day: date, out: Path) -> int:
    async with pool.connection() as conn:
        cur = await conn.execute(_QUERY, (day,))
        records = await cur.fetchall()
    _write(records, out)
    return len(records)
