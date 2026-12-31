"""Refresh job: recompute what the public site shows (Plan 2 Task 2).

Writes locality_card_calc, project_locality, city_gate_calc and page_state (the tables behind the
`published` views). Prices come only from blend tiers per (ptype, area basis); counts come from address matching
(most specific alias first, an ambiguous address is queued for review and counted nowhere).
"Updated" dates come only from source-observed batches (spec: acquired_only never drives them).
The caller owns the transaction.
"""

import hashlib
import json
import re
from dataclasses import dataclass, field
from decimal import Decimal

import psycopg

from atlas_platform import blend, locality, report, unit_supply
from atlas_platform.normalise import PTYPES, PUBLISH_BASES, normalise_name

GUJRERA = "gujrera"


@dataclass
class PublishReport:
    cards: int = 0
    changed_pages: list[str] = field(default_factory=list)


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")  # mirrors SQL slugify()


def _price_dates(inputs: list[dict], result: blend.BlendResult):
    """(price_as_of, date_basis) from ONLY the families inside the published figure or range.

    An outlier or otherwise dropped family never dates the price, and a coming_soon card shows no
    price date at all. Only source-observed inputs give a date; acquired_only never does.
    """
    if result.tier == "coming_soon":
        return None, None
    used = [i for i in inputs if i["origin_family"] in result.used_families]
    observed = [i["as_of"] for i in used if i["date_basis"] == "source_observed"]
    if observed:
        return max(observed), "source_observed"
    return None, ("acquired_only" if used else None)


def _cities(conn):
    return conn.execute(
        "SELECT c.id, c.name, st.name FROM area c LEFT JOIN area st ON st.id = c.parent_id "
        "WHERE c.level='city' AND EXISTS (SELECT 1 FROM area l WHERE l.parent_id=c.id "
        "AND l.level='locality') ORDER BY c.name"
    ).fetchall()


def _district_norm(conn, city_id: int, city: str) -> str:
    """The GujRERA district a city's projects come from: its tagged district, else its own name."""
    row = conn.execute(
        "SELECT district_norm FROM city_district WHERE city_area_id=%s", (city_id,)
    ).fetchone()
    return row[0] if row else normalise_name(city)


def _assign_projects(conn, city_id: int, city: str) -> tuple[dict[int, list], dict[str, int]]:
    """({locality: [(entity_id, completion)]}, address QA counts) for this city's GujRERA projects."""
    index = locality.address_index(conn, city_id)
    # a district-tagged city (GIFT City) also splits case-joined words; other cities are unchanged
    tagged = (
        conn.execute("SELECT 1 FROM city_district WHERE city_area_id=%s", (city_id,)).fetchone()
        is not None
    )
    rows = conn.execute(
        "SELECT entity_id, fields->>'address', (fields->>'completion_date')::date, fields->>'reg_no' "
        "FROM gujrera_latest WHERE fields->>'district_norm' = %s ORDER BY entity_id",
        (_district_norm(conn, city_id, city),),
    ).fetchall()
    out: dict[int, list] = {}
    qa = {
        "projects_in_district": len(rows),
        "matched": 0,
        "unmatched_address": 0,
        "ambiguous_address": 0,
        "no_address": 0,
    }
    override = dict(
        conn.execute(
            "SELECT reg_no, area_id FROM project_area_override WHERE city_area_id=%s", (city_id,)
        ).fetchall()
    )
    fb_row = conn.execute(
        "SELECT fallback_area_id FROM city_district WHERE city_area_id=%s", (city_id,)
    ).fetchone()
    fallback = fb_row[0] if fb_row else None
    for entity_id, address, completion, reg_no in rows:
        if not locality.tokens(address):
            qa["no_address"] += 1
            continue
        found = locality.drop_fallback(
            conn, city_id, locality.localities_in_address(index, address, split_case=tagged)
        )
        if reg_no in override:
            # A source-cited zone only REFINES "zone not stated". It never beats an explicit zone in the address or an
            # exclusion (outside pointer): a contradiction goes to review and the matcher's own result stands.
            if fallback is not None and found == {fallback}:
                out.setdefault(override[reg_no], []).append((entity_id, completion))
                qa["matched"] += 1
                continue
            if found != {override[reg_no]}:
                locality._review(conn, address, city_id, GUJRERA)
        if len(found) == 1:
            out.setdefault(next(iter(found)), []).append((entity_id, completion))
            qa["matched"] += 1
        elif found:  # ambiguous: a human decides; never counted twice
            qa["ambiguous_address"] += 1
            locality._review(conn, address, city_id, GUJRERA)
        else:
            qa["unmatched_address"] += 1
    return out, qa


def _page_hash(values: dict) -> str:
    return hashlib.sha256(json.dumps(values, default=str, sort_keys=True).encode()).hexdigest()


