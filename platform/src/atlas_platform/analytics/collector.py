"""Turn one validated batch into stored rows (Plan 3 Task 7c). The raw IP is used in memory only:
for the GeoIP lookup (city/state) and the daily keyed hash; it is never written anywhere.

Identity per request:
- DNT / Sec-GPC: aggregated AT INGEST. Nothing is inserted into analytics.event; each event only
  increments an hourly count per (page, event type, device class, coarse city). No id, referrer,
  user agent, query text or fine timestamp is kept, and the count is events, never visitors.
- No consent: the cookieless daily id, `anon_id` (unique visitors per DAY).
- Consent (cookie): also a persistent id, stored as a hash of the consent cookie's value.
- Signed in with ad_interest consent (and no DNT/GPC): linked to the account, and the accounts
  interest profile is fed through accounts.interest_bump.
"""

from datetime import UTC, datetime

import psycopg
from psycopg.types.json import Jsonb

from atlas_platform.accounts import geoip, keys
from atlas_platform.analytics import enrich, identity, redact
from atlas_platform.analytics.model import Batch

# Interest weight per event (accounts.interest_bump adds it to a decaying score).
AREA_WEIGHT = {"page_view": 0.5, "locality_select": 1.0, "project_open": 1.5, "compare_add": 1.5,
               "save_area": 2.0}  # fmt: skip
SESSION_MAX = 128


def now_utc() -> datetime:
    return datetime.now(UTC)


def _row(e, base: dict, moment: datetime) -> dict:
    metric = e.ms if e.ms is not None else e.pct if e.pct is not None else e.value
    return base | {
        "received_at": moment.isoformat(),
        "event_type": e.type,
        "page_path": e.path,
        "area_path": e.area,
        "project": e.project,
        "search_query": redact.query(e.q) if e.type == "search" else None,
        "results": e.n,
        "metric": metric,
        "vital": e.name,
        "props": e.props,
    }


def _interest(conn: psycopg.Connection, account_id: int, e) -> None:
    bumps = []
    if e.area and e.type in AREA_WEIGHT:
        bumps.append(("area", e.area, AREA_WEIGHT[e.type]))
    if e.type == "budget_lens_use":
        for kind, prop in (("ptype", "ptype"), ("budget", "budget")):
            if prop in e.props:
                bumps.append((kind, e.props[prop], 1.0))
    for kind, key, weight in bumps:
        conn.execute(
            "SELECT accounts.interest_bump(%s, %s, %s, %s)", (account_id, kind, key, weight)
        )


def _account(conn: psycopg.Connection, session: str | None) -> int | None:
    if not session or len(session) > SESSION_MAX:
        return None
    return conn.execute(
        "SELECT analytics.account_for_session(%s)", (keys.hash_token(session),)
    ).fetchone()[0]


def record(
    conn: psycopg.Connection,
    batch: Batch,
    *,
    ip: str | None,
    user_agent: str | None,
    host: str,
    do_not_track: bool,
    session: str | None,
) -> int:
    """Store the batch (one INSERT); returns the rows stored. Caller owns the transaction."""
    moment = now_utc()
    client = enrich.classify(user_agent)
    if do_not_track:
        return _count_dnt(conn, batch, client, ip, moment)
    account_id = None
    salt = conn.execute("SELECT analytics.salt_for(%s)", (identity.ist_day(moment),)).fetchone()[0]
    anon = identity.anon_id(salt, ip or "", user_agent or "", host)
    vhash = identity.visitor_hash(batch.vid) if batch.consent == "granted" else None
    consent = "granted" if vhash else "none"
    if not client.is_bot:
        account_id = _account(conn, session)
    place = None if client.is_bot or not ip else geoip.lookup(ip)
    utm = batch.utm
    base = {
        "day": identity.ist_day(moment).isoformat(),
        "anon_id": anon,
        "visitor_hash": vhash.hex() if vhash else None,
        "account_id": account_id,
        "consent": consent,
        "device": client.device, "browser": client.browser, "os": client.os,
        "referrer_domain": enrich.referrer_domain(batch.ref, host),
        "utm_source": enrich.clean_utm(utm.source) if utm else None,
        "utm_medium": enrich.clean_utm(utm.medium) if utm else None,
        "utm_campaign": enrich.clean_utm(utm.campaign) if utm else None,
        "city": place.city if place else None,
        "state": place.state if place else None,
        "is_bot": client.is_bot,
    }  # fmt: skip
    rows = [_row(e, base, moment) for e in batch.events]
    stored = conn.execute("SELECT analytics.ingest(%s)", (Jsonb(rows),)).fetchone()[0]
    if account_id is not None:
        for e in batch.events:
            _interest(conn, account_id, e)
    return stored


def _count_dnt(conn, batch: Batch, client: enrich.Client, ip: str | None, moment: datetime) -> int:
    if client.is_bot:  # a crawler is not a visit, in either tier
        return 0
    place = geoip.lookup(ip) if ip else None
    rows = [
        {
            "received_at": moment.isoformat(), "page_path": e.path, "event_type": e.type,
            "device": client.device, "city": place.city if place else None,
        }
        for e in batch.events
    ]  # fmt: skip
    return conn.execute("SELECT analytics.count_dnt(%s)", (Jsonb(rows),)).fetchone()[0]


def forget(conn: psycopg.Connection, vid: str) -> int:
    """Delete every event stored under this consent-cookie id (the visitor withdrew consent)."""
    vhash = identity.visitor_hash(vid)
    if vhash is None:
        return 0
    return conn.execute("SELECT analytics.forget_visitor(%s)", (vhash,)).fetchone()[0]
