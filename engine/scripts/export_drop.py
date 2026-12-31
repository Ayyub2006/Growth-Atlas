"""Data drop for the Atlas platform: every collected table with every column, plus MANIFEST.json.

  export_drop.py <out_dir> <day> [--delta] [--best-parse]
      full drop, or only rows newer than what was already delivered (delivery ledger); --best-parse keeps, per page snapshot,
      only the newest adapter version's parse of each listing (so every row carries the current columns)
  export_drop.py --mark <drop_dir> <drop_name> record a delivered drop in the ledger (run it after the upload succeeds)

Reads DATABASE_URL. Contacts, sellers and brokers are never stored, so there is no contacts file.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import psycopg

from atlas_engine.delivery import assert_projection_current, last_watermark, mark_drop
from atlas_engine.listing_export import (
    city_from_url,
    listing_id,
    listing_segment,
    locality_from_title,
    property_type,
    slug_area,
)
from atlas_engine.redact import redact_csv

LISTING_SOURCES = {
    # source_id: (site, url_pattern, listing type, known problems)
    "magicbricks": (
        "magicbricks.com",
        "/flats-in-<city>-for-sale-pppfs, /independent-house-for-sale-in-<city>-pppfs, /residential-plots-land-for-sale-in-<city>-pppfs (+ /page-N)",
        "sale",
        "area_card is the card's area (carpet when the card shows one, else super built-up: see area_card_basis); area_slug is the area in the link slug and is the SUPER BUILT-UP area (it equals the card exactly on every card that shows super area, 4,466 of 4,466, and is about 1.44x the carpet area otherwise).",
    ),
    "magicbricks_rent": (
        "magicbricks.com",
        "/flats-for-rent-in-<city>-pppfr, /independent-house-for-rent-in-<city>-pppfr, /office-space-for-rent-in-<city>-pppfr (+ /page-N)",
        "rent",
        "price_inr is the MONTHLY rent in rupees; 'Call for Price' listings have no price. Area columns as for magicbricks sale.",
    ),
    "magicbricks_commercial": (
        "magicbricks.com",
        "/commercial-land-for-sale-in-<city>-pppfs, /warehouse-godown-for-sale-in-<city>-pppfs, /office-space-for-sale-in-<city>-pppfs (+ /page-N)",
        "commercial_sale",
        "price_inr is a TOTAL sale price; no rent rows (every page is a for-sale page). Mixed commercial types: compare only within property_type.",
    ),
    "squareyards": (
        "squareyards.com",
        "/sale/property-for-sale-in-<city or locality-city> (+ ?page=N)",
        "sale",
        "About 43% priced (resale cards usually state no price); project cards (raw._source = project_unit) give developer-quoted per-unit prices. Area unit: for records parsed before adapter v3 the 'sqft' label was assumed; the true unit is area_slug_unit (sq-yd, sq-m or sq-ft) and area_slug_sqft is the converted value.",
    ),
    "squareyards_rent": (
        "squareyards.com",
        "/rent/property-for-rent-in-<city or locality-city> (+ ?page=N)",
        "rent",
        "price_inr is the MONTHLY rent in rupees (card price by property id; 'L' = lakh). Rows with no stated rent have no price.",
    ),
    "squareyards_projects": (
        "squareyards.com",
        "/new-projects-in-<city> and project tiles (+ ?page=N)",
        "sale_projects",
        "Developer-quoted launch prices (measure_type context): never blend into asking-price series. 'Price on request' tiles keep the text in price and have no price_inr.",
    ),
    "houssed": (
        "houssed.com",
        "/<city>/sale/flats (+ ?page=N), cities: Ahmedabad, Gandhinagar, Surat, Vadodara, Rajkot",
        "sale",
        "New-project cards with developer-quoted price ranges (measure_type context): never blend into asking-price series.",
    ),
    "proptiger": (
        "proptiger.com",
        "/<city>-real-estate (project cards)",
        "sale_projects",
        "Project-level developer-quoted starting prices: one row per project, no area.",
    ),
    "indiaproperty": (
        "indiaproperty.com",
        "/<city>-(apartments-flats|independent-villas|plots-land)-sale (+ -page-N); rendered in headless Chromium",
        "sale",
        "Small inventory (about 150 Gujarat listings in total); seller names removed from the link, only the listing id is kept.",
    ),
}
BOTH = {"email", "phone"}
REFERENCE_REDACTIONS = {  # "<source>/<table name prefix>": {column: kinds to mask}; only tables whose text holds contact details
    "garvi/sro_office_village_map": {"sro_address_en": BOTH, "sro_address_gu": BOTH},  # government office addresses carry mobile numbers and mailboxes
    "nhb/residex_rfp_unsold_properties": {"text": BOTH}, "credai/developer_sentiment_survey_2026_text": {"text": BOTH},
    "knightfrank/india_office_residential_h1_2026_full_text": {"text": {"email"}}, "mospi/cpi_press_release": {"text": {"email"}},
    "nhb_tp/report_text_by_page": {"text": {"email"}}, "cag/gujarat_stamp_duty_audit_chapter": {"text": {"email"}},
}  # fmt: skip
CONTEXT_SOURCES = {
    "auda": (
        "auda.org.in",
        "homepage and notice PDFs under /uploads/Assets",
        "AUDA notices (government context)",
        "Gujarati PDFs often extract as garbled text; scheme numbers come from the file name when the text is unusable.",
    ),
    "adanirealty": (
        "adanirealty.com",
        "/residential-projects/<city>/<project>, /commercial-projects/<city>/<project>",
        "Adani Realty project pages (developer-quoted)",
        "Only Gujarat projects; price is 'starting from' when present.",
    ),
    "deshgujarat_rss": (
        "deshgujarat.com",
        "/feed/ (RSS)",
        "DeshGujarat news items (context)",
        "Titles and links only, realty keywords.",
    ),
}


def _meta(**kwargs) -> dict:
    return kwargs


FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
DERIVED = ["city", "property_type", "listing_type", "segment", "locality", "listing_id_native", "listing_id",
           "area_card_sqft", "area_card_basis", "area_slug_value", "area_slug_unit", "area_slug_sqft", "area_slug_basis"]  # fmt: skip


def cell(value):
    """CSV cell: JSON for structures, ISO dates, plain decimals; text a spreadsheet would run as a formula gets a leading quote."""
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, default=str)
    elif isinstance(value, (datetime, date)):
        return value.isoformat()
    elif isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def infer_type(values: list) -> str:
    seen = {type(v).__name__ for v in values if v not in (None, "")}
    if not seen:
        return "empty"
    for names, label in (
        ({"int"}, "integer"),
        ({"int", "float", "Decimal"}, "number"),
        ({"bool"}, "boolean"),
        ({"datetime"}, "timestamp"),
        ({"date"}, "date"),
        ({"dict", "list"}, "json"),
    ):
        if seen <= names:
            return label
    return "text"


def write_csv(path: Path, columns: list[str], rows: list[list]) -> dict:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(columns)
        for row in rows:
            writer.writerow([cell(v) for v in row])
    profile = []
    for index, name in enumerate(columns):
        column = [r[index] for r in rows]
        example = next((cell(v) for v in column if v not in (None, "")), None)
        nulls = sum(1 for v in column if v in (None, ""))
        profile.append(
            {
                "name": name,
                "type": infer_type(column),
                "example": str(example)[:80] if example is not None else None,
                "null_rate": round(nulls / len(rows), 4) if rows else None,
            }
        )
    return {
        "name": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "bytes": path.stat().st_size,
        "rows": len(rows),
        "columns": profile,
    }


class Drop:
    def __init__(self, conn, out: Path, day: str, delta: bool, best_parse: bool = False):
        self.conn, self.out, self.day, self.delta, self.best_parse = (
            conn,
            out,
            day,
            delta,
            best_parse,
        )
        self.files: list[dict] = []
        self.skipped: list[str] = []
        self.git = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=False
        ).stdout.strip()

    def query(self, sql, params=()):
        cur = self.conn.execute(sql, params)
        return [d.name for d in cur.description], cur.fetchall()

    def since(self, dataset: str) -> str | None:
        return last_watermark(self.conn, dataset) if self.delta else None

    def add(self, entry: dict | None, **meta) -> None:
        if entry is not None:
            entry.update(meta)
            self.files.append(entry)

    def csv(self, name: str, columns, rows, dataset: str) -> dict | None:
        if self.delta and not rows:
            self.skipped.append(f"{dataset}: nothing new since the last delivery")
            return None
        return write_csv(self.out / name, list(columns), rows)

    def listing_rows(self, source: str, view: str, watermark: str | None):
        extra = " AND id > %s" if watermark else ""
        params = (source, int(watermark)) if watermark else (source,)
        if view == "listing_observation":
            key = "md5(coalesce(lo.raw ->> 'link', '') || '|' || coalesce(lo.title, ''))"
            keep = f"WHERE rn = 1{extra}" if self.best_parse else f"WHERE true{extra}"
            sql = (
                "SELECT * FROM (SELECT lo.*, r.adapter_version, "
                f"row_number() OVER (PARTITION BY lo.source_id, lo.snapshot_sha256, {key} ORDER BY r.adapter_version DESC, lo.id DESC) AS rn "
                "FROM listing_observation lo JOIN record r ON r.id = lo.record_id WHERE lo.source_id = %s) numbered "
                f"{keep} ORDER BY id"
            )
            cols, rows = self.query(sql, params)
            drop = cols.index("rn")
            cols = [c for i, c in enumerate(cols) if i != drop]
            rows = [[v for i, v in enumerate(r) if i != drop] for r in rows]
        else:
            cols, rows = self.query(
                f"SELECT * FROM {view} WHERE source_id = %s{extra} ORDER BY id", params
            )
        at = {name: cols.index(name) for name in ("url", "title", "raw", "area_sqft", "area_kind")}
        out = []
        for row in rows:
            raw = row[at["raw"]] or {}
            link = raw.get("link")
            kind = property_type(row[at["title"]])
            listing, segment = listing_segment(source, kind)
            native, readable = listing_id(source, link)
            value, unit, sqft = slug_area(link)
            slug_basis = "super_built_up" if source.startswith("magicbricks") and value else None
            out.append([*row, city_from_url(row[at["url"]]), kind, "commercial_sale" if source.endswith("_commercial") else listing, segment,
                        raw.get("locality") or locality_from_title(row[at["title"]]), native, readable,
                        row[at["area_sqft"]], row[at["area_kind"]], value, unit, sqft, slug_basis])  # fmt: skip
        return [*cols, *DERIVED], out

    def listings(self) -> None:
        for source, (site, pattern, listing_type, problems) in LISTING_SOURCES.items():
            dataset = f"listings:{source}"
            watermark = self.since(dataset)
            first, last = self.conn.execute(
                "SELECT min(observed_at), max(observed_at) FROM listing_observation WHERE source_id = %s",
                (source,),
            ).fetchone()
            label = "" if listing_type.split("_")[0] in source else f"_{listing_type}"
            for variant, view in (
                ("latest", "listing_latest"),
                ("observations", "listing_observation"),
            ):
                cols, rows = self.listing_rows(source, view, watermark)
                entry = self.csv(
                    f"listings_{source}{label}_gujarat_{variant}_{self.day}.csv",
                    cols,
                    rows,
                    dataset,
                )
                self.add(
                    entry, source_site=site, url_pattern=pattern, collection_started_utc=first.isoformat(), collection_finished_utc=last.isoformat(),
                    scraper_version=f"atlas-engine {self.git}; adapters html_listing v3 / squareyards_ld v3; projector v3", known_parse_problems=problems,
                    row_grain="one row per listing observation" if variant == "observations" else "one row per listing (its latest observation)",
                    key_column="id (observation id); listing_id_native identifies the listing on the site; listing_key is NOT unique per listing",
                    personal_data_columns=[], personal_data_note="No contact, seller or broker fields are stored.",
                    notes="url and title are for internal dedupe and lineage only (not for public display). Rows are only ever added: observations are never overwritten.",
                    delivery=f"incremental: rows with id > {watermark}" if watermark else "full",
                )  # fmt: skip

    def places(self) -> None:
        """The place layer is rebuilt as a whole by build_places.py, so it is always delivered in full (no watermark)."""
        span = self.conn.execute(
            "SELECT min(resolved_at), max(resolved_at) FROM listing_place"
        ).fetchone()
        meta = _meta(source_site="derived", url_pattern="n/a (derived from collected listings and reference data)", collection_started_utc=span[0].isoformat() if span[0] else None,
                     collection_finished_utc=span[1].isoformat() if span[1] else None, scraper_version=f"atlas-engine {self.git}; places pipeline v1",
                     personal_data_columns=[], personal_data_note="none (place names and listing keys)", delivery="full (rebuilt each time)")  # fmt: skip
        for name, sql, grain, notes in (
            (
                "place",
                "SELECT * FROM place ORDER BY id",
                "one row per place (state, district, city, area)",
                "id is a readable path (gj/gandhinagar/gift-city); parent_id is the real administrative parent.",
            ),
            (
                "place_alias",
                "SELECT * FROM place_alias ORDER BY place_id, alias",
                "one row per spelling of a place",
                "alias is folded text; scope_id restricts an alias to one parent place ('' = anywhere).",
            ),
            (
                "place_link",
                "SELECT * FROM place_link ORDER BY place_id, related_id",
                "one row per place relation",
                "listed_under: sources may file the place under the related place (GIFT City under Ahmedabad or Gandhinagar).",
            ),
            (
                "listing_place",
                "SELECT * FROM listing_place ORDER BY source_id, listing_key, role",
                "one row per listing x place x role",
                "role canonical = where the listing is; ancestor = its containing places; claimed = the city the site filed it under. Join on (source_id, listing_key).",
            ),
            (
                "place_unresolved",
                "SELECT * FROM place_unresolved ORDER BY n DESC",
                "one row per unmatched locality text",
                "Review queue: raw text that matched no place.",
            ),
        ):
            cols, rows = self.query(sql)
            self.add(
                self.csv(f"places_{name}_gujarat_{self.day}.csv", cols, rows, f"places:{name}"),
                **meta,
                row_grain=grain,
                key_column="see notes",
                known_parse_problems="",
                notes=notes,
            )

    def gujrera(self) -> None:
        done = self.conn.execute(
            "SELECT count(*) FROM queue WHERE source_id = 'gujrera' AND state = 'done'"
        ).fetchone()[0]
        projected = self.conn.execute("SELECT count(*) FROM project").fetchone()[0]
        assert_projection_current(done, projected)
        watermark = self.since("gujrera_projects")
        extra = " WHERE projected_at > %s" if watermark else ""
        cols, rows = self.query(
            f"SELECT * FROM project{extra} ORDER BY prj_reg_id", (watermark,) if watermark else ()
        )
        first, last = self.conn.execute(
            "SELECT min(observed_at), max(observed_at) FROM project"
        ).fetchone()
        meta = _meta(source_site="gujrera.gujarat.gov.in", url_pattern="/project_reg/public/getproject-details/<prj_reg_id>", collection_started_utc=first.isoformat(), collection_finished_utc=last.isoformat(),
                    scraper_version=f"atlas-engine {self.git}; gujrera_json adapter; project parser v1")  # fmt: skip
        self.add(
            self.csv(f"gujrera_projects_gujarat_{self.day}.csv", cols, rows, "gujrera_projects"), **meta,
            known_parse_problems="3,856+ of 17,129 registered projects collected so far (crawl continues daily). Land and carpet areas are square metres inferred from the source (flag area:unit_inferred). NO latitude/longitude: neither the GujRERA search CSV nor the project detail JSON carries coordinates (an earlier manifest note about joined coordinates was wrong).",
            row_grain="one row per project", key_column="prj_reg_id", personal_data_columns=[],
            personal_data_note="Promoter, architect, engineer, contractor and agent lists, contacts, PAN and Aadhaar-style ids are never stored; free text is redacted.",
        )  # fmt: skip
        units = []
        for row in rows:
            data = dict(zip(cols, row, strict=True))
            for u in data["units"] or []:
                units.append([data["prj_reg_id"], u.get("raw"), u.get("class"), u.get("label"), u.get("bhk"), u.get("count"), u.get("booked"), u.get("completed"), u.get("carpet_area"), u.get("area_unit_src"), u.get("area_basis")])  # fmt: skip
        self.add(
            self.csv(f"gujrera_units_gujarat_{self.day}.csv", ["prj_reg_id", "inventory_raw", "unit_class", "label", "bhk", "units_total", "units_booked", "units_completed", "carpet_area", "area_unit_src", "area_basis"], units, "gujrera_units"), **meta,
            known_parse_problems="Carpet area unit (square metres) is inferred, not labelled by the source.", row_grain="one row per project unit type (inventory line)",
            key_column="(prj_reg_id, inventory_raw)", personal_data_columns=[], personal_data_note="none",
        )  # fmt: skip

    def jantri(self) -> None:
        span = self.conn.execute(
            "SELECT min(observed_at), max(observed_at) FROM jantri_rate"
        ).fetchone()
        meta = _meta(source_site="garvi.gujarat.gov.in", url_pattern="FrmStampDutyCalculation_New.aspx (ASP.NET calculator postbacks)", collection_started_utc=span[0].isoformat(), collection_finished_utc=span[1].isoformat(),
                    scraper_version=f"atlas-engine {self.git}; jantri client with adaptive pacing", personal_data_columns=[], personal_data_note="none (statutory rates)")  # fmt: skip
        watermark = self.since("jantri_rates")
        extra = " AND r.observed_at > %s" if watermark else ""
        cols, rows = self.query(
            "SELECT r.*, v.name AS village_name, t.name AS taluka_name, d.name AS district_name FROM jantri_rate r JOIN jantri_node v ON v.node_id = r.node_id "
            "LEFT JOIN jantri_node t ON t.node_id = 't:' || split_part(r.node_id, ':', 2) || ':' || split_part(r.node_id, ':', 3) "
            f"LEFT JOIN jantri_node d ON d.node_id = 'd:' || split_part(r.node_id, ':', 2) WHERE true{extra} ORDER BY r.node_id, r.type_code, r.landtype_code, r.survey_code",
            (watermark,) if watermark else (),
        )
        self.add(
            self.csv(f"jantri_rates_gujarat_{self.day}.csv", cols, rows, "jantri_rates"), **meta,
            known_parse_problems="Only part of the 22,565 villages collected so far. Rate unit not labelled by the site (inferred square metres). status ok = values read; no_data = the calculator returned its 'Please Select Other Field' alert; j1/j2/c1 are the three rates the calculator shows.",
            row_grain="one row per village x property type x land type x survey", key_column="(node_id, type_code, landtype_code, survey_code)",
        )  # fmt: skip
        watermark = self.since("jantri_catalogue")
        extra = " WHERE fetched_at > %s" if watermark else ""
        cols, rows = self.query(
            f"SELECT node_id, level, parent_id, code, name, rates_status, status, fetched_at FROM jantri_node{extra} ORDER BY node_id",
            (watermark,) if watermark else (),
        )
        self.add(
            self.csv(f"jantri_catalogue_gujarat_{self.day}.csv", cols, rows, "jantri_catalogue"), **meta,
            known_parse_problems="Village names include town-planning-scheme suffixes (e.g. 'SOLA - DRAFT SUBMITTED T.P.S. NO.-29').", row_grain="one row per district, taluka or village node", key_column="node_id",
        )  # fmt: skip

    def context(self) -> None:
        for source, (site, pattern, label, problems) in CONTEXT_SOURCES.items():
            watermark = self.since(f"context:{source}")
            extra = " AND observed_at > %s" if watermark else ""
            rows = self.conn.execute(
                f"SELECT url, observed_at, snapshot_sha256, fields FROM record WHERE source_id = %s{extra} ORDER BY id",
                (source, *((watermark,) if watermark else ())),
            ).fetchall()
            keys = sorted({k for r in rows for k in r[3]})
            data = [[r[0], r[1], r[2], *[r[3].get(k) for k in keys]] for r in rows]
            entry = self.csv(
                f"context_{source}_gujarat_{self.day}.csv",
                ["page_url", "observed_at", "snapshot_sha256", *keys],
                data,
                f"context:{source}",
            )
            if entry is not None:
                entry.update(
                    collection_started_utc=min(r[1] for r in rows).isoformat(),
                    collection_finished_utc=max(r[1] for r in rows).isoformat(),
                )
            self.add(entry, source_site=site, url_pattern=pattern, scraper_version=f"atlas-engine {self.git}", known_parse_problems=problems, row_grain=f"one row per {label.lower()} item", key_column="(page_url, snapshot_sha256)",
                     personal_data_columns=[], personal_data_note="none stored", notes="context only; never enters price blends")  # fmt: skip

    def reference(self) -> None:
        """Reference tables extracted from public documents (engine/extracts), each with the provenance from its .meta.json."""
        root = Path(__file__).resolve().parent.parent / "extracts"
        for path in sorted(root.glob("*/*")):
            if path.suffix not in (".csv", ".geojson"):
                continue
            meta_path = path.with_name(path.stem + ".meta.json")
            meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
            target = self.out / "reference" / path.parent.name / path.name
            target.parent.mkdir(parents=True, exist_ok=True)
            rules = next(
                (
                    r
                    for key, r in REFERENCE_REDACTIONS.items()
                    if f"{path.parent.name}/{path.stem}".startswith(key)
                ),
                None,
            )
            # contacts in public-document text are masked in the drop, only in the configured columns
            removed = redact_csv(path, target, rules) if rules and path.suffix == ".csv" else {}
            if not removed:
                target.write_bytes(path.read_bytes())
            if removed:
                meta = {
                    **meta,
                    "contacts_removed_in_drop": removed,
                    "drop_note": "phone numbers and e-mail addresses found in this table's text were replaced by [REDACTED:kind] in the drop; the sha256 of the source CSV on the engine host differs",
                }
            if meta_path.exists():
                target.with_name(meta_path.name).write_text(
                    json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
                ) if removed else target.with_name(meta_path.name).write_bytes(
                    meta_path.read_bytes()
                )
            self.files.append({"name": str(target.relative_to(self.out)), "rows": None, "bytes": target.stat().st_size, "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                               "dataset": f"reference:{path.parent.name}", "provenance": meta, "personal_data_columns": [], "notes": "reference data from a public document; never enters price blends"})  # fmt: skip

    def manifest(self) -> None:
        manifest = {
            "generated_utc": datetime.now(UTC).isoformat(), "timestamps_are": "UTC", "day": self.day, "mode": "delta (only rows newer than the last delivery)" if self.delta else "full",
            "engine_git_sha": self.git, "states_cities": "Gujarat only: Ahmedabad, Surat, Vadodara, Rajkot, Gandhinagar and about 25 smaller cities/towns (city = rightmost Gujarat city in the page URL)",
            "contacts_file": "none: contact, seller and broker fields are never stored (dropped at parse time)",
            "raw_html_snapshots": "NOT included: raw pages contain seller names and phone prompts; the parsed raw card fields are in the `raw` column and the context files",
            "skipped": self.skipped, "files": self.files,
        }  # fmt: skip
        (self.out / "MANIFEST.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
        )


def main() -> None:
    args = sys.argv[1:]
    conn = psycopg.connect(os.environ["DATABASE_URL"])
    if args and args[0] == "--mark":
        for dataset, watermark, rows in mark_drop(conn, Path(args[1]), args[2]):
            print(f"marked {dataset} watermark={watermark} rows={rows}")
        return
    out, day = Path(args[0]), args[1]
    out.mkdir(parents=True, exist_ok=True)
    drop = Drop(conn, out, day, "--delta" in args, "--best-parse" in args)
    drop.gujrera()  # first: its staleness guard must run before the slow listing export, while the crawl keeps fetching
    drop.listings()
    drop.places()
    drop.jantri()
    drop.context()
    drop.reference()
    drop.manifest()
    print(
        json.dumps(
            {
                "files": len(drop.files),
                "rows": {f["name"]: f["rows"] for f in drop.files},
                "skipped": drop.skipped,
            },
            indent=1,
        )
    )


if __name__ == "__main__":
    main()