def publish(conn: psycopg.Connection) -> PublishReport:
    rep = PublishReport()
    pages: list[tuple[int, str, dict, object]] = []  # touched after the unit refresh, see below
    as_of = report.freshest_observed(conn, GUJRERA)
    conn.execute("DELETE FROM project_locality")
    for table in (
        "locality_card_calc",
        "locality_supply_calc",
    ):  # a retired locality leaves every published list
        conn.execute(f"DELETE FROM {table} WHERE area_id IN (SELECT area_id FROM retired_locality)")
    for city_id, city, state in _cities(conn):
        assigned, qa = _assign_projects(conn, city_id, city)
        _write_qa(conn, city_id, qa)
        has_export = conn.execute(
            "SELECT EXISTS (SELECT 1 FROM gujrera_latest WHERE fields->>'district_norm' = %s)",
            (_district_norm(conn, city_id, city),),
        ).fetchone()[0]
        localities = conn.execute(
            "SELECT id, name FROM area WHERE parent_id=%s AND level='locality' "
            "AND id NOT IN (SELECT area_id FROM retired_locality) ORDER BY name",
            (city_id,),
        ).fetchall()
        good = 0
        for loc_id, name in localities:
            inputs = blend.blend_inputs(conn, area_id=loc_id)
            combos = {
                (p, b): blend.blend_inputs_result(inputs, p, b)
                for p in PTYPES
                for b in PUBLISH_BASES
            }
            # The city gate judges each locality by its best (type, basis) card; never a mix.
            good += any(r.tier == "range" for r in combos.values())
            projects = assigned.get(loc_id, [])
            if projects:
                conn.cursor().executemany(
                    "INSERT INTO project_locality(entity_id, area_id) VALUES (%s,%s)",
                    [(p[0], loc_id) for p in projects],
                )
            supply = _supply_values(projects, as_of, has_export)
            _write_supply(conn, loc_id, supply)
            price_dates = {}
            for (ptype, area_basis), result in combos.items():
                dates = _price_dates(blend.matching(inputs, ptype, area_basis), result)
                price_dates[(ptype, area_basis)] = dates
                _write_card(conn, loc_id, ptype, area_basis, result, *dates)
            values = {
                "cards": {
                    f"{p}/{b}": [
                        r.tier,
                        r.low,
                        r.high,
                        r.figure,
                        r.families_used,
                        *price_dates[(p, b)],
                    ]
                    for (p, b), r in combos.items()
                },
                "supply": supply,
            }
            observed = [d[0] for d in price_dates.values() if d[0]]
            updated = max([d for d in (*observed, supply["rera_as_of"]) if d], default=None)
            path = f"/{_slug(state or 'india')}/{_slug(city)}/{_slug(name)}"
            pages.append((loc_id, path, values, updated))
            rep.cards += 1
        _write_gate(conn, city_id, len(localities), good)
    # The unit module reads project_locality, rebuilt above: refresh it first, then hash every page WITH its unit
    # lines, so a units-only change moves page_state (sitemap lastmod) and a stable re-publish changes nothing.
    unit_supply.refresh(conn)
    units = unit_supply.page_digests(conn)
    for loc_id, path, values, updated in pages:
        digest, collected = units.get(loc_id, (None, None))
        if digest:
            values = {
                **values,
                "units": [digest, str(collected)],
            }  # the page prints the collection date too
            updated = max([d for d in (updated, collected) if d], default=None)
        if _touch_page(conn, path, _page_hash(values), updated):
            rep.changed_pages.append(path)
    return rep


def _touch_page(conn, path: str, digest: str, updated) -> bool:
    """Record the page's content hash; True (and a new changed_at) only when its numbers changed."""
    row = conn.execute("SELECT content_hash FROM page_state WHERE path=%s", (path,)).fetchone()
    if row and row[0] == digest:
        return False
    conn.execute(
        "INSERT INTO page_state(path, content_hash, data_updated) VALUES (%s,%s,%s) "
        "ON CONFLICT (path) DO UPDATE SET content_hash=EXCLUDED.content_hash, "
        "data_updated=EXCLUDED.data_updated, changed_at=now()",
        (path, digest, updated),
    )
    return True


def _write_gate(conn, city_id: int, known: int, good: int) -> None:
    share = Decimal(good) / known if known else Decimal(0)
    gate = Decimal(str(report.GATE_SHARE))
    conn.execute(
        "INSERT INTO city_gate_calc(city_area_id, localities_known, localities_range_or_better, "
        "share, gate_share, gate_passed) VALUES (%s,%s,%s,%s,%s,%s) "
        "ON CONFLICT (city_area_id) DO UPDATE SET localities_known=EXCLUDED.localities_known, "
        "localities_range_or_better=EXCLUDED.localities_range_or_better, share=EXCLUDED.share, "
        "gate_share=EXCLUDED.gate_share, gate_passed=EXCLUDED.gate_passed, suppressed=false, "
        "computed_at=now()",
        (city_id, known, good, share, gate, known > 0 and share >= gate),
    )


