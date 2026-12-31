"""Locality master and matching.

Field match (match_locality): exact name, then alias, then folded-name. Address match
(match_locality_in_address): free text; the longest alias claims its words first, so
"South Bopal" never also counts as "Bopal". Two non-nested localities in one address, an unknown
name or a blank-city miss go to locality_review; no row is ever dropped.
Gujarati and Hindi aliases in the gazetteer are transliterations and UNVERIFIED (see the file).
"""

import re
import unicodedata
from pathlib import Path

import psycopg
import yaml

from atlas_platform.areas import get_or_create_area as _area
from atlas_platform.normalise import normalise_name

_KEEP = ("L", "M", "N")


# Words joined by case in register addresses ("RoadNr", "MargGIFT"): split ONLY for a district-tagged city (GIFT City).
# Applying it to every city changed 221 Ahmedabad placements (45 to review), so the general case is staged separately
# (branch staged/tokenizer-case-split; docs/platform/GIFT_TOKENIZER_AUDIT_20261127.md).
_CASE_JOIN = re.compile(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def split_case_joins(text: str | None) -> str:
    return _CASE_JOIN.sub(" ", text or "")


def tokens(text: str | None) -> list[str]:
    """Lowercase words; any run of non letter/mark/digit characters separates words (Unicode)."""
    folded = "".join(
        ch if unicodedata.category(ch)[0] in _KEEP else " " for ch in (text or "").lower()
    )
    return folded.split()


def _spaced(text: str | None) -> str:
    return " ".join(tokens(text))


def _fold(text: str | None) -> str:
    return "".join(tokens(text))


def seed_gazetteer(
    conn: psycopg.Connection, yaml_path: Path, city: str = "Ahmedabad", state: str = "Gujarat"
) -> int:
    """Upsert the city's localities and their aliases. Returns the number of localities."""
    doc = yaml.safe_load(Path(yaml_path).read_text())
    country = _area(conn, "country", "India", None)
    city_id = _area(conn, "city", city, _area(conn, "state", state, country))
    if doc.get("district"):
        conn.execute(
            "INSERT INTO city_district(city_area_id, district_norm, exclude_phrases) VALUES (%s,%s,%s) "
            "ON CONFLICT (city_area_id) DO UPDATE SET district_norm=EXCLUDED.district_norm, "
            "exclude_phrases=EXCLUDED.exclude_phrases",
            (
                city_id,
                normalise_name(doc["district"]),
                [_spaced(x) for x in doc.get("exclude_phrases", [])],
            ),
        )
    keys: dict[str, int] = {}
    for entry in doc["localities"]:
        area_id = _area(conn, "locality", entry["name"], city_id)
        keys[entry.get("key", "")] = area_id
        for alias in [entry["name"], *entry.get("aliases", [])]:
            spaced = _spaced(alias)
            if not spaced:
                continue
            conn.execute(
                "INSERT INTO locality_alias(city_area_id, alias_spaced, alias_norm, area_id) "
                "VALUES (%s,%s,%s,%s) ON CONFLICT (city_area_id, alias_spaced) "
                "DO UPDATE SET area_id=EXCLUDED.area_id",
                (city_id, spaced, _fold(alias), area_id),
            )
    fb = doc.get("fallback_locality")
    if fb:
        conn.execute(
            "UPDATE city_district SET fallback_area_id="
            "(SELECT id FROM area WHERE level='locality' AND parent_id=%s AND name=%s) WHERE city_area_id=%s",
            (city_id, fb, city_id),
        )
    conn.execute("DELETE FROM project_area_override WHERE city_area_id=%s", (city_id,))
    for z in doc.get("project_zones", []):  # source-cited project placements (GIFT City zones)
        if not z.get("sources"):
            raise ValueError(f"project_zones {z.get('reg_no')}: a placement needs its sources")
        conn.execute(
            "INSERT INTO project_area_override(reg_no, city_area_id, area_id, sources) VALUES (%s,%s,%s,%s)",
            (z["reg_no"], city_id, keys[z["zone"]], z["sources"]),
        )
    return len(doc["localities"])


def drop_fallback(conn, city_id: int, found: set[int]) -> set[int]:
    """A fallback locality ("zone not stated") only counts when no specific locality is also named."""
    row = conn.execute(
        "SELECT fallback_area_id FROM city_district WHERE city_area_id=%s", (city_id,)
    ).fetchone()
    fb = row[0] if row else None
    return found - {fb} if fb in found and len(found) > 1 else found


def district_cities(conn, city: str | None) -> list[int]:
    """Cities tagged to this district (GIFT City is a city tagged to Gandhinagar district)."""
    return [
        r[0]
        for r in conn.execute(
            "SELECT city_area_id FROM city_district WHERE district_norm=%s ORDER BY city_area_id",
            (normalise_name(city or ""),),
        )
    ]


def _city_id(conn, city: str | None) -> int | None:
    if not _fold(city):
        return None
    row = conn.execute(
        "SELECT id FROM area WHERE level='city' AND "
        "lower(regexp_replace(name, '[^[:alnum:]]', '', 'g')) = %s ORDER BY id LIMIT 1",
        (_fold(city),),
    ).fetchone()
    return row[0] if row else None


def _review(conn, raw: str, city_id: int | None, source_id: str | None) -> None:
    """Queue an unmatched name for a human, unless an admin already rejected that name."""
    conn.execute(
        "INSERT INTO locality_review(raw_name, city_area_id, source_id) "
        "SELECT %(raw)s, %(city)s, %(src)s WHERE NOT EXISTS (SELECT 1 FROM locality_reject r "
        "WHERE r.city_area_id IS NOT DISTINCT FROM %(city)s AND r.alias_spaced = %(spaced)s) "
        "ON CONFLICT DO NOTHING",
        {"raw": raw.strip()[:300], "city": city_id, "src": source_id, "spaced": _spaced(raw)},
    )


def rematch_entities(conn: psycopg.Connection, city_id: int) -> int:
    """Attach unplaced entities of this city whose locality name now matches. Returns the count.

    ponytail: scans this city's unplaced entities each call (seq scan on entity.area_id IS NULL).
    Fine to tens of thousands of rows; above that add a partial index on (area_id) WHERE NULL.
    """
    city = conn.execute("SELECT name FROM area WHERE id=%s", (city_id,)).fetchone()
    if city is None:
        return 0
    rows = conn.execute(
        "SELECT e.id, o.fields->>'locality' FROM entity e JOIN LATERAL ("
        "  SELECT fields FROM observation WHERE entity_id=e.id ORDER BY as_of DESC, id DESC LIMIT 1"
        ") o ON true WHERE e.area_id IS NULL AND o.fields->>'city_norm' = %s "
        "AND coalesce(o.fields->>'locality', '') <> ''",
        (_fold(city[0]),),
    ).fetchall()
    attached = 0
    for entity_id, name in rows:
        area_id = _field_match(conn, city_id, name)
        if area_id is not None:
            conn.execute("UPDATE entity SET area_id=%s WHERE id=%s", (area_id, entity_id))
            attached += 1
    return attached


def match_locality(
    conn: psycopg.Connection, raw: str, city: str, source_id: str | None = None
) -> int | None:
    """Locality area id for an exact field value, or None (queued for review)."""
    if not _fold(raw):
        return None
    city_id = _city_id(conn, city)
    if city_id is not None:
        found = _field_match(conn, city_id, raw)
        if found is not None:
            return found
    for tagged in district_cities(conn, city):
        found = _field_match(conn, tagged, raw)
        if found is not None:
            return found
    _review(conn, raw, city_id, source_id)
    return None


def _field_match(conn, city_id: int, raw: str) -> int | None:
    exact = conn.execute(
        "SELECT id FROM area WHERE level='locality' AND parent_id=%s AND lower(btrim(name))=%s",
        (city_id, raw.strip().lower()),
    ).fetchall()
    if len(exact) == 1:
        return exact[0][0]
    for column, value in (("alias_spaced", _spaced(raw)), ("alias_norm", _fold(raw))):
        ids = {
            r[0]
            for r in conn.execute(
                f"SELECT area_id FROM locality_alias WHERE city_area_id=%s AND {column}=%s",
                (city_id, value),
            )
        }
        if len(ids) == 1:
            return ids.pop()
        if len(ids) > 1:
            return None  # ambiguous alias: a human decides
    return None


def address_index(conn: psycopg.Connection, city_id: int) -> list[tuple[list[str], int | None]]:
    """A city's aliases as (words, area_id), most specific first, for address matching.

    Exclusion phrases join the index with area_id None: they claim their words (longest first, so
    "shree hari gift city" beats "gift city") but match no locality."""
    rows = conn.execute(
        "SELECT alias_spaced, area_id FROM locality_alias WHERE city_area_id=%s", (city_id,)
    ).fetchall()
    index: list[tuple[list[str], int | None]] = [
        (alias.split(), area_id) for alias, area_id in rows
    ]
    excl = conn.execute(
        "SELECT exclude_phrases FROM city_district WHERE city_area_id=%s", (city_id,)
    ).fetchone()
    index += [(phrase.split(), None) for phrase in (excl[0] if excl else [])]
    index.sort(key=lambda a: (-len(a[0]), -len(" ".join(a[0]))))
    return index


def localities_in_address(
    index: list[tuple[list[str], int | None]], address: str | None, split_case: bool = False
) -> set[int]:
    """Localities named in free text; the longest alias claims its words first (no double count).
    split_case: also split words joined by case (district-tagged cities only, see split_case_joins)."""
    words = tokens(split_case_joins(address) if split_case else address)
    claimed = [False] * len(words)
    matched: set[int] = set()
    for parts, area_id in index:
        n = len(parts)
        for i in range(len(words) - n + 1):
            if words[i : i + n] == parts and not any(claimed[i : i + n]):
                claimed[i : i + n] = [True] * n
                if area_id is not None:
                    matched.add(area_id)
    return matched


def match_locality_in_address(
    conn: psycopg.Connection, address: str, city: str, source_id: str | None = None
) -> int | None:
    """Locality named inside free address text, most specific alias first; else review."""
    city_id = _city_id(conn, city)
    if not tokens(address):
        return None
    for tagged in district_cities(
        conn, city
    ):  # a district-tagged city (GIFT City) claims its own addresses first
        found = drop_fallback(
            conn,
            tagged,
            localities_in_address(address_index(conn, tagged), address, split_case=True),
        )
        if len(found) == 1:
            return next(iter(found))
    if city_id is None:
        _review(conn, address, city_id, source_id)
        return None
    matched = localities_in_address(address_index(conn, city_id), address)
    if len(matched) == 1:
        return next(iter(matched))
    _review(conn, address, city_id, source_id)
    return None
