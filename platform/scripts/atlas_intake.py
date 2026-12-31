#!/usr/bin/env python3
"""Atlas data intake CLI (docs/platform/INTAKE_PLATFORM_20261128.md).

  atlas_intake.py profile <drop-dir> [--json out.json]     offline: what is in this drop, how it classifies, what is private
  atlas_intake.py stage <drop-dir> --drop-id ID --schema S  load every table into an isolated staging schema (TEXT columns) with receipts
  atlas_intake.py status                                     recent drops and receipts

`stage` writes ONLY new objects: schema `intake` (control tables) and the staging schema; it never touches a production table.
"""

import argparse
import json
import sys
from pathlib import Path

from atlas_platform.intake.drop import profile_drop
from atlas_platform.intake.macro import merge_macro
from atlas_platform.intake.market_rates import merge_market_rates
from atlas_platform.intake.merge import PsqlConn, merge_city_listings
from atlas_platform.intake.merge_context import merge_context
from atlas_platform.intake.merge_delhi_civic import merge_delhi_civic
from atlas_platform.intake.merge_gujarat import merge_gujarat_listings
from atlas_platform.intake.merge_gujrera_pipeline import merge_gujrera_pipeline
from atlas_platform.intake.merge_jantri import merge_jantri
from atlas_platform.intake.merge_listing_detail import merge_listing_detail
from atlas_platform.intake.report import collect, format_report, write_receipt
from atlas_platform.intake.stage import DockerPsql, lit, relabel_drop, stage_drop


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "--local-container",
        help="rehearse against a local docker postgres (throwaway) instead of the production database",
    )
    ap.add_argument("--db", default="atlas")
    ap.add_argument("--user", default="atlas")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("profile")
    p1.add_argument("drop")
    p1.add_argument("--json")
    p2 = sub.add_parser("stage")
    p2.add_argument("drop")
    p2.add_argument("--drop-id", required=True)
    p2.add_argument("--schema", required=True)
    p2.add_argument("--source", default="macpc")
    p2.add_argument("--label", default="")
    p2.add_argument("--replace", action="store_true")
    p2.add_argument("--skip-pii-tables", action="store_true")
    p3 = sub.add_parser("relabel")
    p3.add_argument("drop")
    p3.add_argument("--drop-id", required=True)
    p3.add_argument(
        "--only",
        default="",
        help="comma-separated table names: profile and relabel just these (a one-table contract correction)",
    )
    p4 = sub.add_parser(
        "merge",
        help="publish a staged city-listings drop (gated on its receipt; one transaction; idempotent)",
    )
    p4.add_argument("--drop-id", required=True)
    p4.add_argument(
        "--dataset",
        choices=["city", "gujarat", "gujrera-pipeline", "jantri", "context", "market-rates", "macro", "delhi-civic", "listing-detail"],
        default="city",
        help="city = five-city drop; gujarat = v6 listings_*_latest",
    )
    p5 = sub.add_parser(
        "report",
        help="what is staged and published, how fresh, how much was usable (read-only; --write saves the dated receipt)",
    )
    p5.add_argument("--write", metavar="DIR")
    p6 = sub.add_parser("gaps", help="audit places visitors searched (or --place NAME): data we hold with no frontend block; writes the todo note; --heal re-runs the context merge")
    p6.add_argument("--place", default="")
    p6.add_argument("--days", type=int, default=30)
    p6.add_argument("--write", metavar="FILE", default="")
    p6.add_argument("--heal", action="store_true")
    sub.add_parser("coverage", help="every staged table must have a disposition in intake/coverage.py; exits 1 for any that has none")
    sub.add_parser("init")
    sub.add_parser("status")
    a = ap.parse_args()
    db = (
        DockerPsql(host=None, container=a.local_container, db=a.db, user=a.user)
        if a.local_container
        else DockerPsql()
    )
    if a.cmd == "profile":
        prof = profile_drop(Path(a.drop))
        for t in prof:
            flag = ("PII:" + ",".join(t["pii_columns"])) if t["pii_columns"] else ""
            print(
                f"{t['table'][:58]:58} {t['rows']:>8} rows  {len(t['columns']):>3} cols  {t['classified_as']!s:22} {t['score']:.2f}  keys={t['key_candidates'][:2]} {flag}"
            )
        print(
            f"{len(prof)} tables, {sum(t['rows'] for t in prof)} rows, unclassified {sum(1 for t in prof if not t['classified_as'])}, shape-validated {sum(1 for t in prof if t['basis'] == 'shape')}, family-routed only {sum(1 for t in prof if t['basis'] == 'family')}, with PII flags {sum(1 for t in prof if t['pii_columns'])}"
        )
        if a.json:
            Path(a.json).write_text(json.dumps(prof, indent=1))
    if a.cmd == "init":
        sql = (Path(__file__).resolve().parents[1] / "migrations" / "0055_intake.sql").read_text()
        db.run(sql)
        print("intake control schema ready (idempotent)")
    if a.cmd == "stage":
        drop = Path(a.drop)
        prof = profile_drop(drop)
        res = stage_drop(
            db,
            drop,
            prof,
            a.drop_id,
            a.schema,
            a.source,
            a.label,
            replace=a.replace,
            skip_pii=a.skip_pii_tables,
        )
        print(
            f"staged {a.drop_id} into {a.schema}: ok {res['ok']}, problems {res['bad']}, skipped {res['skipped']}"
        )
        return (
            1 if res["bad"] or res["skipped"] else 0
        )  # incomplete (failed OR skipped tables): never report success
    if a.cmd == "relabel":
        prof = profile_drop(Path(a.drop), only={t for t in a.only.split(",") if t} or None)
        n = relabel_drop(db, Path(a.drop), prof, a.drop_id)
        print(f"relabelled {n} receipts of {a.drop_id} (no data reloaded)")
    if a.cmd == "merge":
        row = db.run(f"SELECT staging_schema FROM intake.drop WHERE id = {lit(a.drop_id)}").strip()
        if not row:
            raise SystemExit(f"no recorded drop {a.drop_id}")
        merge = {
            "gujarat": merge_gujarat_listings,
            "gujrera-pipeline": merge_gujrera_pipeline,
            "jantri": merge_jantri,
            "context": merge_context,
            "market-rates": merge_market_rates,
            "macro": merge_macro,
            "delhi-civic": merge_delhi_civic,
            "listing-detail": merge_listing_detail,
        }.get(a.dataset, merge_city_listings)
        n = merge(PsqlConn(db), row, a.drop_id)
        print(f"merged {a.drop_id} ({a.dataset}): {n} summary rows")
    if a.cmd == "coverage":
        from atlas_platform.intake.coverage import summary, uncovered

        names = [r.split("|")[0].strip() for r in db.run("SELECT DISTINCT staging_table FROM intake.receipt WHERE staging_table IS NOT NULL").splitlines() if r.strip()]
        for k, v in summary(names).items():
            print(f"{k}: {len(v)}")
        lost = uncovered(names)
        if lost:
            print("NO DISPOSITION (map these in intake/coverage.py):\n  " + "\n  ".join(lost))
        return 1 if lost else 0
    if a.cmd == "gaps":
        from atlas_platform.intake.data_gaps import (
            audit_place,
            context_drop,
            known_places,
            mention_counts,
            render_todo,
            resolve,
            searched_places,
            unread_tables,
        )

        conn = PsqlConn(db)
        places = known_places(conn)
        want = {resolve(places, a.place): 0} if a.place else searched_places(conn, places, a.days)
        want.pop(None, None)
        drop = context_drop(conn)
        unread = unread_tables(conn)
        m = mention_counts(conn, list(want), unread)
        gaps = [audit_place(conn, p, m[p]) for p in want]
        if a.heal and drop and any(g.missing for g in gaps):
            n = merge_context(conn, drop[1], drop[0])
            print(f"healed: re-ran the context merge for {drop[0]}: {n} facts")
            gaps = [audit_place(conn, p, m[p]) for p in want]
        text = render_todo(gaps, {p.label: c for p, c in want.items()})
        if a.write:
            Path(a.write).write_text(text)
            print(f"wrote {a.write}: {len(gaps)} places, {len(unread)} unread staged tables")
        else:
            print(text)
    if a.cmd == "report":
        from datetime import date

        text = format_report(*collect(db), date.today())
        print(text, end="")
        if a.write:
            print(f"receipt: {write_receipt(a.write, text)}")
    if a.cmd == "status":
        print(
            db.run(
                "SELECT d.id, d.status, d.staging_schema, count(r.*) AS tables, sum(r.rows_loaded) AS rows FROM intake.drop d LEFT JOIN intake.receipt r ON r.drop_id = d.id GROUP BY d.id ORDER BY d.received_at"
            )
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
