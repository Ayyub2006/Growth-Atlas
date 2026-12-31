"""Password hashing and the password policy. argon2id, parameters from argon2-cffi's RFC 9106 low-memory profile."""

import re

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

MIN_LEN, MAX_LEN = 10, 128
_HASHER = PasswordHasher(time_cost=3, memory_cost=64 * 1024, parallelism=2)
# the most-used passwords that still meet a length rule; a short list, not a breach corpus (ponytail: swap for a k-anonymity breach check when the site has real signups)
_COMMON = frozenset(
    [
        "1234567890",
        "0123456789",
        "12345678910",
        "password12",
        "password123",
        "password1234",
        "passw0rd123",
        "qwertyuiop",
        "qwerty12345",
        "qwerty123456",
        "iloveyou123",
        "welcome123",
        "welcome1234",
        "admin12345",
        "administrator",
        "letmein1234",
        "changeme123",
        "growthatlas",
        "atlas123456",
        "abc1234567",
        "1q2w3e4r5t",
        "1qaz2wsx3edc",
        "0987654321",
        "9876543210",
        "11111111111",
        "00000000000",
        "aaaaaaaaaa",
        "zxcvbnm123",
    ]
)
# a hash to check against when the address is unknown, so a miss costs the same time as a wrong password
DUMMY_HASH = _HASHER.hash("not-a-real-password-for-timing-only")


def hash_password(password: str) -> str:
    return _HASHER.hash(password)


def verify_password(stored: str | None, password: str) -> bool:
    """True when `password` matches `stored`. A missing hash still burns one verification so the timing does not reveal it."""
    try:
        return _HASHER.verify(stored or DUMMY_HASH, password) and stored is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(stored: str) -> bool:
    return _HASHER.check_needs_rehash(stored)


def policy_error(email: str, password: str) -> str | None:
    """None when the password is acceptable, else a short reason shown to the person."""
    if len(password) < MIN_LEN:
        return f"Use at least {MIN_LEN} characters."
    if len(password) > MAX_LEN:
        return f"Use at most {MAX_LEN} characters."
    low = password.lower()
    local = email.split("@")[0].lower()
    if low in _COMMON or (len(local) >= 4 and local in low) or re.fullmatch(r"(.)\1+", password):
        return "That password is too easy to guess. Pick something longer or less common."
    if len(set(password)) < 5:
        return "Use a wider mix of characters."
    return None
