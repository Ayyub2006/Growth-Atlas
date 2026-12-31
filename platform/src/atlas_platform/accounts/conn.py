"""Request-scoped connection for account endpoints: the app's bounded pool, one connection at a
time, writable for this transaction only, with the PII key set transaction-locally."""

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from fastapi import Request

from atlas_platform.accounts import keys
from atlas_platform.api import routes


@contextmanager
def account_conn(request: Request) -> Iterator[psycopg.Connection]:
    key = keys.pii_key()  # raises AccountsKeyMissing before any connection is taken
    factory = request.app.dependency_overrides.get(routes.get_conn, routes.get_conn)
    gen = factory()
    conn = next(gen)
    try:
        if conn.autocommit:
            # the API pool is read-only by default; SET LOCAL reverts at COMMIT, so nothing leaks
            # to the next request on a pooled connection
            with conn.transaction():
                conn.execute("SET LOCAL transaction_read_only = off")
                conn.execute("SELECT set_config('atlas.pii_key', %s, true)", (key,))
                yield conn
        else:
            conn.execute("SELECT set_config('atlas.pii_key', %s, true)", (key,))
            yield conn
    finally:
        gen.close()
