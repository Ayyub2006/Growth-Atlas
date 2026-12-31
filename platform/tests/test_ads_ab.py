# ruff: noqa: F811, F401
"""Plan 3 A5: creative A/B within a booking. Equal rotation until every arm has >= 1,000 viewable
impressions; only then CTR-weighted, with a floor so a losing arm keeps being measured."""

import psycopg
import pytest

from atlas_platform.ads import ab, delivery
from tests.test_ads_delivery import NOW, cand, ctx, make_line_item
from tests.test_ads_model import ad, adb, advertiser, approve, sp


def arm(pid, name, share=1, li=7):
    return cand(placement_id=pid, ad_id=pid, advertiser_id=1, lane=pid, share=share,
                line_item_id=li, arm=name)  # fmt: skip


def test_weights_stay_equal_until_every_arm_has_1000_viewable_impressions():
    assert ab.weights({1: (999, 500), 2: (5000, 1)}) == {1: 1, 2: 1}  # one arm short: equal
    assert ab.weights({1: (1000, 500), 2: (1000, 1)}) != {1: 1, 2: 1}  # both at 1,000: weighted
    assert ab.weights({1: (0, 0), 2: (0, 0)}) == {1: 1, 2: 1}


def test_once_both_arms_qualify_the_better_ctr_gets_more_but_the_loser_keeps_a_floor():
    w = ab.weights({1: (2000, 200), 2: (2000, 40)})  # CTR 10% vs 2%
    assert w[1] > 3 * w[2]
    assert w[2] >= 0.1 * w[1]  # the floor: the loser is still measured
    tiny = ab.weights({1: (5000, 500), 2: (5000, 0)})  # 0 opens never means 0 weight
    assert tiny[2] > 0


def test_a_single_arm_or_no_arms_is_untouched():
    assert ab.weights({1: (5000, 10)}) == {1: 1}
    assert ab.weights({}) == {}


def count_serves(arm_stats, n=1000):
    options = [arm(1, "A"), arm(2, "B")]
    seen = {1: 0, 2: 0}
    for k in range(n):
        d = delivery.decide_page(options, ctx(epoch=NOW + k * 60, arm_stats=arm_stats))
        seen[d.chosen["strip"]["placement_id"]] += 1
    return seen


def test_rotation_is_equal_before_the_threshold_and_ctr_weighted_after():
    before = count_serves({1: (1500, 300), 2: (900, 1)})  # B has fewer than 1,000: stay equal
    assert abs(before[1] - before[2]) <= 20
    after = count_serves({1: (3000, 600), 2: (3000, 60)})  # A: 20% CTR, B: 2%
    assert after[1] > 3 * after[2] > 0


def test_non_arm_candidates_in_the_same_slot_keep_their_share_of_voice():
    other = cand(placement_id=9, ad_id=9, advertiser_id=2, lane=4, share=2)
    options = [arm(1, "A"), arm(2, "B"), other]  # arms 1+1 vs other 2: half the time each side
    stats = {1: (3000, 600), 2: (3000, 60)}
    seen = dict.fromkeys((1, 2, 9), 0)
    for k in range(1000):
        d = delivery.decide_page(options, ctx(epoch=NOW + k * 60, arm_stats=stats))
        seen[d.chosen["strip"]["placement_id"]] += 1
    assert abs(seen[9] - 500) <= 25 and seen[1] > seen[2]


def test_arm_rows_need_a_line_item_and_a_known_label_and_are_unique_per_line_item(adb):
    adv = advertiser(adb)
    li = make_line_item(adb, adv)
    a1, a2 = ad(adb, adv), ad(adb, adv)
    approve(adb, a1)
    approve(adb, a2)

    def place(a, arm_label, line_item, lane=0):
        return adb.execute(
            "INSERT INTO ads.placement (ad_id, page_path, slot, lane, during, line_item_id, arm)"
            " VALUES (%s,'p/q','strip',%s,'[2027-01-01,2027-02-01)',%s,%s)",
            (a, lane, line_item, arm_label),
        )

    place(a1, "A", li, lane=0)
    place(a2, "B", li, lane=1)
    with pytest.raises(psycopg.errors.CheckViolation), sp(adb):
        place(a1, "Z", li, lane=2)  # unknown label
    with pytest.raises(psycopg.errors.CheckViolation), sp(adb):
        place(a1, "A", None, lane=2)  # an arm without a line item
    with pytest.raises(psycopg.errors.UniqueViolation), sp(adb):
        adb.execute("UPDATE ads.placement SET arm='A' WHERE ad_id=%s", (a2,))