def _write_qa(conn, city_id: int, qa: dict[str, int]) -> None:
    conn.execute(
        "INSERT INTO city_address_qa(city_area_id, projects_in_district, matched, "
        "unmatched_address, ambiguous_address, no_address) "
        "VALUES (%(c)s,%(projects_in_district)s,%(matched)s,%(unmatched_address)s,"
        "%(ambiguous_address)s,%(no_address)s) ON CONFLICT (city_area_id) DO UPDATE SET "
        "projects_in_district=EXCLUDED.projects_in_district, matched=EXCLUDED.matched, "
        "unmatched_address=EXCLUDED.unmatched_address, ambiguous_address=EXCLUDED.ambiguous_address, "
        "no_address=EXCLUDED.no_address, computed_at=now()",
        {"c": city_id, **qa},
    )


def _supply_values(projects: list, as_of, has_export: bool) -> dict:
    """Unknown is not zero: address matching is incomplete, so no match publishes NULL."""
    if projects:
        status = "matched"
    else:
        status = "no_match_in_export" if has_export else "no_records_in_export"
    return {
        "projects_total": len(projects) if projects else None,
        "projects_future_completion": (
            sum(1 for p in projects if p[1] and as_of and p[1] > as_of) if projects else None
        ),
        "rera_as_of": as_of if has_export else None,
        "coverage_status": status,
    }


def _write_supply(conn, loc_id: int, v: dict) -> None:
    conn.execute(
        "INSERT INTO locality_supply_calc(area_id, projects_total, projects_future_completion, "
        "rera_as_of, coverage_status) VALUES (%(a)s,%(projects_total)s,"
        "%(projects_future_completion)s,%(rera_as_of)s,%(coverage_status)s) "
        "ON CONFLICT (area_id) DO UPDATE SET projects_total=EXCLUDED.projects_total, "
        "projects_future_completion=EXCLUDED.projects_future_completion, "
        "rera_as_of=EXCLUDED.rera_as_of, coverage_status=EXCLUDED.coverage_status, "
        "suppressed=false, computed_at=now()",
        {"a": loc_id, **v},
    )


def _write_card(conn, loc_id, ptype, area_basis, result, price_as_of, basis) -> None:
    conn.execute(
        "INSERT INTO locality_card_calc(area_id, ptype, area_basis, tier, low, high, figure, "
        "families_used, price_as_of, date_basis, insufficient_consensus) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
        "ON CONFLICT (area_id, ptype, area_basis) DO UPDATE SET tier=EXCLUDED.tier, "
        "low=EXCLUDED.low, high=EXCLUDED.high, figure=EXCLUDED.figure, "
        "families_used=EXCLUDED.families_used, price_as_of=EXCLUDED.price_as_of, "
        "date_basis=EXCLUDED.date_basis, insufficient_consensus=EXCLUDED.insufficient_consensus, "
        "suppressed=false, computed_at=now()",
        (
            loc_id,
            ptype,
            area_basis,
            result.tier,
            result.low,
            result.high,
            result.figure,
            result.families_used,
            price_as_of,
            basis,
            result.insufficient_consensus,
        ),
    )


def suppress_areas(conn: psycopg.Connection, area_ids: list[int]) -> None:
    """Hide the stored price cards (and their city gates) for these localities until publish()."""
    conn.execute(
        "UPDATE locality_card_calc SET suppressed=true WHERE area_id = ANY(%s)", (area_ids,)
    )
    conn.execute(
        "UPDATE city_gate_calc SET suppressed=true WHERE city_area_id IN "
        "(SELECT parent_id FROM area WHERE id = ANY(%s))",
        (area_ids,),
    )


def suppress_for_source(conn: psycopg.Connection, source_id: str) -> None:
    """Fail closed: hide everything stored that this source's data may have produced.

    Call it in the SAME transaction as the change (switch, commit, rollback). An asking-price
    source hides the cards of every locality it has listings in; a supply source hides all supply
    counts. Series and project views read live, so they need no flag.
    """
    row = conn.execute(
        "SELECT measure_type::text FROM source_registry WHERE id=%s", (source_id,)
    ).fetchone()
    if row is None:
        return
    if row[0] == "asking_price":
        areas = conn.execute(
            "SELECT DISTINCT area_id FROM entity WHERE source_id=%s AND area_id IS NOT NULL",
            (source_id,),
        ).fetchall()
        suppress_areas(conn, [a[0] for a in areas])
    elif row[0] == "supply":
        conn.execute("UPDATE locality_supply_calc SET suppressed=true")
