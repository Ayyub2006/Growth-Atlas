"""Plan 3 Task 1: ads data model. Constraints live in the database, not in application code."""

from datetime import UTC, date, datetime

import psycopg
import pytest

from atlas_platform import gujrera, series
from tests.test_gujrera import AS_OF, SEEDS, prow, write_rows

JAN = "[2027-01-01,2027-02-01)"
QR = "/ad-assets/" + "cd34" * 16 + ".webp"  # the GujRERA QR image, a same-origin asset


@pytest.fixture
def adb(pg, tmp_path):
    """A migrated DB holding one GujRERA project (reg_no PR/GJ/1) and one advertiser."""
    series.load_sources(pg, SEEDS / "sources.yaml")
    gujrera.import_gujrera(pg, write_rows(tmp_path, [prow(1)]), AS_OF)
    return pg


def advertiser(conn, kind="project", name="Acme Builders") -> int:
    return conn.execute(
        "INSERT INTO ads.advertiser (name, kind) VALUES (%s, %s) RETURNING id", (name, kind)
    ).fetchone()[0]


def ad(conn, adv, *, kind="project", slot="strip", rera="PR/GJ/1", status="draft", **kw) -> int:
    cols = {
        "advertiser_id": adv,
        "kind": kind,
        "slot": slot,
        "headline": "2 BHK in Bopal",
        "cta_url": "https://example.com/x",
        "rera_project_no": rera if kind == "project" else None,
        "rera_qr_asset": QR if kind == "project" else None,
        # a project ad is created already QR-verified: tests of other features need approvable ads;
        # the real decode is tested in test_ads_qr.py
        "rera_qr_verified_at": datetime.now(UTC) if kind == "project" else None,
        "rera_qr_verified_asset": QR if kind == "project" else None,
        "rera_qr_verified_for": rera if kind == "project" else None,
        "rera_qr_decoded": rera if kind == "project" else None,
        "rera_agent_no": "A/GJ/9" if kind == "broker" else None,
        "status": status,
    }
    cols.update(kw)
    names = ", ".join(cols)
    marks = ", ".join(["%s"] * len(cols))
    return conn.execute(
        f"INSERT INTO ads.ad ({names}) VALUES ({marks}) RETURNING id", tuple(cols.values())
    ).fetchone()[0]


def approve(conn, ad_id):
    conn.execute("UPDATE ads.ad SET status='approved' WHERE id=%s", (ad_id,))


def placement(conn, ad_id, page="gujarat/ahmedabad/bopal", slot="strip", during=JAN, lane=0):
    return conn.execute(
        "INSERT INTO ads.placement (ad_id, page_path, slot, lane, during) "
        "VALUES (%s, %s, %s, %s, %s::daterange) RETURNING id",
        (ad_id, page, slot, lane, during),
    ).fetchone()[0]


def sp(conn):
    return conn.transaction()


def test_project_ad_with_unknown_rera_cannot_be_approved(adb):
    a = ad(adb, advertiser(adb), rera="PR/GJ/999999")
    with pytest.raises(psycopg.errors.RaiseException, match="not verified"), sp(adb):
        approve(adb, a)
    assert adb.execute("SELECT status FROM ads.ad WHERE id=%s", (a,)).fetchone()[0] == "draft"


def test_project_ad_with_gujrera_rera_can_be_approved(adb):
    a = ad(adb, advertiser(adb))
    approve(adb, a)
    assert adb.execute("SELECT status FROM ads.ad WHERE id=%s", (a,)).fetchone()[0] == "approved"


def test_inserting_an_ad_directly_as_approved_is_also_refused(adb):
    with pytest.raises(psycopg.errors.RaiseException, match="not verified"), sp(adb):
        ad(adb, advertiser(adb), rera="PR/GJ/999999", status="approved")


def test_broker_ad_needs_admin_verification_of_agent_number(adb):
    a = ad(adb, advertiser(adb, "broker"), kind="broker")
    with pytest.raises(psycopg.errors.RaiseException, match="not verified"), sp(adb):
        approve(adb, a)
    adb.execute("UPDATE ads.ad SET agent_verified_at=now() WHERE id=%s", (a,))
    approve(adb, a)


