"""Data-gap audit and self-heal for searched places. One rule for every state, city and area in the country: no place is special-cased.

A place a visitor searches for is resolved to a state, city or area by the same exact/folded name match the merge uses (never a "review" match).
For that place this reports (1) which context datasets hold facts for it, (2) which datasets hold none, (3) staged reference tables the merge does
not read at all that mention the place (data we have but no frontend block shows), and (4) rows that name a page-state but matched no city page.
`heal` re-runs the idempotent context merge for the newest staged drop; `render_todo` writes the developer note (docs/DATA_GAPS.md).
Aggregates and place names only: a search string is never stored, and only the part that resolves to a known place is used."""

from __future__ import annotations

from dataclasses import dataclass, field

from atlas_platform.intake.macro import TABLES as _MACRO
from atlas_platform.intake.market_rates import _LISTING_TABLES, _MB_TABLES, _SY_PREFIX
from atlas_platform.intake.merge_context import SOURCES, _joined
from atlas_platform.intake.stage import staging_table_name, validate_schema

# dataset -> (level the facts are keyed at, the frontend block that renders them or None). Every dataset in SOURCES must be listed
# (a test fails otherwise), so a new dataset cannot ship without saying where it shows. A block of None is a known gap and goes to the todo.
REGISTRY: dict[str, tuple[str, str | None]] = {
    "metro": ("city", "CityContextGroup"),
    "smart_cities": ("city", "CityContextGroup"),
    "pmay": ("city", "CityContextGroup"),
    "rbi_hpi": ("city", "CityContextGroup"),
    "residex": ("city", "CityContextGroup"),
    "knight_frank": ("city", "CityContextGroup"),
    "stamp": ("state", "CityContextGroup"),
    "nhb_state": ("state", "CityContextGroup"),
    "urban_pop": ("state", "CityContextGroup"),
    "nsdp": ("state", "CityContextGroup"),
    "gsva_construction": ("state", "CityContextGroup"),
    "registration": ("state", "CityContextGroup"),
    "census_hh": ("city", "CityContextGroup"),
    "gift": ("city", "CityContextGroup"),
    "sro": ("city", "CityContextGroup"),
    "metro_approved": ("city", "CityContextGroup"),
    "settlements": ("city", "CityContextGroup"),
    "audit": ("state", "CityContextGroup"),
    "metro_article": ("city", "CityContextGroup"),
}


# page templates that do NOT render the context block, with the reason. Checked against the source by a test, so this list cannot go stale silently.
TEMPLATES_WITHOUT_CONTEXT = {
    "web/components/tpl/boards/City.tsx": "board city page (fixed reference board): facts exist for these cities but the board has no government/market context block",
}


@dataclass(frozen=True)
class Place:
    level: str  # state | city | area
    state: str
    city: str = ""
    area: str = ""

    @property
    def label(self) -> str:
        return " / ".join(x for x in (self.state, self.city, self.area) if x)


@dataclass
class PlaceGap:
    place: Place
    covered: dict[str, int] = field(default_factory=dict)  # dataset -> facts
    missing: list[str] = field(default_factory=list)  # datasets of the right level with no fact for this place
    unrendered: list[str] = field(default_factory=list)  # datasets with facts but no frontend block
    mentions: dict[str, int] = field(default_factory=dict)  # unread staged table -> rows naming the place
    near_misses: list[tuple[str, str, str]] = field(default_factory=list)  # (dataset, state, city) rows in this state that matched no page


def resolve(places: list[Place], text: str) -> Place | None:
    """The one place a search string names, or None. Area beats city beats state; a name matching two places resolves to neither."""
    for level in ("area", "city", "state"):
        hits = {p for p in places if p.level == level and _joined(text, {"area": p.area, "city": p.city, "state": p.state}[level])}
        if len(hits) == 1:
            return next(iter(hits))
    return None


def known_places(conn) -> list[Place]:
    out: dict[Place, None] = {}
    for st, ct in conn.execute("SELECT st.name, c.name FROM area c JOIN area st ON st.id = c.parent_id WHERE c.level = 'city' AND st.level = 'state'").fetchall():
        out[Place("state", st)] = None
        out[Place("city", st, ct)] = None
    for st, ct, nm in conn.execute("SELECT DISTINCT state, city, name FROM published.locality_card").fetchall():
        out[Place("area", st, ct, nm)] = None
    return list(out)


def unread_tables(conn) -> list[tuple[str, str]]:
    """(schema, table) of staged reference tables, newest delivery of each, that no merge reads: data we hold with nowhere to show it."""
    read = {staging_table_name(t) for t, _ in SOURCES.values()} | {staging_table_name(t) for t, _ in _MB_TABLES.values()} | {staging_table_name(t) for t, _ in _MACRO.values()}
    read |= {"reference_rbi_state_finances_full_data", *_LISTING_TABLES}
    rows = conn.execute("SELECT DISTINCT ON (r.staging_table) d.staging_schema, r.staging_table FROM intake.receipt r JOIN intake.drop d ON d.id = r.drop_id "
                        "WHERE r.classified_as = 'reference' AND r.status = 'ok' ORDER BY r.staging_table, d.received_at DESC").fetchall()
    return [(sc, t) for sc, t in rows if t not in read and not t.startswith(_SY_PREFIX) and not t.startswith("reference_mospi_cpi_press_release_")]


