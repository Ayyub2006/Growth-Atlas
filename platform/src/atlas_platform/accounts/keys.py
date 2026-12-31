"""Keys and token hashing. The key is ATLAS_PII_KEY (same pattern as the vault's atlas.pii_key):
it lives in the API/jobs environment, is handed to Postgres per transaction, never stored."""

import hashlib
import hmac
import os
import secrets

MIN_KEY_LEN = 16


class AccountsKeyMissing(RuntimeError):
    pass


def pii_key() -> str:
    key = os.environ.get("ATLAS_PII_KEY", "")
    if len(key) < MIN_KEY_LEN:
        raise AccountsKeyMissing(f"ATLAS_PII_KEY is not set (min {MIN_KEY_LEN} characters)")
    return key


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(raw: str) -> bytes:
    """Tokens are stored only as SHA-256: they are 256-bit random, so no salt or KDF is needed."""
    return hashlib.sha256(raw.encode()).digest()


def keyed(label: str, value: str) -> str:
    """Hex HMAC-SHA256 of `label|value`; the label keeps the uses of the one key separate."""
    return hmac.new(pii_key().encode(), f"{label}|{value}".encode(), hashlib.sha256).hexdigest()


def ip_hash(ip: str) -> bytes:
    return bytes.fromhex(keyed("ip", ip))
