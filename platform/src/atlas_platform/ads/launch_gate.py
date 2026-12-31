"""The data half of the public-launch gate, read from live data (Plan 3 Task 6).

These are checks 1-3 of deploy/launch_check.sh with the SAME queries and minimums; the script
stays the authority at deploy time (it also checks provenance, the performance gate and
messaging, which are not database facts). Keep the two in step.
"""

from datetime import datetime

import psycopg

PILOT_MIN = 5
# "Today" for a placement is the IST calendar day, as in the portal status and funnel (migration 0037). current_date would be the
# session time zone's day: on a UTC database it is still yesterday between 00:00 and 05:30 IST. %(at)s is None in production
# (now() is used) and a fixed instant in tests.
# Only a placement on a page a visitor can reach counts: a locality page in the current area hierarchy.
REACHABLE = " and ads.is_locality_page(p.page_path)"
IST_TODAY = "(coalesce(%(at)s::timestamptz, now()) AT TIME ZONE 'Asia/Kolkata')::date"
CHECKS = (
    (
        "pilot_advertisers",
        "Pilot advertisers with an approved, verified ad on a live placement",
        (
            "select count(*) from (select a.id from ads.advertiser a"
            " join ads.ad d on d.advertiser_id = a.id and d.status = 'approved'"
            " and ads.is_verified(d.kind, d.rera_project_no, d.agent_verified_at)"
            " join ads.placement p on p.ad_id = d.id and p.during @> "
            + IST_TODAY
            + REACHABLE
            + " where a.status = 'active'"
            " group by a.id) x"
        ),
        PILOT_MIN,
    ),
    (
        "verified_lead",
        "Verified lead recorded through the trusted path",
        "select count(*) from ads.ad_event where event_type = 'lead_submitted'",
        1,
    ),
    (
        "measurement_active",
        "Viewable impressions in the last 7 days",
        (
            "select count(*) from ads.ad_event where event_type = 'impression'"
            " and minute_bucket > now() - interval '7 days'"
        ),
        1,
    ),
)


def checks(conn: psycopg.Connection, at: datetime | None = None) -> list[dict]:
    out = []
    for key, label, query, need in CHECKS:
        value = conn.execute(query, {"at": at}).fetchone()[0]
        out.append({"id": key, "label": label, "value": value, "need": need, "ok": value >= need})
    return out


def ready(conn: psycopg.Connection) -> bool:
    return all(c["ok"] for c in checks(conn))
