"""The data-public switch. Read per request (not at import) so it can flip with a restart and tests can set it."""

import os


def commercial_live() -> bool:
    return os.environ.get("COMMERCIAL_LIVE", "").lower() == "true"
