"""Ads reporting (Plan 3 A6): per placement and creative, each funnel stage as its own count.

eligible       candidates that passed killed + targeting checks in a serve decision
               (served + lost_rotation + capped + paced + excluded)
served         decisions that showed the creative
reserved       short-lived holds taken at decision time (expire unused, or commit)
measurable     valid-token impression beacons (a client that measured the slot), once per
               session + placement + minute
viewable       stored impressions: >= 50% visible for >= 1 s (client reported, token signed)
committed      the same impressions as counted against the hard caps (a viewable beacon
               commits a hold; an impression past the cap is never stored)
open, form_start, verified_lead   stored events (leads come only from the trusted server path)

Every row carries pilot_client_reported_viewability=True: visibility is measured in the visitor's
browser. No forecast before 4 weeks of viewable data. Days are IST calendar days.
"""

import csv
import io
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal

import psycopg

from atlas_platform.ads import pacing, pricing

IST = timedelta(hours=5, minutes=30)
FORECAST_MIN_DAYS = 28
ELIGIBLE_REASONS = ("served", "lost_rotation", "capped", "paced", "excluded")
COLUMNS = (
    "day_from", "day_to", "page_path", "slot", "placement_id", "ad_id", "advertiser_id",
    "advertiser", "headline", "line_item_id", "pricing_model", "rate_inr", "eligible", "served",
    "reserved", "measurable", "viewable", "committed", "open", "form_start", "verified_lead", "ctr", "cost_inr",
    "line_item_cost_inr", "cost_per_lead_inr", "goal", "expected_to_date", "pacing_status", "under_delivering",
    "pilot_client_reported_viewability",
)  # fmt: skip


def _bounds(day_from: date, day_to: date):
    start = datetime.combine(day_from, datetime.min.time()) - IST
    end = datetime.combine(day_to + timedelta(days=1), datetime.min.time()) - IST
    return start.replace(tzinfo=UTC), end.replace(tzinfo=UTC)


def _placements(conn, day_from, day_to, advertiser_id, page_path):
    q = (
        "SELECT p.id, p.page_path, p.slot, p.ad_id, a.headline, adv.id, adv.name, li.id,"
        " coalesce(li.pricing_model, 'flat'), li.rate_inr, li.goal_impressions,"
        " lower(coalesce(li.flight, p.during)), upper(coalesce(li.flight, p.during)),"
        " lower(p.during), upper(p.during)"
        " FROM ads.placement p JOIN ads.ad a ON a.id = p.ad_id"
        " JOIN ads.advertiser adv ON adv.id = a.advertiser_id"
        " LEFT JOIN ads.line_item li ON li.id = p.line_item_id"
        " WHERE p.during && daterange(%s, %s) AND (%s::bigint IS NULL OR adv.id = %s)"
        " AND (%s::text IS NULL OR p.page_path = %s) ORDER BY p.page_path, p.slot, p.id"
    )
    args = (
        day_from,
        day_to + timedelta(days=1),
        advertiser_id,
        advertiser_id,
        page_path,
        page_path,
    )
    return conn.execute(q, args).fetchall()


