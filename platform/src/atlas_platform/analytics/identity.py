"""Visitor identity tiers and the IST day.

- No consent (or DNT/GPC): `anon_id` = HMAC(daily salt, ip|ua|site). It counts a visitor once per
  day and cannot recognise a return visit: the salt changes daily and old salts are deleted.
- Consent: `visitor_hash(vid)` of the consent cookie's own random value (a persistent first-party id
  the browser keeps for 13 months). The cookie value itself is never stored, only its hash.
"""

import hashlib
import hmac
import re
from datetime import UTC, date, datetime, timedelta

IST = timedelta(hours=5, minutes=30)
_VID = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


def ist_day(moment: datetime) -> date:
    return (moment.astimezone(UTC) + IST).date()


def today_ist() -> date:
    return ist_day(datetime.now(UTC))


def anon_id(salt: bytes, ip: str, user_agent: str, site: str) -> str:
    msg = f"{ip}|{user_agent}|{site}".encode()
    return hmac.new(bytes(salt), msg, hashlib.sha256).hexdigest()[:32]


def visitor_hash(vid: str | None) -> bytes | None:
    if not isinstance(vid, str) or not _VID.match(vid):
        return None
    return hashlib.sha256(f"vid|{vid}".encode()).digest()
