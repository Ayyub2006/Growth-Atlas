"""The ad-delivery hook (Task 7b): what an advertiser may be matched on, never who.

`audience_for(conn, session)` takes the visitor's account-session cookie value and returns
`{"areas": [...], "ptypes": [...], "city": ..., "state": ...}` only while consent (b) is active,
otherwise None. It is a read: it does not rotate or extend the session. The result carries no id,
email, phone or coordinates, and the delivery engine must treat it as unshareable with advertisers.
A response that depends on it is per-visitor, so it must be `Cache-Control: private`.
"""

import psycopg

from atlas_platform.accounts import keys


def audience_for(conn: psycopg.Connection, session: str | None) -> dict | None:
    if not session or len(session) > 128:
        return None
    row = conn.execute(
        "SELECT accounts.audience_for_session(%s)", (keys.hash_token(session),)
    ).fetchone()
    return row[0] if row else None
