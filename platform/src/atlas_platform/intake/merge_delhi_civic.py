"""Delhi civic reference: 2022 State Election Commission delimitation (ward population; colony to ward to assembly constituency) and the public metro
station list, reduced to ext_macpc.delhi_ward / delhi_colony / delhi_metro_station. Reference only, aggregates only; no coordinates exist in the
source and none are added. Gated on a clean 'reference' receipt for every table; idempotent per drop; one transaction (a failed parse leaves the
previous rows untouched)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from atlas_platform.intake.merge_context import _check_reference, _num, _rows
from atlas_platform.intake.stage import staging_table_name, validate_schema

WARDS, COLONIES, STATIONS = "delhi_wards_2022_delimitation", "delhi_colonies_2022_delimitation", "dmrc_stations"
_W_COLS = ("ac_no", "ac_name", "ward_no", "ward_name", "total_population", "sc_population")
_C_COLS = ("ward_no", "ward_name", "ac_no", "ac_name", "census_ward_no", "census_town_code", "eb_numbers", "locality", "total_population", "sc_population")
_S_COLS = ("station_name", "line", "opened", "station_layout")


@dataclass(frozen=True)
class Civic:
    wards: list[tuple]
    colonies: list[tuple]
    stations: list[tuple]


def _int(x) -> int | None:
    v = _num(x)
    return None if v is None or v != int(v) or v < 0 else int(v)


def _clean(s) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().strip(",").strip()


def _year(opened: str) -> int | None:
    m = re.search(r"\b(19|20)\d{2}\b", opened or "")
    return int(m.group(0)) if m else None


def build_civic(wards: list[dict], colonies: list[dict], stations: list[dict]) -> Civic:
    """Pure. A ward needs a number, an assembly constituency and a population (a source row without one is an error, not a zero); a colony keeps a
    blank population as NULL; a station needs a name and a line. Raises ValueError naming the first bad ward row."""
    w_out = []
    for i, r in enumerate(wards):
        wn, ac, pop = _int(r.get("ward_no")), _int(r.get("ac_no")), _int(r.get("total_population"))
        if wn is None or ac is None or pop is None or not _clean(r.get("ward_name")):
            raise ValueError(f"ward row {i + 1} is not usable: {r}")
        w_out.append((i + 1, wn, _clean(r["ward_name"]), ac, _clean(r.get("ac_name")), pop, _int(r.get("sc_population"))))
    if len({w[1] for w in w_out}) != len(w_out):
        raise ValueError("duplicate ward numbers in the ward table")
    known = {w[1] for w in w_out}
    c_out = []
    for i, r in enumerate(colonies):
        wn, ac, loc = _int(r.get("ward_no")), _int(r.get("ac_no")), _clean(r.get("locality"))
        if wn is None or ac is None or not loc:
            continue  # an unplaced colony row cannot be shown under a ward
        c_out.append((i + 1, wn, _clean(r.get("ward_name")), ac, _clean(r.get("ac_name")), _clean(r.get("census_ward_no")), _clean(r.get("census_town_code")),
                      _clean(r.get("eb_numbers")), loc, _int(r.get("total_population")), _int(r.get("sc_population"))))
    orphans = {c[1] for c in c_out} - known
    if orphans:
        raise ValueError(f"colonies name wards that are not in the ward table: {sorted(orphans)[:5]}")
    s_out = [(i + 1, _clean(r.get("station_name")), _clean(r.get("line")), _clean(r.get("opened")), _year(r.get("opened", "")), _clean(r.get("station_layout")))
             for i, r in enumerate(stations) if _clean(r.get("station_name")) and _clean(r.get("line"))]
    return Civic(w_out, c_out, s_out)


def merge_delhi_civic(conn, schema: str, drop_id: str) -> int:
    """Rebuild this drop's Delhi civic rows from the three reference tables it staged. Returns the row count (wards + colonies + stations)."""
    validate_schema(schema)
    staged = {r[0] for r in conn.execute("SELECT staging_table FROM intake.receipt WHERE drop_id = %s", (drop_id,)).fetchall()}
    missing = [t for t in (WARDS, COLONIES, STATIONS) if staging_table_name(t) not in staged]
    if missing:
        raise ValueError(f"refusing to publish: drop {drop_id} did not stage {', '.join(missing)}")
    _check_reference(conn, schema, drop_id, [WARDS, COLONIES, STATIONS], ("reference", "delhi_civic"))
    civic = build_civic(_rows(conn, schema, WARDS, _W_COLS), _rows(conn, schema, COLONIES, _C_COLS), _rows(conn, schema, STATIONS, _S_COLS))
    steps = [(f"DELETE FROM ext_macpc.{t} WHERE drop_id = %s", (drop_id,)) for t in ("delhi_ward", "delhi_colony", "delhi_metro_station")]
    steps += [("INSERT INTO ext_macpc.delhi_ward (drop_id, ord, ward_no, ward_name, ac_no, ac_name, total_population, sc_population) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
               (drop_id, *w)) for w in civic.wards]
    colony_sql = ("INSERT INTO ext_macpc.delhi_colony (drop_id, ord, ward_no, ward_name, ac_no, ac_name, census_ward_no, census_town_code, eb_numbers, locality, "
                  "total_population, sc_population) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)")
    steps += [(colony_sql, (drop_id, *c)) for c in civic.colonies]
    steps += [("INSERT INTO ext_macpc.delhi_metro_station (drop_id, ord, station_name, line, opened, opened_year, station_layout) VALUES (%s, %s, %s, %s, %s, %s, %s)",
               (drop_id, *s)) for s in civic.stations]
    n = len(civic.wards) + len(civic.colonies) + len(civic.stations)
    steps.append(("UPDATE intake.receipt SET note = COALESCE(note || '; ', '') || %s WHERE drop_id = %s AND staging_table = %s",
                  (f"delhi civic: {len(civic.wards)} wards, {len(civic.colonies)} colonies, {len(civic.stations)} stations", drop_id, staging_table_name(WARDS))))
    if hasattr(conn, "script"):
        conn.script(steps)
    else:
        with conn.transaction():
            for sql, params in steps:
                conn.execute(sql, params)
    return n
