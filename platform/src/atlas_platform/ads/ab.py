"""Creative A/B inside a booking (Plan 3 A5).

Arms are placements of one line item on the same slot, labelled A-D. Until EVERY arm has at least
MIN_ARM_IMPRESSIONS viewable impressions the weights stay equal: no optimising on noise. After
that each arm's weight follows its smoothed click-through (opens / viewable impressions), with a
floor of FLOOR x the leader so a weak arm keeps being measured and can recover.
Lead-weighted optimisation joins here once verified-lead volume per arm is meaningful.
"""

from math import gcd

MIN_ARM_IMPRESSIONS = 1000
FLOOR = 0.10
SCALE = 10  # weight resolution only; rotation interleaves, so the size no longer matters


def weights(stats: dict) -> dict:
    """stats: {placement_id: (viewable_impressions, opens)} -> {placement_id: integer weight}."""
    if len(stats) < 2 or any(imp < MIN_ARM_IMPRESSIONS for imp, _ in stats.values()):
        return dict.fromkeys(stats, 1)
    ctr = {pid: (opens + 1) / (imp + 2) for pid, (imp, opens) in stats.items()}  # Laplace
    top = max(ctr.values())
    return {pid: max(1, round(SCALE * max(c, FLOOR * top) / top)) for pid, c in ctr.items()}


def apply(pool: list[dict], arm_stats: dict) -> list[dict]:
    """With A/B arms present: copies of `pool` with `eff_share` set so the arms of a line item
    split their combined share by weights() while every other candidate keeps its own share
    (all scaled by SCALE, then divided by their gcd so equal arms alternate every step).
    Without arms the pool is returned untouched."""
    groups: dict = {}
    for c in pool:
        if c.get("arm") and c.get("line_item_id"):
            groups.setdefault((c["line_item_id"], c["slot"]), []).append(c)
    if not groups:
        return pool
    eff: dict = {}
    for members in groups.values():
        w = weights({c["placement_id"]: arm_stats.get(c["placement_id"], (0, 0)) for c in members})
        group_share = sum(c["share"] for c in members)
        total_w = sum(w.values())
        for c in members:
            eff[c["placement_id"]] = max(
                1, round(SCALE * group_share * w[c["placement_id"]] / total_w)
            )
    shares = {c["placement_id"]: eff.get(c["placement_id"], c["share"] * SCALE) for c in pool}
    g = 0
    for v in shares.values():
        g = gcd(g, v)
    return [{**c, "eff_share": shares[c["placement_id"]] // g} for c in pool]
