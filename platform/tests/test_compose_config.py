"""The stack passes the commercial switch to the API explicitly, default off (an operator can enable it via platform/.env)."""

from pathlib import Path

import yaml

COMPOSE = yaml.safe_load((Path(__file__).parents[1] / "docker-compose.yml").read_text())


def test_api_receives_commercial_live_defaulting_to_false():
    assert (
        COMPOSE["services"]["api"]["environment"]["COMMERCIAL_LIVE"] == "${COMMERCIAL_LIVE:-false}"
    )


def test_env_example_documents_commercial_live_off():
    text = (Path(__file__).parents[1] / ".env.example").read_text()
    assert "\nCOMMERCIAL_LIVE=false\n" in text


def test_web_receives_data_public_defaulting_to_false():
    assert COMPOSE["services"]["web"]["environment"]["DATA_PUBLIC"] == "${DATA_PUBLIC:-false}"


def test_api_mounts_geoip_read_only_and_reads_its_path():
    api = COMPOSE["services"]["api"]
    assert "./data/geoip:/geoip:ro" in api["volumes"]
    assert api["environment"]["ATLAS_GEOIP_DB"] == "${ATLAS_GEOIP_DB:-}"


def test_geoip_staleness_warning():
    import datetime

    from atlas_platform.accounts.geoip import _warn_if_stale

    assert _warn_if_stale("/geoip/dbip-city-lite-2026-11.mmdb", datetime.date(2026, 12, 1)) is False
    assert _warn_if_stale("/geoip/dbip-city-lite-2026-05.mmdb", datetime.date(2026, 11, 26)) is True
    assert _warn_if_stale("/geoip/custom.mmdb", datetime.date(2026, 11, 26)) is True
