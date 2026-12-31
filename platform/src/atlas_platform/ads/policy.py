"""Creative policy and kill switches. The rules live in the database (ads.banned_claim, the
ads.ad_guard trigger, ads.set_kill) so no code path can bypass them; this module is the thin
Python surface used by the admin portal and tests."""

import psycopg


def violations(conn: psycopg.Connection, headline: str | None, body: str | None) -> list[str]:
    """Labels of banned claims found in the creative text (empty = clean)."""
    return conn.execute("SELECT ads.policy_violations(%s, %s)", (headline, body)).fetchone()[0]


def kill(
    conn: psycopg.Connection, scope: str, target_id: int, on: bool, *, reason: str, actor: str
) -> None:
    """Flip a kill switch for an ad, advertiser, placement or line item. Audited; needs an actor."""
    conn.execute("SELECT ads.set_kill(%s, %s, %s, %s, %s)", (scope, target_id, on, reason, actor))
