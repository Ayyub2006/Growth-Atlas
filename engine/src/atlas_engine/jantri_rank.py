"""Which Jantri villages to collect first: those that real projects (GujRERA addresses) actually mention."""

from __future__ import annotations

import re
from collections import Counter

NOISE = re.compile(r"[^A-Z0-9]+")
SUFFIX = re.compile(r"\s+-\s+.*$")  # "SOLA - GOTA - DRAFT SUBMITTED T.P.S. NO.-29" -> "SOLA"
MAX_GRAM = 4
MAX_NAME = 80


def _tokens(text: object) -> list[str]:
    return NOISE.sub(" ", str(text or "").upper()[:2000]).split()


def base_name(raw: str) -> str:
    """The place name without town-planning-scheme suffixes."""
    head = SUFFIX.sub("", (raw or "").strip()[:MAX_NAME])
    return " ".join(_tokens(head))


def _grams(tokens: list[str]) -> set[str]:
    return {
        " ".join(tokens[i : i + n])
        for n in range(1, MAX_GRAM + 1)
        for i in range(len(tokens) - n + 1)
    }


def score_villages(names: dict[str, str], addresses: list[object]) -> dict[str, int]:
    """node id -> number of addresses that contain the village's base name as whole words."""
    seen: Counter[str] = Counter()
    for address in addresses:
        seen.update(_grams(_tokens(address)))
    return {node: seen.get(base_name(name), 0) for node, name in names.items()}


def district_key(name: object) -> str:
    """A district name in the form shared by Jantri ("DEV BHUMI-DWARKA") and GujRERA ("GJ-DEV-BHUMI-DWARKA"): no "GJ-" prefix, words only."""
    text = str(name or "").upper().strip()
    return " ".join(_tokens(text.removeprefix("GJ-")))


def score_villages_by_district(
    villages: dict[str, tuple[str, str]], projects: list[tuple[str | None, object]]
) -> dict[str, int]:
    """node id -> number of project addresses that contain the village's base name, counting only projects of the village's own district.

    `villages` maps node id to (village name, district name); `projects` is (district name or None, address). A project with no known
    district counts for every district. Without this, a rural village that shares the name of a city locality ("NARODA" in Panchmahal)
    inherits the city's score and is collected first.
    """
    seen: dict[str, Counter[str]] = {}
    for district, address in projects:
        seen.setdefault(district_key(district) if district else "", Counter()).update(
            _grams(_tokens(address))
        )
    anywhere = seen.get("", Counter())
    scores = {}
    for node, (name, district) in villages.items():
        base = base_name(name)
        scores[node] = seen.get(district_key(district), Counter()).get(base, 0) + anywhere.get(
            base, 0
        )
    return scores


async def refresh_scores(pool) -> int:
    """Recompute every village's value score from the projects of its own district; returns how many villages scored above zero."""
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT v.node_id, v.name, d.name FROM jantri_node v JOIN jantri_node d "
            "ON d.level = 'district' AND v.node_id LIKE 'v:' || d.code || ':%%' WHERE v.level = 'village'"
        )
        villages = {node: (name, district) for node, name, district in await cur.fetchall()}
        cur = await conn.execute(
            "SELECT district_id, address FROM project WHERE address IS NOT NULL"
        )
        projects = [(row[0], row[1]) for row in await cur.fetchall()]
        scores = score_villages_by_district(villages, projects)
        await conn.cursor().executemany(
            "UPDATE jantri_node SET value_score = %s WHERE node_id = %s AND value_score <> %s",
            [(score, node, score) for node, score in scores.items()],
        )
    return sum(1 for score in scores.values() if score > 0)