def context_drop(conn) -> tuple[str, str] | None:
    """(drop id, schema) of the newest drop that staged any context reference table: what `heal` re-merges."""
    tables = [staging_table_name(t) for t, _ in SOURCES.values()]
    r = conn.execute("SELECT d.id, d.staging_schema FROM intake.drop d WHERE EXISTS (SELECT 1 FROM intake.receipt r WHERE r.drop_id = d.id AND r.staging_table = ANY(%s)) "
                     "ORDER BY d.received_at DESC LIMIT 1", (tables,)).fetchone()
    return (r[0], r[1]) if r else None


def _names(place: Place) -> list[str]:
    return [n for n in ([place.area, place.city] if place.level == "area" else [place.city or place.state]) if n]


def mention_counts(conn, places: list[Place], unread: list[tuple[str, str]]) -> dict[Place, dict[str, int]]:
    """Rows of each unread staged table that name each place. One scan per table covers every place (a scan per place and table is minutes over ssh)."""
    out: dict[Place, dict[str, int]] = {p: {} for p in places}
    if not places:
        return out
    for sc, t in unread:
        validate_schema(sc)
        cols = ", ".join("count(*) FILTER (WHERE " + " OR ".join(["t::text ILIKE %s"] * len(_names(p))) + ")" for p in places)
        params = tuple(f"%{n}%" for p in places for n in _names(p))
        row = conn.execute(f'SELECT {cols} FROM "{sc}"."{t}" t', params).fetchone()
        for p, n in zip(places, row, strict=True):
            if int(n):
                out[p][t] = int(n)
    return out


def audit_place(conn, place: Place, mentions: dict[str, int] | None = None) -> PlaceGap:
    """An area has no facts of its own: it inherits its city and state, so it is audited as its city."""
    gap = PlaceGap(place, mentions=dict(mentions or {}))
    rows = conn.execute("SELECT dataset, scope, count(*) FROM published.context_fact WHERE state = %s AND (city = %s OR scope = 'state') "
                        "GROUP BY dataset, scope", (place.state, place.city if place.level != "state" else "")).fetchall()
    gap.covered = {r[0]: int(r[2]) for r in rows}
    for ds, (level, block) in REGISTRY.items():
        if level == "city" and place.level == "state":
            continue  # a state page has no city-keyed facts of its own
        if ds not in gap.covered:
            gap.missing.append(ds)
        elif block is None:
            gap.unrendered.append(ds)
    return gap


def render_todo(gaps: list[PlaceGap], searched: dict[str, int] | None = None) -> str:
    """The developer note: what should show for a searched place but has no frontend block, or matched no page."""
    searched = searched or {}
    lines = ["# Data gaps for searched places", "",
             "Generated by `atlas_intake.py gaps`. One rule for every state, city and area. Read each line as: data we hold for this place that no page shows yet.", ""]
    unsupported: dict[str, list[str]] = {}
    for g in gaps:
        for t in g.mentions:
            unsupported.setdefault(t, []).append(g.place.label)
        for ds in g.unrendered:
            unsupported.setdefault(f"dataset {ds}", []).append(g.place.label)
    lines += ["## Data with no frontend block (build a block, then map it)", ""]
    if not unsupported:
        lines.append("None for the places searched so far.")
    for t, where in sorted(unsupported.items(), key=lambda kv: -len(kv[1])):
        lines.append(f"- `{t}`: names {len(where)} searched place(s): " + ", ".join(sorted(set(where))[:8]))
    lines += ["", "## Page templates that cannot show context facts we already hold", ""]
    lines += [f"- `{f}`: {why}" for f, why in TEMPLATES_WITHOUT_CONTEXT.items()]
    lines += ["", "## Places with no matched facts", ""]
    gone = [g for g in gaps if g.missing]
    if not gone:
        lines.append("None.")
    for g in sorted(gone, key=lambda g: -searched.get(g.place.label, 0)):
        lines.append(f"- {g.place.label} ({searched.get(g.place.label, 0)} searches): no facts from {', '.join(g.missing)}")
    near = sorted({(d, s, c) for g in gaps for d, s, c in g.near_misses})
    lines += ["", "## Source rows naming a page-state but no page (add an alias or a page)", ""]
    lines += [f"- {d}: {c} ({s})" for d, s, c in near[:40]] or ["None."]
    return "\n".join(lines) + "\n"


def searched_places(conn, places: list[Place], days: int = 30, limit: int = 500) -> dict[Place, int]:
    """Places visitors searched for, by count. Reads the already-masked analytics search events; the query text is used only to resolve a
    known place and is not kept."""
    rows = conn.execute("SELECT lower(search_query), count(*) FROM analytics.event WHERE event_type = 'search' AND NOT is_bot "
                        "AND search_query IS NOT NULL AND day >= current_date - %s GROUP BY 1 ORDER BY 2 DESC LIMIT %s", (days, limit)).fetchall()
    out: dict[Place, int] = {}
    for q, n in rows:
        p = resolve(places, q)
        if p:
            out[p] = out.get(p, 0) + int(n)
    return out
