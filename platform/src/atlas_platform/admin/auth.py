"""Admin credentials: argon2 passwords, encrypted TOTP secrets, per-admin DB roles (Plan 2 Task 4).

The per-admin DB role password is generated here, written ONLY to the env file (mode 0600) as
ADMIN_DB_PW_<NAME>, and never printed or logged. It is sent to Postgres as a SCRAM hash, so the
plaintext does not appear in server logs either.
"""

import os
import re
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

import psycopg
import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet
from psycopg import sql

NAME_RE = re.compile(r"^[a-z][a-z0-9]{1,24}$")
MIN_PASSWORD_LEN = 12
TOTP_STEP_S = 30
TOTP_WINDOW = 1  # a code is accepted one step either side of now, no more
ISSUER = "Realty Atlas Admin"
_hasher = PasswordHasher()
# Verified for unknown users so that "no such user" costs the same as "wrong password".
_DUMMY_HASH = _hasher.hash("not-a-real-password")


@dataclass(frozen=True)
class Admin:
    """The signed-in admin of a request."""

    name: str
    db_role: str
    csrf_token: str


def env_var(name: str) -> str:
    return f"ADMIN_DB_PW_{name.upper()}"


def role_for(name: str) -> str:
    return f"admin_{name}"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def check_password(stored_hash: str | None, password: str) -> bool:
    try:
        _hasher.verify(stored_hash or _DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return stored_hash is not None


def encrypt_secret(totp_key: str, secret: str) -> bytes:
    return Fernet(totp_key.encode()).encrypt(secret.encode())


def decrypt_secret(totp_key: str, token: bytes) -> str:
    return Fernet(totp_key.encode()).decrypt(bytes(token)).decode()


def matching_totp_step(secret: str, code: str, now: float | None = None) -> int | None:
    """The step of `code` within +/-1 step of now, or None. The caller rejects reused steps."""
    current = int((time.time() if now is None else now) // TOTP_STEP_S)
    totp = pyotp.TOTP(secret, interval=TOTP_STEP_S)
    for step in range(current - TOTP_WINDOW, current + TOTP_WINDOW + 1):
        if secrets.compare_digest(totp.at(step * TOTP_STEP_S), code.strip()):
            return step
    return None


def _read_env_lines(path: Path) -> list[str]:
    return path.read_text().splitlines() if path.exists() else []


def db_password(name: str, env_file: Path | None) -> str | None:
    """The admin's DB role password: the process env first, then the env file. Never logged."""
    key = env_var(name)
    if os.environ.get(key):
        return os.environ[key]
    if env_file is None:
        return None
    for line in _read_env_lines(Path(env_file)):
        if line.startswith(key + "="):
            return line.split("=", 1)[1]
    return None


def store_db_password(env_file: Path, name: str, password: str) -> None:
    """Write or replace ADMIN_DB_PW_<NAME> in the env file (0600, atomic)."""
    path = Path(env_file)
    key = env_var(name)
    lines = [ln for ln in _read_env_lines(path) if not ln.startswith(key + "=")]
    lines.append(f"{key}={password}")
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    os.chmod(tmp, 0o600)
    tmp.replace(path)


def _scram(conn: psycopg.Connection, role: str, password: str) -> str:
    return conn.pgconn.encrypt_password(password.encode(), role.encode()).decode()


def create_admin(
    conn: psycopg.Connection, name: str, password: str, env_file: Path, totp_key: str
) -> str:
    """Create the admin, their DB role and TOTP secret; return the TOTP provisioning URI.

    The URI is the only secret returned and is meant to be shown once. The DB role password goes
    to the env file only. Run as a role that can CREATE ROLE (the migration owner).
    """
    if not NAME_RE.match(name):
        raise ValueError("name must be 2-25 lowercase letters or digits, starting with a letter")
    if len(password) < MIN_PASSWORD_LEN:
        raise ValueError(f"password must be at least {MIN_PASSWORD_LEN} characters")
    if conn.execute("SELECT 1 FROM admin_user WHERE name=%s", (name,)).fetchone():
        raise ValueError(f"admin {name!r} already exists")
    role, db_pw = role_for(name), secrets.token_urlsafe(32)
    store_db_password(env_file, name, db_pw)
    scram = _scram(conn, role, db_pw)
    if conn.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone():
        stmt = sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}")
    else:
        stmt = sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} IN ROLE atlas_admin")
    conn.execute(stmt.format(sql.Identifier(role), sql.Literal(scram)))
    conn.execute(sql.SQL("GRANT atlas_admin TO {}").format(sql.Identifier(role)))
    secret = pyotp.random_base32()
    conn.execute(
        "INSERT INTO admin_user(name, pw_hash, totp_secret_enc, db_role) VALUES (%s,%s,%s,%s)",
        (name, hash_password(password), encrypt_secret(totp_key, secret), role),
    )
    return pyotp.TOTP(secret, interval=TOTP_STEP_S).provisioning_uri(name=name, issuer_name=ISSUER)
