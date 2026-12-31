"""Optional email for critical alerts, from the machine itself. Off unless every ALERT_* setting is present in the environment.

The password is read from the environment only (the user puts it in .env); it is never logged, repr'd or put in a plist.
"""

from __future__ import annotations

import smtplib
import ssl
from collections.abc import Mapping
from email.message import EmailMessage

REQUIRED = (
    "ALERT_SMTP_HOST",
    "ALERT_SMTP_PORT",
    "ALERT_SMTP_USER",
    "ALERT_SMTP_PASSWORD",
    "ALERT_EMAIL_TO",
    "ALERT_EMAIL_FROM",
)
TIMEOUT = 30


class SmtpNotifier:
    def __init__(self, host: str, port: int, user: str, password: str, recipient: str, sender: str):
        self.host, self.port, self.user, self.recipient, self.sender = (
            host,
            port,
            user,
            recipient,
            sender,
        )
        self._password = password

    def __repr__(self) -> str:
        return f"SmtpNotifier(host={self.host!r}, to={self.recipient!r})"

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> SmtpNotifier | None:
        if not all(env.get(key) for key in REQUIRED):
            return None
        return cls(
            env["ALERT_SMTP_HOST"], int(env["ALERT_SMTP_PORT"]), env["ALERT_SMTP_USER"], env["ALERT_SMTP_PASSWORD"],
            env["ALERT_EMAIL_TO"], env["ALERT_EMAIL_FROM"],
        )  # fmt: skip

    def __call__(self, title: str, text: str) -> None:
        message = EmailMessage()
        message["To"], message["From"], message["Subject"] = self.recipient, self.sender, title
        message.set_content(text)
        with smtplib.SMTP_SSL(
            self.host, self.port, timeout=TIMEOUT, context=ssl.create_default_context()
        ) as smtp:  # verifies the server certificate and host name
            smtp.login(self.user, self._password)
            smtp.send_message(message)
