"""Config-level regression guard for config/sources/proptiger.yaml's seed list (ERR-noted scope expansion, 2026-11-30)."""

from pathlib import Path

import yaml

CONFIG = Path(__file__).resolve().parent.parent / "config" / "sources" / "proptiger.yaml"
NEW_CITIES = (
    "bhavnagar",
    "junagadh",
    "jamnagar",
    "mehsana",
    "bharuch",
    "anand",
    "navsari",
    "valsad",
)
ORIGINAL_CITIES = ("ahmedabad", "surat", "vadodara", "rajkot", "gandhinagar")
PRIORITY_CITIES = ("chandigarh", "jaipur", "lucknow", "bhopal", "indore")


def _config() -> dict:
    return yaml.safe_load(CONFIG.read_text())


def test_the_eight_smaller_cities_verified_live_200_are_seeded_alongside_the_original_five():
    seeds = _config()["seeds"]
    for city in ORIGINAL_CITIES + NEW_CITIES:
        assert f"https://www.proptiger.com/{city}-real-estate" in seeds, city


def test_every_seed_is_a_proptiger_real_estate_city_page_no_stray_url_slipped_in():
    cfg = _config()
    for url in cfg["seeds"]:
        assert url.startswith("https://www.proptiger.com/") and url.endswith("-real-estate"), url
    assert len(cfg["seeds"]) == len(ORIGINAL_CITIES) + len(NEW_CITIES) + len(PRIORITY_CITIES)


def test_the_five_priority_cities_are_seeded_2026_12_04():
    seeds = _config()["seeds"]
    for city in PRIORITY_CITIES:
        assert f"https://www.proptiger.com/{city}-real-estate" in seeds, city


def test_rate_and_budget_limits_reflect_the_2026_12_04_priority_city_expansion():
    cfg = _config()
    assert cfg["rate_seconds"] == 5
    assert cfg["daily_budget"] == 140
    assert cfg["hosts"] == ["www.proptiger.com"]
