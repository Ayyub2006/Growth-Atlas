"""The delivery engine: which creative (if any) fills each slot of one page view.

Pure functions over the candidate rows from ads.serve_page and a request context, so every rule
is unit-testable and every decision carries a reason code:
  served, lost_rotation, not_eligible:targeting, capped, paced, excluded, killed, fallback_house.

Per slot, in order: drop killed, drop targeting misses, drop capped (frequency cap per session per
ad per IST day, impression cap per line item), drop paced (even pacing), drop competitive
conflicts (same advertiser twice on a view; category exclusions). Of what is left, the best
priority tier wins (sponsorship > standard) and share-of-voice rotation picks within the tier.
Only contextual signals are used: no personal data, no cross-site identifiers.
"""

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from atlas_platform.ads import SLOTS, ab, pacing

IST = timedelta(hours=5, minutes=30)
ROTATION_S = 60  # one rotation tick
PRIORITY_RANK = {"sponsorship": 0, "standard": 1}
DAYPARTS = ((5, "morning"), (12, "afternoon"), (17, "evening"))  # from hour; else night


@dataclass
class Ctx:
    epoch: int
    device: str = "desktop"  # mobile | desktop
    ptype: str | None = None  # property type of the page section, when known
    session: str | None = None  # None: no session (DNT / Sec-GPC / none sent): no frequency cap
    session_counts: dict = field(default_factory=dict)  # ad_id -> viewable impressions today
    line_totals: dict = field(default_factory=dict)  # line_item_id -> viewable impressions
    arm_stats: dict = field(default_factory=dict)  # placement_id -> (viewable impressions, opens)

    @property
    def now_ist(self) -> datetime:
        return datetime.fromtimestamp(self.epoch, UTC).replace(tzinfo=None) + IST

    @property
    def daypart(self) -> str:
        hour = self.now_ist.hour
        name = "night"
        for start, label in DAYPARTS:
            if hour >= start:
                name = label
        return name


@dataclass
class Reason:
    slot: str
    placement_id: int  # 0 = none (house fallback)
    reason: str


@dataclass
class Decision:
    chosen: dict  # slot -> candidate dict or None (house)
    reasons: list[Reason]


_MASK = (1 << 64) - 1
_WEYL = 0x9E3779B97F4A7C15  # floor(2**64 / golden ratio): the multiplier of a low-discrepancy walk


def _offset(key: str) -> int:
    """A session's phase on the walk, so visitors in the same minute are spread over candidates."""
    return int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big") if key else 0


