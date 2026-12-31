"""Weekly teaser: headlines about the areas an account saved, never a price.

Inputs come from the `published` views (accounts.weekly_changes): pages whose stored numbers
changed and projects first seen since opt-in. Nothing is built for an account that has not
completed the double opt-in, and nothing is sent when nothing changed.
"""

import re
from dataclasses import dataclass, field

import psycopg
from psycopg.types.json import Jsonb

from atlas_platform.accounts import links

PRICE = re.compile(r"₹|\d\s*/\s*sq\s*ft", re.IGNORECASE)
SUBJECT = "Realty Atlas: updates in your saved areas"
MAX_TITLE = 80


@dataclass(frozen=True)
class Email:
    """A message for an account; the address is resolved only inside the database at delivery."""

    account_id: int
    kind: str
    subject: str
    body: str
    items: tuple[tuple[str, str], ...] = ()  # (kind, ref) pairs this message tells the account
    headers: dict = field(default_factory=dict)  # RFC 8058 one-click unsubscribe


def _headline_title(title: str | None) -> str:
    """A project name is third-party text: collapse whitespace, cap it, never let a price through."""
    clean = " ".join((title or "").split())[:MAX_TITLE]
    return "a new project" if not clean or PRICE.search(clean) else clean


def _render(account_id: int, rows: list[tuple]) -> Email:
    lines: list[str] = []
    current = None
    for kind, path, area_name, title, _ref in rows:
        if path != current:
            current = path
            lines += ["", area_name, f"  {links.page_url(path)}"]
        if kind == "page":
            lines.append("  - The area page has new figures.")
        else:
            lines.append(f"  - New project registered: {_headline_title(title)}")
    body = "\n".join(
        ["Here is what changed in the areas you saved:", *lines, "", "-" * 20]
        + [f"Stop these emails (opens a confirmation page): {links.unsubscribe_url(account_id)}"]
    )
    if PRICE.search(SUBJECT + body):
        raise ValueError("a teaser must not carry price numbers")  # defence in depth
    url = links.unsubscribe_url(account_id)
    headers = {
        "List-Unsubscribe": f"<{url}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }
    return Email(account_id, "weekly", SUBJECT, body, tuple((r[0], r[4]) for r in rows), headers)


def build_weekly(conn: psycopg.Connection, account_id: int) -> list[Email]:
    """Pure read: one email, or none. `enqueue_weekly` records what was told."""
    rows = conn.execute(
        "SELECT kind, path, area_name, title, ref FROM accounts.weekly_changes(%s)", (account_id,)
    ).fetchall()
    return [_render(account_id, rows)] if rows else []


def enqueue_weekly(conn: psycopg.Connection) -> int:
    """Queue the teaser for every opted-in account with news; returns messages queued."""
    ids = [r[0] for r in conn.execute("SELECT accounts.digest_accounts()").fetchall()]
    queued = 0
    for account_id in ids:
        for mail in build_weekly(conn, account_id):
            conn.execute(
                "SELECT accounts.outbox_add(%s, %s, %s, %s, %s)",
                (account_id, mail.kind, mail.subject, mail.body, Jsonb(mail.headers)),
            )
            for kind, ref in mail.items:
                conn.execute("SELECT accounts.digest_mark(%s, %s, %s)", (account_id, kind, ref))
            queued += 1
    return queued


def enqueue_sms_marketing(conn: psycopg.Connection, account_id: int, text: str) -> bool:
    """Queue a marketing SMS/WhatsApp message; False (nothing queued) unless the account has a
    verified phone AND an active phone_alerts consent. The database makes that decision."""
    row = conn.execute("SELECT accounts.sms_marketing_add(%s, %s)", (account_id, text)).fetchone()
    return row[0] is not None