def test_status_changes_are_logged(adb):
    a = ad(adb, advertiser(adb))
    approve(adb, a)
    rows = adb.execute(
        "SELECT from_status, to_status FROM ads.ad_approval_log WHERE ad_id=%s ORDER BY id", (a,)
    ).fetchall()
    assert rows == [("draft", "approved")]


def test_placement_overlap_on_same_page_slot_lane_is_rejected(adb):
    adv = advertiser(adb)
    a, b = ad(adb, adv), ad(adb, adv)
    approve(adb, a)
    approve(adb, b)
    placement(adb, a)
    with pytest.raises(psycopg.errors.ExclusionViolation), sp(adb):
        placement(adb, b, during="[2027-01-15,2027-03-01)")


def test_back_to_back_placements_are_allowed(adb):
    adv = advertiser(adb)
    a, b = ad(adb, adv), ad(adb, adv)
    approve(adb, a)
    approve(adb, b)
    placement(adb, a)
    placement(adb, b, during="[2027-02-01,2027-03-01)")  # half-open: Feb 1 is free


def test_rotation_uses_separate_lanes_and_other_pages_do_not_clash(adb):
    adv = advertiser(adb)
    a, b = ad(adb, adv), ad(adb, adv)
    approve(adb, a)
    approve(adb, b)
    placement(adb, a)
    placement(adb, b, lane=1)  # a rotation partner on the same dates
    placement(adb, b, page="gujarat/ahmedabad/satellite")


def test_placement_slot_must_match_the_ad_slot(adb):
    a = ad(adb, advertiser(adb), slot="strip")
    approve(adb, a)
    with pytest.raises(psycopg.errors.ForeignKeyViolation), sp(adb):
        placement(adb, a, slot="band")


def test_unapproved_ad_cannot_be_placed(adb):
    a = ad(adb, advertiser(adb))
    with pytest.raises(psycopg.errors.RaiseException, match="not approved"), sp(adb):
        placement(adb, a)


def test_unknown_slot_and_non_https_urls_are_rejected(adb):
    adv = advertiser(adb)
    with pytest.raises(psycopg.errors.CheckViolation), sp(adb):
        ad(adb, adv, slot="sidebar")
    with pytest.raises(psycopg.errors.CheckViolation), sp(adb):
        ad(adb, adv, cta_url="javascript:alert(1)")


def _event(conn, ad_id, etype="open", visible_ms=None, ratio=None):
    return conn.execute(
        "INSERT INTO ads.ad_event (session_id, page_path, slot, ad_id, event_type, minute_bucket,"
        " visible_ms, visible_ratio) VALUES ('s1','p','strip',%s,%s,'2026-11-25 10:00+00',%s,%s)",
        (ad_id, etype, visible_ms, ratio),
    )


def test_ad_event_rejects_unknown_event_type(adb):
    a = ad(adb, advertiser(adb))
    with pytest.raises(psycopg.errors.CheckViolation), sp(adb):
        _event(adb, a, "click_everything")


def test_ad_event_rejects_an_unviewable_impression(adb):
    a = ad(adb, advertiser(adb))
    with pytest.raises(psycopg.errors.CheckViolation), sp(adb):
        _event(adb, a, "impression", 999, 0.9)
    with pytest.raises(psycopg.errors.CheckViolation), sp(adb):
        _event(adb, a, "impression", 2000, 0.4)
    _event(adb, a, "impression", 1000, 0.5)


def test_ad_event_is_partitioned_by_month_with_a_default_partition(adb):
    a = ad(adb, advertiser(adb))
    _event(adb, a, "open")  # 2026-11
    adb.execute(
        "INSERT INTO ads.ad_event (session_id, page_path, slot, ad_id, event_type, minute_bucket)"
        " VALUES ('s1','p','strip',%s,'open','2031-05-01 00:00+00')",  # beyond the pre-made months
        (a,),
    )
    parts = adb.execute(
        "SELECT count(*) FROM pg_inherits WHERE inhparent='ads.ad_event'::regclass"
    ).fetchone()[0]
    assert parts >= 13
    assert date(2026, 11, 25)  # keep the import used when the test is trimmed


