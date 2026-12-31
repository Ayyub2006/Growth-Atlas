"""Jobs entry: `python -m atlas_platform.accounts {weekly|deliver|purge}` (DATABASE_URL, ATLAS_PII_KEY)."""

import logging
import sys

from atlas_platform import db
from atlas_platform.accounts import alerts, keys, outbox, transport

log = logging.getLogger("atlas.accounts")


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else ""
    if cmd not in {"weekly", "deliver", "purge"}:
        print("usage: python -m atlas_platform.accounts {weekly|deliver|purge}", file=sys.stderr)
        return 2
    logging.basicConfig(level=logging.INFO)
    with db.connect() as conn:
        conn.execute("SELECT set_config('atlas.pii_key', %s, false)", (keys.pii_key(),))
        if cmd == "weekly":
            log.info("weekly teasers queued: %s", alerts.enqueue_weekly(conn))
        if cmd in {"weekly", "deliver"}:
            log.info(
                "messages delivered: %s", outbox.deliver_pending(conn, transport.get_transport())
            )
        if cmd == "purge":
            log.info(
                "stale accounts purged: %s",
                conn.execute("SELECT accounts.purge_stale()").fetchone()[0],
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
