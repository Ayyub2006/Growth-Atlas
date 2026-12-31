"""Outbox delivery. The caller owns the transaction (delivery is at-least-once: a crash between a
send and the commit sends that message again). A failure keeps the message, counts the attempt and
records only the exception class, never the message text (it may hold the address)."""

import logging

import psycopg

from atlas_platform.accounts.transport import OutMail, Transport

log = logging.getLogger("atlas.accounts")


def deliver_pending(conn: psycopg.Connection, transport: Transport, limit: int = 50) -> int:
    rows = conn.execute(
        "SELECT id, to_addr, subject, body, headers, channel FROM accounts.outbox_take(%s)",
        (limit,),
    ).fetchall()
    sent = 0
    for mail_id, to, subject, body, headers, channel in rows:
        try:
            provider_id = transport.send(
                OutMail(mail_id, to, subject, body, headers or {}, channel)
            )
        except Exception as exc:  # noqa: BLE001 - any transport failure is retried, not fatal
            conn.execute("SELECT accounts.outbox_fail(%s, %s)", (mail_id, type(exc).__name__))
            log.warning("outbox %s not delivered: %s", mail_id, type(exc).__name__)
        else:
            if provider_id:  # "accepted" only: a receipt needs the signed delivered webhook
                conn.execute(
                    "SELECT accounts.outbox_provider(%s, 'mailgun', %s)", (mail_id, provider_id)
                )
            conn.execute("SELECT accounts.outbox_done(%s)", (mail_id,))
            sent += 1
    return sent
