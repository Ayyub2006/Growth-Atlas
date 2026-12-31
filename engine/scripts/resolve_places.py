"""Resolve every listing in listing_latest to its place and write listing_place (canonical, ancestors, claimed city).

  resolve_places.py

Derived data: listing_place and place_unresolved are rebuilt from scratch on every run. Reads DATABASE_URL.
"""

from __future__ import annotations

import asyncio
import os
from collections import Counter

import psycopg

from atlas_engine.db import create_pool
from atlas_engine.formats.values.locality import normalize_text
from atlas_engine.listing_export import GUJARAT_CITIES, city_from_url
from atlas_engine.places.pipeline import city_id, split_locality
from atlas_engine.places.store import load_index

BATCH = 5000


def main() -> None:
    index = asyncio.run(_index())
    methods: Counter = Counter()
    notes: Counter = Counter()
    unresolved: Counter = Counter()
    gift: Counter = Counter()
    wired = 0
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        conn.execute("TRUNCATE listing_place, place_unresolved")
        rows: list[tuple] = []
        cur = conn.execute(
            "SELECT listing_key, source_id, url, coalesce(title, ''), coalesce(raw->>'locality', '') FROM listing_latest"
        )
        for listing_key, source, url, title, locality in cur:
            area, claimed = split_locality(locality, GUJARAT_CITIES)
            hint = claimed or city_id(city_from_url(url))
            result = index.resolve([area, title], city_hint=hint)
            methods[result.method] += 1
            notes.update(result.notes)
            if (result.place_id is None or result.method == "city_only") and area:
                unresolved[(source, area.strip()[:120], hint or "")] += 1
            if result.place_id is None:
                continue
            if result.place_id == "gj/gandhinagar/gift-city":
                gift[(source, ",".join(result.claimed_ids) or "gandhinagar (as expected)")] += 1
            for place_id, role in index.roll_up(result):
                rows.append(
                    (
                        listing_key,
                        source,
                        place_id,
                        role,
                        result.method,
                        result.score,
                        area[:200],
                        hint or "",
                    )
                )
            if len(rows) >= BATCH:
                wired += _flush(conn, rows)
                rows = []
        wired += _flush(conn, rows)
        for (source, raw, hint), n in unresolved.items():
            conn.execute(
                "INSERT INTO place_unresolved (source_id, raw_norm, raw_sample, city_hint, n) VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (source_id, raw_norm, city_hint) DO UPDATE SET n = place_unresolved.n + EXCLUDED.n",
                (source, normalize_text(raw), raw, hint, n),
            )
        conn.commit()
        print("methods:", dict(methods))
        print("notes:", dict(notes))
        print("listing_place rows written:", wired)
        print("GIFT City listings by source and the city they were filed under:", dict(gift))
        for place_id, role, n in conn.execute(
            "SELECT p.id, lp.role, count(DISTINCT lp.listing_key) FROM listing_place lp JOIN place p ON p.id = lp.place_id "
            "WHERE p.id IN ('gj/gandhinagar', 'gj/ahmedabad', 'gj/gandhinagar/gift-city') GROUP BY 1, 2 ORDER BY 1, 2"
        ):
            print(f"  {place_id:28} {role:10} {n} listings")


def _flush(conn, rows: list[tuple]) -> int:
    if rows:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO listing_place (listing_key, source_id, place_id, role, method, score, raw_locality, claimed_city) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                rows,
            )
    return len(rows)


async def _index():
    pool = await create_pool(os.environ["DATABASE_URL"])
    try:
        return await load_index(pool)
    finally:
        await pool.close()


if __name__ == "__main__":
    main()
