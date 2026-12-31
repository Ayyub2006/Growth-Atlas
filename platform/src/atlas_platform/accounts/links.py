"""Links that go into emails. The unsubscribe link is signed, so it needs no login."""

import hmac
import os

from atlas_platform.accounts import keys

SIG_LEN = 64


def base_url() -> str:
    return os.environ.get("ATLAS_PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/")


def verify_url(raw_token: str) -> str:
    return f"{base_url()}/api/v1/me/verify?t={raw_token}"


def confirm_url(raw_token: str) -> str:
    return f"{base_url()}/api/v1/me/alerts/confirm?t={raw_token}"


def page_url(path: str) -> str:
    return f"{base_url()}/{path.strip('/')}"


def unsubscribe_path(account_id: int) -> str:
    return f"/api/v1/me/unsubscribe?a={account_id}&s={keys.keyed('unsub', str(account_id))}"


def unsubscribe_url(account_id: int) -> str:
    return base_url() + unsubscribe_path(account_id)


def unsubscribe_valid(account_id: int, sig: str) -> bool:
    return hmac.compare_digest(keys.keyed("unsub", str(account_id)), sig)