def allocate(total: Decimal | None, weights: dict) -> dict:
    """Split `total` (INR, to the paisa) across the keys in proportion to `weights` with the
    largest-remainder rule, so the parts always sum to the total exactly. All-zero weights split
    equally; remainder ties go to the lowest key."""
    if total is None:
        return dict.fromkeys(weights)
    paise = int((Decimal(total) * 100).to_integral_value())
    keys = sorted(weights)
    w = {k: weights[k] for k in keys}
    if sum(w.values()) == 0:
        w = dict.fromkeys(keys, 1)
    whole = sum(w.values())
    base = {k: paise * w[k] // whole for k in keys}
    leftover = paise - sum(base.values())
    by_remainder = sorted(keys, key=lambda k: (-(paise * w[k] % whole), k))
    for k in by_remainder[:leftover]:
        base[k] += 1
    return {k: Decimal(base[k]) / 100 for k in keys}


def _paisa(value: Decimal | None) -> Decimal | None:
    return None if value is None else Decimal(value).quantize(Decimal("0.01"), ROUND_HALF_EVEN)


def funnel(
    conn: psycopg.Connection,
    day_from: date,
    day_to: date,
    *,
    advertiser_id: int | None = None,
    page_path: str | None = None,
    now: int | None = None,
) -> list[dict]:
    """One row per placement overlapping the range (zero rows included). `advertiser_id` limits
    the report to one tenant.

    A booking is charged ONCE per line item for the period (flat: rate x days / 7; cpm / cpc / cpl:
    rate x the line item's viewable / opens / leads) and the charge is allocated across the line
    item's placements (A/B arms included) by viewable impressions, largest remainder, to the
    paisa: the per-placement `cost_inr` values sum exactly to `line_item_cost_inr`."""
    now_ist = datetime.fromtimestamp(now, UTC).replace(tzinfo=None) + IST if now else (
        datetime.now(UTC).replace(tzinfo=None) + IST
    )  # fmt: skip
    placements = _placements(conn, day_from, day_to, advertiser_id, page_path)
    li_ids = sorted({p[7] for p in placements if p[7]})
    siblings = conn.execute(
        "SELECT id, line_item_id FROM ads.placement WHERE line_item_id = ANY(%s)"
        " AND during && daterange(%s, %s)",
        (li_ids, day_from, day_to + timedelta(days=1)),
    ).fetchall()
    ids = sorted({p[0] for p in placements} | {sid for sid, _ in siblings})
    reasons: dict = {}
    for pid, reason, n in conn.execute(
        "SELECT placement_id, reason, sum(n) FROM ads.delivery_daily"
        " WHERE day BETWEEN %s AND %s AND placement_id = ANY(%s) GROUP BY 1, 2",
        (day_from, day_to, ids),
    ):
        reasons.setdefault(pid, {})[reason] = int(n)
    start, end = _bounds(day_from, day_to)
    stages: dict = {}
    for pid, etype, n in conn.execute(
        "SELECT placement_id, event_type, count(*) FROM ads.ad_event"
        " WHERE minute_bucket >= %s AND minute_bucket < %s AND placement_id = ANY(%s) GROUP BY 1, 2",
        (start, end, ids),
    ):
        stages.setdefault(pid, {})[etype] = int(n)
    delivered = dict(
        conn.execute(
            "SELECT p.line_item_id, count(*) FROM ads.ad_event e"
            " JOIN ads.placement p ON p.id = e.placement_id"
            " WHERE e.event_type = 'impression' AND p.line_item_id = ANY(%s) GROUP BY 1",
            (li_ids,),
        ).fetchall()
    )
    # one charge per line item, allocated over ALL of its placements in the period
    members: dict = {}
    for sid, li in siblings:
        members.setdefault(li, []).append(sid)
    line_cost: dict = {}
    allocated: dict = {}
    for p in placements:
        li = p[7]
        if not li or li in line_cost:
            continue
        model, rate, flo, fhi = p[8], p[9], p[11], p[12]
        mine = members.get(li, [])
        tot = {
            k: sum(stages.get(m, {}).get(k, 0) for m in mine)
            for k in ("impression", "open", "lead_submitted")
        }
        lo, hi = max(day_from, flo), min(day_to + timedelta(days=1), fhi)
        cost = pricing.cost(
            model, rate, days=max((hi - lo).days, 0), viewable=tot["impression"],
            opens=tot["open"], leads=tot["lead_submitted"],
        )  # fmt: skip
        line_cost[li] = _paisa(cost)
        weights = {m: stages.get(m, {}).get("impression", 0) for m in mine}
        allocated.update(allocate(line_cost[li], weights))
    out = []
    for (pid, page, slot, ad_id, headline, adv_id, adv_name, li, model, rate, goal, flo, fhi,
         _plo, _phi) in placements:  # fmt: skip
        rs, ev = reasons.get(pid, {}), stages.get(pid, {})
        viewable, opens = ev.get("impression", 0), ev.get("open", 0)
        leads = ev.get("lead_submitted", 0)
        cost = allocated.get(pid) if li else None
        status = expected = None
        if goal and li:
            expected = pacing.expected(goal, flo, fhi, now_ist)
            status = pacing.status(delivered.get(li, 0), goal, flo, fhi, now_ist)
        out.append({
            "day_from": day_from, "day_to": day_to, "page_path": page, "slot": slot,
            "placement_id": pid, "ad_id": ad_id, "advertiser_id": adv_id, "advertiser": adv_name,
            "headline": headline, "line_item_id": li, "pricing_model": model, "rate_inr": rate,
            "eligible": sum(rs.get(r, 0) for r in ELIGIBLE_REASONS),
            "served": rs.get("served", 0), "reserved": rs.get("reserved", 0),
            "measurable": rs.get("measurable", 0), "committed": viewable,
            "viewable": viewable, "open": opens, "form_start": ev.get("form_start", 0),
            "verified_lead": leads, "ctr": (opens / viewable) if viewable else None,
            "line_item_cost_inr": line_cost.get(li) if li else None, "cost_inr": cost,
            "cost_per_lead_inr": pricing.cost_per_lead(cost, leads),
            "goal": goal, "expected_to_date": expected, "pacing_status": status,
            "under_delivering": status == "behind",
            "pilot_client_reported_viewability": True,
        })  # fmt: skip
    return out


def forecast_viewable_per_day(
    conn: psycopg.Connection, page_path: str, today: date
) -> float | None:
    """Average viewable impressions per day over the last 28 days, but only once the page has had
    at least 28 days of measured viewable data; otherwise None (never a guess)."""
    first = conn.execute(
        "SELECT min(minute_bucket) FROM ads.ad_event WHERE page_path = %s"
        " AND event_type = 'impression'",
        (page_path,),
    ).fetchone()[0]
    if first is None:
        return None
    first_day = (first.astimezone(UTC).replace(tzinfo=None) + IST).date()
    if (today - first_day).days < FORECAST_MIN_DAYS:
        return None
    start, end = _bounds(today - timedelta(days=FORECAST_MIN_DAYS - 1), today)
    n = conn.execute(
        "SELECT count(*) FROM ads.ad_event WHERE page_path = %s AND event_type = 'impression'"
        " AND minute_bucket >= %s AND minute_bucket < %s",
        (page_path, start, end),
    ).fetchone()[0]
    return n / FORECAST_MIN_DAYS


def _cell(value) -> str:
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text  # CSV injection


def to_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(COLUMNS)
    for r in rows:
        w.writerow([_cell(r.get(c)) for c in COLUMNS])
    return buf.getvalue()
