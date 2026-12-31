"""Coarse location from the visitor's IP with a self-hosted DB-IP Lite database (CC BY 4.0).

City and state only, server-side: per visit in the analytics collector (as the consent bar says) and at sign-in. The raw IP
is never stored. The database path is
ATLAS_GEOIP_DB (a monthly `dbip-city-lite-YYYY-MM.mmdb`, kept outside git). If the file or the
`maxminddb` package is missing, login still works and no place is stored.
"""

import ipaddress
import logging
import os
from dataclasses import dataclass

log = logging.getLogger("atlas.accounts")
_UNSET = object()
_reader = _UNSET


@dataclass(frozen=True)
class Place:
    city: str | None
    state: str | None
    country: str | None


def set_reader(reader) -> None:
    """Tests inject a fake; None means 'no database'. Pass nothing real here in production."""
    global _reader
    _reader = reader


def _open():
    path = os.environ.get("ATLAS_GEOIP_DB")
    if not path:
        return None
    try:
        import maxminddb

        _warn_if_stale(path)
        return maxminddb.open_database(path)
    except Exception as exc:  # noqa: BLE001 - a missing database must never break login
        log.warning("geoip database unavailable: %s", type(exc).__name__)
        return None


STALE_MONTHS = 3  # DB-IP Lite is monthly; older than this and places drift: warn (alertable log line), keep serving


def _warn_if_stale(path: str, today=None) -> bool:
    import datetime
    import re

    m = re.search(r"(\d{4})-(\d{2})\.mmdb$", path)
    if not m:
        log.warning("ALERT geoip_db_undated %s", os.path.basename(path))
        return True
    today = today or datetime.date.today()
    age = (today.year - int(m[1])) * 12 + today.month - int(m[2])
    if age > STALE_MONTHS:
        log.warning("ALERT geoip_db_stale %s is %d months old", os.path.basename(path), age)
        return True
    return False


def _name(node) -> str | None:
    return ((node or {}).get("names") or {}).get("en")


def public_ip(raw: str | None) -> str | None:
    """The address if it is a global one; private, loopback and non-IP values are not looked up."""
    try:
        ip = ipaddress.ip_address(raw or "")
    except ValueError:
        return None
    return str(ip) if ip.is_global else None


def lookup(ip: str | None) -> Place | None:
    global _reader
    ip = public_ip(ip)
    if ip is None:
        return None
    if _reader is _UNSET:
        _reader = _open()
    if _reader is None:
        return None
    try:
        rec = _reader.get(ip)
    except Exception as exc:  # noqa: BLE001
        log.warning("geoip lookup failed: %s", type(exc).__name__)
        return None
    if not rec:
        return None
    subs = rec.get("subdivisions") or [{}]
    place = Place(
        _name(rec.get("city")), _name(subs[0]), (rec.get("country") or {}).get("iso_code")
    )
    return place if (place.city or place.state) else None
