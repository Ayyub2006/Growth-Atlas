"""Database connection helper."""

import os

import psycopg


def connect(dsn: str | None = None, **kwargs) -> psycopg.Connection:
    """Open a connection; defaults to DATABASE_URL."""
    return psycopg.connect(dsn or os.environ["DATABASE_URL"], **kwargs)