def pick(options: list[dict], epoch: int, key: str = "") -> dict:
    """Weighted share-of-voice rotation: deterministic, interleaved, O(candidates), no tables.

    Each rotation tick (a minute) moves a point on [0, 1) by the golden ratio (a Weyl sequence in
    64-bit integer arithmetic); the point is mapped onto the cumulative-weight line. The sequence
    has the lowest-discrepancy spread known for one dimension, so every window of ticks, of any
    length, gets each candidate close to its weight share (equal arms alternate with runs of at
    most 3; 10:1 stays near 91:9) instead of running in blocks. `key` (the session id) shifts the
    phase. `eff_share` (A/B weights) overrides `share`."""
    weights = [max(1, int(o.get("eff_share", o["share"]))) for o in options]
    total = sum(weights)
    walk = ((epoch // ROTATION_S) * _WEYL + _offset(key)) & _MASK
    point = (walk * total) >> 64  # uniform integer in [0, total)
    acc = 0
    for option, weight in zip(options, weights, strict=True):
        acc += weight
        if point < acc:
            return option
    return options[-1]  # unreachable; keeps the function total


def _unweighted(picked: dict, pool: list[dict]) -> dict:
    """The original candidate dict for a pick made on weighted copies (identity matters upstream)."""
    return next(c for c in pool if c["placement_id"] == picked["placement_id"])


def _as_date(value) -> date:
    return value if isinstance(value, date) else date.fromisoformat(value)


def _targeting_ok(c: dict, ctx: Ctx) -> bool:
    t = c.get("targeting") or {}
    if "devices" in t and ctx.device not in t["devices"]:
        return False
    if "dayparts" in t and ctx.daypart not in t["dayparts"]:
        return False
    return not ("property_types" in t and ctx.ptype not in t["property_types"])


def _capped(c: dict, ctx: Ctx) -> bool:
    cap = c.get("freq_cap")
    if ctx.session is not None and cap is not None and ctx.session_counts.get(c["ad_id"], 0) >= cap:
        return True
    li, limit = c.get("line_item_id"), c.get("impression_cap")
    return bool(li and limit and ctx.line_totals.get(li, 0) >= limit)


def _paced(c: dict, ctx: Ctx) -> bool:
    goal, li = c.get("goal"), c.get("line_item_id")
    if not goal or not li:
        return False
    delivered = ctx.line_totals.get(li, 0)
    lo, hi = _as_date(c["flight_lo"]), _as_date(c["flight_hi"])
    return not pacing.allowed(delivered, goal, lo, hi, ctx.now_ist, c.get("pacing", "even"))


def _eligibility(c: dict, ctx: Ctx) -> str | None:
    if c.get("killed"):
        return "killed"
    if not _targeting_ok(c, ctx):
        return "not_eligible:targeting"
    if _capped(c, ctx):
        return "capped"
    if _paced(c, ctx):
        return "paced"
    return None


def _conflicts(c: dict, taken_adv: set, taken_cat: set, taken_excl: set) -> bool:
    if c["advertiser_id"] in taken_adv:
        return True
    cat = c.get("category")
    if cat and cat in taken_excl:
        return True
    mine = set((c.get("exclusions") or {}).get("categories", []))
    return bool(mine & taken_cat)


def decide_page(candidates: list[dict], ctx: Ctx, reserve=None) -> Decision:
    """`reserve(candidate) -> bool` (optional) takes the hard-cap units atomically for the pick; a
    refusal reports `capped` and the next candidate is tried."""
    taken_adv: set = set()
    taken_cat: set = set()
    taken_excl: set = set()
    chosen: dict = {}
    reasons: list[Reason] = []
    for slot in SLOTS:
        eligible = []
        for c in (x for x in candidates if x["slot"] == slot):
            why = _eligibility(c, ctx)
            if why is None and _conflicts(c, taken_adv, taken_cat, taken_excl):
                why = "excluded"
            if why:
                reasons.append(Reason(slot, c["placement_id"], why))
            else:
                eligible.append(c)
        if not eligible:
            chosen[slot] = None
            reasons.append(Reason(slot, 0, "fallback_house"))
            continue
        winner = None
        while eligible:
            best = min(PRIORITY_RANK.get(c["priority"], 1) for c in eligible)
            pool = [c for c in eligible if PRIORITY_RANK.get(c["priority"], 1) == best]
            pick_ = _unweighted(
                pick(ab.apply(pool, ctx.arm_stats), ctx.epoch, ctx.session or ""), pool
            )
            if reserve is None or reserve(pick_):
                winner = pick_
                break
            reasons.append(Reason(slot, pick_["placement_id"], "capped"))
            eligible = [c for c in eligible if c is not pick_]
        if winner is None:
            chosen[slot] = None
            reasons.append(Reason(slot, 0, "fallback_house"))
            continue
        for c in eligible:
            if c is not winner:
                reasons.append(Reason(slot, c["placement_id"], "lost_rotation"))
        reasons.append(Reason(slot, winner["placement_id"], "served"))
        chosen[slot] = winner
        taken_adv.add(winner["advertiser_id"])
        if winner.get("category"):
            taken_cat.add(winner["category"])
        taken_excl.update((winner.get("exclusions") or {}).get("categories", []))
    return Decision(chosen, reasons)


def line_totals(totals: list[tuple]) -> dict:
    """(placement_id, line_item_id, impressions, opens) rows -> {line_item_id: impressions}."""
    out: dict = {}
    for _pid, li, imp, _opens in totals:
        if li is not None:
            out[li] = out.get(li, 0) + imp
    return out
