"""A connection for ad endpoints that never turns a database failure into a page failure."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from fastapi import FastAPI, Request

from atlas_platform.api import routes

log = logging.getLogger("atlas.ads")


@contextmanager
def app_conn(app: FastAPI) -> Iterator[psycopg.Connection]:
    """Yield a connection from the app's own factory (the bounded API pool); errors propagate to
    the caller, which degrades to placeholders. Exactly one connection is held at a time."""
    factory = app.dependency_overrides.get(routes.get_conn, routes.get_conn)
    gen = factory()
    conn = next(gen)
    try:
        yield conn
    finally:
        gen.close()


def ad_conn(request: Request):
    return app_conn(request.app)


@contextmanager
def writable(conn: psycopg.Connection) -> Iterator[None]:
    """The API pool is read-only by default. On an autocommit connection run the body in its own
    transaction with read-only switched off for that transaction only (SET LOCAL as the first
    statement); it reverts at COMMIT, so nothing leaks to the next request on a pooled
    connection. Callers only ever invoke SECURITY DEFINER functions the public role may execute."""
    if conn.autocommit:
        with conn.transaction():
            conn.execute("SET LOCAL transaction_read_only = off")
            yield
    else:
        yield
