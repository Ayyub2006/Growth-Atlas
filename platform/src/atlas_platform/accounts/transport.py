"""Mail transports: `file` (dev folder, the default) and `mailgun` (ATLAS_MAIL_TRANSPORT=mailgun,
see mailgun.py). Anything else, or an incomplete Mailgun setup, fails loudly instead of sending."""

import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class OutMail:
    id: int
    to: str
    subject: str
    body: str
    headers: dict = field(default_factory=dict)
    channel: str = "email"  # 'email' | 'sms'; the stub transport handles both


class Transport(Protocol):
    def send(self, mail: OutMail) -> str | None:
        """Returns the provider's message id when there is one (the file transport has none)."""
        ...


class FileTransport:
    """Dev transport: one 0600 text file per message in a 0700 folder. Never logs the address."""

    def __init__(self, directory: Path):
        self.directory = Path(directory)

    def send(self, mail: OutMail) -> None:
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = self.directory / f"{mail.channel}-{mail.id}.txt"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            extra = "".join(f"{k}: {v}\n" for k, v in mail.headers.items())
            fh.write(f"To: {mail.to}\nSubject: {mail.subject}\n{extra}\n{mail.body}\n")


def get_transport() -> Transport:
    name = os.environ.get("ATLAS_MAIL_TRANSPORT", "file")
    if name == "mailgun":
        from atlas_platform.accounts.mailgun import MailgunTransport

        return MailgunTransport.from_env()
    if name != "file":
        raise ValueError(f"no such mail transport (got {name!r}); use 'file' or 'mailgun'")
    default = Path(tempfile.gettempdir()) / "atlas-mail-dev"
    return FileTransport(Path(os.environ.get("ATLAS_MAIL_DEV_DIR", default)))
