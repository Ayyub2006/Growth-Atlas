"""Idempotent reference-data seeding for every environment (run after migrate, before publish).

Production never relied on tests to seed: Codex 2026-11-25 found districts, district aliases and
export coverage missing on the live DB. `atlas-platform seed` + `seed_problems()` (canary) fix that.
"""

from pathlib import Path

import psycopg

from atlas_platform.districts import seed_districts
from atlas_platform.locality import seed_gazetteer
from atlas_platform.series import load_published_stats, load_sources


def seed_all(conn: psycopg.Connection, seeds_dir: Path) -> dict[str, int]:
    """Load sources, the Ahmedabad, Surat, Vadodara, Rajkot, Gandhinagar, Bhavnagar, Valsad and Anand gazetteers, Gujarat districts and published stats. Re-runnable."""
    return {
        "sources": load_sources(conn, seeds_dir / "sources.yaml"),
        "localities": seed_gazetteer(conn, seeds_dir / "gazetteer" / "ahmedabad.yaml"),
        "gift_city_zones": seed_gazetteer(
            conn, seeds_dir / "gazetteer" / "gift_city.yaml", city="GIFT City"
        ),
        "surat_localities": seed_gazetteer(
            conn, seeds_dir / "gazetteer" / "surat.yaml", city="Surat"
        ),
        "vadodara_localities": seed_gazetteer(
            conn, seeds_dir / "gazetteer" / "vadodara.yaml", city="Vadodara"
        ),
        "rajkot_localities": seed_gazetteer(
            conn, seeds_dir / "gazetteer" / "rajkot.yaml", city="Rajkot"
        ),
        "gandhinagar_localities": seed_gazetteer(
            conn, seeds_dir / "gazetteer" / "gandhinagar.yaml", city="Gandhinagar"
        ),
        "bhavnagar_localities": seed_gazetteer(
            conn, seeds_dir / "gazetteer" / "bhavnagar.yaml", city="Bhavnagar"
        ),
        "valsad_localities": seed_gazetteer(
            conn, seeds_dir / "gazetteer" / "valsad.yaml", city="Valsad"
        ),
        "anand_localities": seed_gazetteer(
            conn, seeds_dir / "gazetteer" / "anand.yaml", city="Anand"
        ),
        "districts": seed_districts(conn, seeds_dir / "gazetteer" / "gujarat_districts.yaml"),
        "published_stats": load_published_stats(conn, seeds_dir / "published_stats.yaml"),
    }


def seed_problems(conn: psycopg.Connection) -> list[str]:
    """Empty when reference data is present; otherwise human-readable problems (for the canary)."""
    checks = {
        "no district areas": "SELECT count(*) FROM area WHERE level='district'",
        "no export coverage config": "SELECT count(*) FROM export_coverage_cfg",
        "no Ahmedabad localities": "SELECT count(*) FROM area WHERE level='locality'",
        "no sources": "SELECT count(*) FROM source_registry",
    }
    return [msg for msg, sql in checks.items() if conn.execute(sql).fetchone()[0] == 0]
