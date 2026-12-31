"""Database access for places: save the registry, load a resolver index, write listing wiring, keep the review queue."""

from __future__ import annotations

from collections.abc import Sequence

from atlas_engine.formats.values.locality import normalize_text
from atlas_engine.places.resolver import Alias, Link, Place, PlaceIndex


async def _save(
    conn,
    places: Sequence[Place],
    aliases: Sequence[Alias],
    links: Sequence[Link],
    origin: str,
    verified: bool,
) -> None:
    """Insert or refresh places in parent-first order on an open connection; a verified place is never overwritten by a later, unverified one."""
    by_id = {p.id: p for p in places}

    def depth(place: Place) -> int:
        steps, parent = 0, place.parent_id
        while parent in by_id and steps < 20:
            steps, parent = steps + 1, by_id[parent].parent_id
        return steps

    for place in sorted(places, key=lambda p: (depth(p), p.id)):
        await conn.execute(
            "INSERT INTO place (id, name, kind, parent_id, verified, origin) VALUES (%s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (id) DO UPDATE SET "
            "name = CASE WHEN place.verified AND NOT EXCLUDED.verified THEN place.name ELSE EXCLUDED.name END, "
            "kind = CASE WHEN place.verified AND NOT EXCLUDED.verified THEN place.kind ELSE EXCLUDED.kind END, "
            "parent_id = CASE WHEN place.verified AND NOT EXCLUDED.verified THEN place.parent_id ELSE EXCLUDED.parent_id END, "
            "verified = place.verified OR EXCLUDED.verified",
            (place.id, place.name, place.kind, place.parent_id, verified, origin),
        )
    for alias in aliases:
        await conn.execute(
            "INSERT INTO place_alias (alias, place_id, scope_id, origin) VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
            (normalize_text(alias.alias), alias.place_id, alias.scope_id or "", origin),
        )
    for link in links:
        await conn.execute(
            "INSERT INTO place_link (place_id, related_id, relation) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
            (link.place_id, link.related_id, link.relation),
        )


async def save_places(
    pool,
    places: Sequence[Place],
    aliases: Sequence[Alias],
    links: Sequence[Link] = (),
    *,
    origin: str,
    verified: bool = False,
) -> None:
    """Add or refresh places, aliases and links; nothing is removed."""
    async with pool.connection() as conn:
        await _save(conn, places, aliases, links, origin, verified)


async def rebuild_places(pool, groups: Sequence[dict]) -> None:
    """Replace the whole registry in ONE transaction: the old rows go only if every group saves. Each group is
    {places, aliases, links, origin, verified}. The derived listing_place and place_unresolved tables are emptied with it."""
    async with pool.connection() as conn, conn.transaction():
        await conn.execute(
            "TRUNCATE listing_place, place_alias, place_link, place_unresolved, place"
        )
        for group in groups:
            await _save(
                conn,
                group["places"],
                group["aliases"],
                group["links"],
                group["origin"],
                group["verified"],
            )


async def load_index(pool) -> PlaceIndex:
    async with pool.connection() as conn:
        places = [
            Place(*r)
            for r in await (
                await conn.execute("SELECT id, name, kind, parent_id FROM place")
            ).fetchall()
        ]
        aliases = [
            Alias(a, p, s or None)
            for a, p, s in await (
                await conn.execute("SELECT alias, place_id, scope_id FROM place_alias")
            ).fetchall()
        ]
        links = [
            Link(*r)
            for r in await (
                await conn.execute("SELECT place_id, related_id, relation FROM place_link")
            ).fetchall()
        ]
    return PlaceIndex(places, aliases, links)


async def replace_listing_places(
    pool,
    source_id: str,
    listing_key: str,
    rows: Sequence[tuple[str, str]],
    *,
    method: str,
    score: float,
    raw_locality: str,
    claimed_city: str,
) -> None:
    async with pool.connection() as conn:
        await conn.execute("DELETE FROM listing_place WHERE listing_key = %s", (listing_key,))
        for place_id, role in rows:
            await conn.execute(
                "INSERT INTO listing_place (listing_key, source_id, place_id, role, method, score, raw_locality, claimed_city) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    listing_key,
                    source_id,
                    place_id,
                    role,
                    method,
                    score,
                    raw_locality[:200],
                    claimed_city,
                ),
            )


async def record_unresolved(pool, source_id: str, raw: str, city_hint: str | None) -> None:
    normal = normalize_text(raw)
    if not normal:
        return
    async with pool.connection() as conn:
        await conn.execute(
            "INSERT INTO place_unresolved (source_id, raw_norm, raw_sample, city_hint) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (source_id, raw_norm, city_hint) DO UPDATE SET n = place_unresolved.n + 1, last_seen = now()",
            (source_id, normal, raw[:120], city_hint or ""),
        )


async def unresolved_report(pool, limit: int = 50) -> list[tuple[str, str, int]]:
    """(folded name, city hint, count) ranked by how often it occurs across sources."""
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT raw_norm, city_hint, sum(n)::int AS total FROM place_unresolved GROUP BY 1, 2 ORDER BY total DESC, raw_norm LIMIT %s",
            (limit,),
        )
        return [tuple(r) for r in await cur.fetchall()]
