"""Server-signed ad view tokens (anti-spoofing for beacons).

serve issues one token per sponsored slot VIEW: HMAC-SHA256 over the view's unpredictable hold_id,
placement_id, page, slot and issued_at
with ATLAS_AD_TOKEN_KEY. The beacon must echo it; a forged, mis-matched or expired (30 min) token
counts nothing. The key stays in the API process and the environment, never in the database.
"""

import hashlib
import hmac
import os

TTL_S = 30 * 60
SKEW_S = 60  # tolerated clock difference for a token that looks issued "in the future"
MIN_KEY_LEN = 16


class TokenKeyMissing(RuntimeError):
    pass


def key() -> bytes:
    raw = os.environ.get("ATLAS_AD_TOKEN_KEY", "")
    if len(raw) < MIN_KEY_LEN:
        raise TokenKeyMissing(f"ATLAS_AD_TOKEN_KEY is not set (min {MIN_KEY_LEN} characters)")
    return raw.encode()


def _mac(placement_id: int, page: str, slot: str, issued_at: int, hold_id: str) -> str:
    msg = f"{hold_id}|{placement_id}|{page.strip('/').lower()}|{slot}|{issued_at}".encode()
    return hmac.new(key(), msg, hashlib.sha256).hexdigest()


def sign(placement_id: int, page: str, slot: str, issued_at: int, hold_id: str) -> str:
    return _mac(placement_id, page, slot, issued_at, hold_id)


def verify(
    placement_id: int, page: str, slot: str, issued_at: int, hold_id: str, token: str, now: int
) -> bool:
    """False for any problem, including a missing key: an unverifiable beacon counts nothing."""
    try:
        expected = _mac(placement_id, page, slot, issued_at, hold_id)
    except TokenKeyMissing:
        return False
    age = now - issued_at
    if not (-SKEW_S <= age <= TTL_S):
        return False
    return hmac.compare_digest(expected, token or "")
