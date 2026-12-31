"""Mailgun email transport (HTTP API). Selected by ATLAS_MAIL_TRANSPORT=mailgun.

Fails closed: a missing or invalid setting raises MailgunConfigError naming the VARIABLE (never a
value), and there is no fallback to the file transport. A provider 200 only means "accepted": the
message id is returned so the outbox can match the signed `delivered` webhook, which alone becomes a
delivery receipt. Error text never carries the address or the provider's response body.
"""

import os
import time
from collections.abc import Callable

import httpx

from atlas_platform.accounts.transport import OutMail

REGIONS = {"us": "https://api.mailgun.net", "eu": "https://api.eu.mailgun.net"}
ATTEMPTS = 3  # per outbox pass; the outbox worker retries the message itself up to 5 passes
BACKOFF_S = 1.0  # doubles: 1 s, 2 s
TIMEOUT_S = 15.0


class MailgunConfigError(ValueError):
    """Misconfigured Mailgun settings; the message names variables only."""


class MailgunSendError(RuntimeError):
    """The send failed; carries a status code or class name, never the address or response body."""


def require_signing_key() -> str:
    key = os.environ.get("MAILGUN_WEBHOOK_SIGNING_KEY", "")
    if not key:
        raise MailgunConfigError("MAILGUN_WEBHOOK_SIGNING_KEY is not set")
    return key


class MailgunTransport:
    def __init__(
        self,
        api_key: str,
        domain: str,
        sender: str,
        region: str = "us",
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        if region not in REGIONS:
            raise MailgunConfigError("MAILGUN_REGION must be 'us' or 'eu'")
        self._key, self._domain, self._from = api_key, domain, sender
        self._url = f"{REGIONS[region]}/v3/{domain}/messages"
        self._client = client or httpx.Client(timeout=TIMEOUT_S)
        self._sleep = sleep

    @classmethod
    def from_env(cls) -> "MailgunTransport":
        env = {
            k: os.environ.get(k, "") for k in ("MAILGUN_API_KEY", "MAILGUN_DOMAIN", "MAILGUN_FROM")
        }
        missing = [k for k, v in env.items() if not v]
        if missing:
            raise MailgunConfigError(
                f"ATLAS_MAIL_TRANSPORT=mailgun but not set: {', '.join(missing)}"
            )
        return cls(
            env["MAILGUN_API_KEY"],
            env["MAILGUN_DOMAIN"],
            env["MAILGUN_FROM"],
            region=os.environ.get("MAILGUN_REGION", "us") or "us",
        )

    def send(self, mail: OutMail) -> str:
        """Returns the Mailgun message id (no angle brackets)."""
        if mail.channel != "email":
            raise MailgunSendError(f"no provider for channel {mail.channel!r} (sms is not built)")
        form = {
            "from": self._from,
            "to": mail.to,
            "subject": mail.subject,
            "text": mail.body,
            "v:atlas_outbox_id": str(mail.id),
        }
        form.update({f"h:{name}": value for name, value in mail.headers.items()})
        for attempt in range(ATTEMPTS):
            try:
                resp = self._client.post(self._url, data=form, auth=("api", self._key))
            except httpx.TransportError as exc:
                failure = type(exc).__name__
            else:
                if resp.status_code == 200:
                    return self._message_id(resp)
                if resp.status_code != 429 and resp.status_code < 500:
                    raise MailgunSendError(f"mailgun rejected the message: HTTP {resp.status_code}")
                failure = f"HTTP {resp.status_code}"
            if attempt < ATTEMPTS - 1:
                self._sleep(BACKOFF_S * 2**attempt)
        raise MailgunSendError(f"mailgun unavailable after {ATTEMPTS} attempts: {failure}")

    @staticmethod
    def _message_id(resp: httpx.Response) -> str:
        try:
            mid = str(resp.json().get("id", "")).strip().strip("<>")
        except (ValueError, AttributeError):
            mid = ""
        if not mid:
            raise MailgunSendError("mailgun answered 200 without a message id")
        return mid