def test_image_url_must_be_a_same_origin_uploaded_asset_or_null(adb):
    adv = advertiser(adb)
    good = "/ad-assets/" + "ab12" * 16 + ".webp"
    ad(adb, adv, image_url=good)
    ad(adb, adv, image_url=None)
    for bad in (
        "https://example.com/x.png",  # remote: blocked by img-src 'self'
        "/ad-assets/" + "AB12" * 16 + ".webp",  # uppercase hex
        "/ad-assets/" + "ab12" * 15 + ".webp",  # short hash
        "/ad-assets/" + "ab12" * 16 + ".svg",
        "/ad-assets/../" + "ab12" * 16 + ".webp",
    ):
        with pytest.raises(psycopg.errors.CheckViolation), sp(adb):
            ad(adb, adv, image_url=bad)


def test_text_only_ad_is_first_class_and_format_is_derived(adb):
    adv = advertiser(adb)
    t = ad(adb, adv, headline="H" * 60, body="b" * 140)
    i = ad(adb, adv, image_url="/ad-assets/" + "ab12" * 16 + ".webp")
    fmt = dict(adb.execute("SELECT id, creative_format FROM ads.ad").fetchall())
    assert fmt[t] == "text" and fmt[i] == "image_text"
    approve(adb, t)  # a text ad needs no image to be approved
    with pytest.raises(psycopg.errors.GeneratedAlways), sp(adb):
        adb.execute("UPDATE ads.ad SET creative_format='text' WHERE id=%s", (i,))


def test_headline_is_at_most_60_and_body_at_most_140_chars(adb):
    adv = advertiser(adb)
    with pytest.raises(psycopg.errors.CheckViolation), sp(adb):
        ad(adb, adv, headline="H" * 61)
    with pytest.raises(psycopg.errors.CheckViolation), sp(adb):
        ad(adb, adv, body="b" * 141)
    with pytest.raises(psycopg.errors.CheckViolation), sp(adb):
        ad(adb, adv, headline="   ")


def test_project_ad_without_the_gujrera_qr_cannot_be_approved(adb):
    adv = advertiser(adb)
    a = ad(adb, adv, rera_qr_asset=None)  # a draft may lack it
    with pytest.raises(psycopg.errors.RaiseException, match="QR"), sp(adb):
        approve(adb, a)
    adb.execute("UPDATE ads.ad SET rera_qr_asset=%s WHERE id=%s", (QR, a))
    approve(adb, a)
    with pytest.raises(psycopg.errors.RaiseException, match="QR"), sp(adb):
        ad(adb, adv, rera_qr_asset=None, status="approved")


def test_broker_ads_need_no_qr_and_the_qr_must_be_a_same_origin_asset(adb):
    a = ad(adb, advertiser(adb, "broker"), kind="broker")
    adb.execute("UPDATE ads.ad SET agent_verified_at=now() WHERE id=%s", (a,))
    approve(adb, a)
    for bad in ("https://example.com/qr.png", "/ad-assets/x.webp", "/other/" + "ab" * 32 + ".png"):
        with pytest.raises(psycopg.errors.CheckViolation), sp(adb):
            ad(adb, advertiser(adb, name="x"), rera_qr_asset=bad)


def new_hold(conn, pid, session="sess-0001", ttl_s=120, day=date(2027, 1, 15), state="fresh"):
    """A hold exactly as place_hold would create it (tests that skip the GET use this).
    state: fresh | consumed (the impression was counted) | opened (the card was opened too)."""
    consumed = "now()" if state in ("consumed", "opened") else "NULL"
    opened = "now()" if state == "opened" else "NULL"
    return conn.execute(
        "INSERT INTO ads.serve_hold (placement_id, line_item_id, ad_id, session_id, day,"
        " expires_at, consumed_at, opened_at)"
        f" SELECT p.id, p.line_item_id, p.ad_id, %s, %s, now() + make_interval(secs => %s),"
        f" {consumed}, {opened} FROM ads.placement p WHERE p.id = %s RETURNING id",
        (session, day, ttl_s, pid),
    ).fetchone()[0]
