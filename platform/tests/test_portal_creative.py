# ruff: noqa: F811, F401
"""Creative builder: live previews, policy checklist, QR upload, and preview == served HTML."""

import io
import re
from datetime import date

import psycopg
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from atlas_platform.ads import SLOTS, serving
from atlas_platform.api.app import create_app
from atlas_platform.portal import render
from tests.portal_support import (
    make_ad,
    make_advertiser,
    make_client,
    make_placement,
    portal_dsn,
    signed_in,
    su,
    wipe,
)
from tests.test_ads_qr import qr_png

FORM = {
    "slot": "strip",
    "headline": "2 BHK near the ring road",
    "body": "Ready to move, 12 minutes from the metro.",
    "cta_url": "https://example.com/flats",
    "rera_agent_no": "A/GJ/9",
}


def png(color=(40, 120, 110), size=(320, 200)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "PNG")
    return out.getvalue()


def preview(client, token, **fields):
    data = {**FORM, **fields, "csrf_token": token}
    return client.post("/advertiser/creatives/preview", data=data, headers={"X-CSRF-Token": token})


def checklist(resp) -> dict:
    return {item["id"]: item for item in resp.json()["checklist"]}


@pytest.fixture
def me(su, make_client):
    adv = make_advertiser(su, "Acme Brokers")
    client, token = signed_in(make_client, adv)
    return client, token, adv


def test_preview_returns_all_five_slot_sizes_for_a_text_creative(me):
    client, token, _ = me
    r = preview(client, token)
    assert r.status_code == 200
    previews = r.json()["previews"]
    assert [p["slot"] for p in previews] == list(SLOTS)
    assert {p["format"] for p in previews} == {"text"}
    for p in previews:
        assert "Sponsored" in p["html"] and "2 BHK near the ring road" in p["html"]
        assert "Acme Brokers" in p["html"] and "sp-text" in p["html"]


def test_preview_adds_image_text_layouts_when_an_image_is_attached(me):
    client, token, _ = me
    r = client.post(
        "/advertiser/creatives/preview",
        data={**FORM, "csrf_token": token},
        files={"image": ("a.png", png(), "image/png")},
        headers={"X-CSRF-Token": token},
    )
    previews = r.json()["previews"]
    assert {(p["slot"], p["format"]) for p in previews} == {
        (s, f) for s in SLOTS for f in ("text", "image_text")
    }
    assert all("<img" in p["html"] for p in previews if p["format"] == "image_text")


def test_a_bad_image_is_reported_in_the_checklist_not_a_500(me):
    client, token, _ = me
    r = client.post(
        "/advertiser/creatives/preview",
        data={**FORM, "csrf_token": token},
        files={"image": ("a.png", b"not an image", "image/png")},
        headers={"X-CSRF-Token": token},
    )
    assert r.status_code == 200 and checklist(r)["image"]["ok"] is False


def test_policy_checklist_flags_banned_claims_as_you_type(me):
    client, token, _ = me
    bad = checklist(preview(client, token, headline="Guaranteed returns of 20%"))
    assert bad["policy"]["ok"] is False and "guaranteed returns" in bad["policy"]["detail"]
    good = checklist(preview(client, token))
    assert good["policy"]["ok"] is True and good["headline"]["ok"] is True
    long = checklist(preview(client, token, headline="x" * 61))
    assert long["headline"]["ok"] is False


def test_a_creative_that_breaks_policy_cannot_be_submitted(me, su):
    client, token, adv = me
    saved = client.post(
        "/advertiser/creatives/save",
        data={**FORM, "headline": "Risk free guaranteed returns", "csrf_token": token},
        follow_redirects=False,
    )
    assert saved.status_code == 303  # a draft may hold anything the table allows
    ad_id = su.execute("SELECT id FROM ads.ad WHERE advertiser_id=%s", (adv["id"],)).fetchone()[0]
    r = client.post(f"/advertiser/creatives/{ad_id}/submit", data={"csrf_token": token})
    assert r.status_code == 400 and "policy" in r.text.lower()
    assert su.execute("SELECT status FROM ads.ad WHERE id=%s", (ad_id,)).fetchone()[0] == "draft"


def test_save_then_submit_moves_the_ad_to_submitted_and_locks_it(me, su):
    client, token, adv = me
    saved = client.post(
        "/advertiser/creatives/save", data={**FORM, "csrf_token": token}, follow_redirects=False
    )
    assert saved.status_code == 303
    ad_id = su.execute("SELECT id FROM ads.ad WHERE advertiser_id=%s", (adv["id"],)).fetchone()[0]
    assert saved.headers["location"] == f"/advertiser/creatives/{ad_id}"
    sub = client.post(
        f"/advertiser/creatives/{ad_id}/submit", data={"csrf_token": token}, follow_redirects=False
    )
    assert sub.status_code == 303
    assert (
        su.execute("SELECT status FROM ads.ad WHERE id=%s", (ad_id,)).fetchone()[0] == "submitted"
    )
    log = su.execute(
        "SELECT to_status, actor FROM ads.ad_approval_log WHERE ad_id=%s", (ad_id,)
    ).fetchall()
    assert log == [("submitted", f"advertiser:{adv['user_id']}")]
    again = client.post(
        "/advertiser/creatives/save",
        data={**FORM, "ad_id": ad_id, "headline": "late edit", "csrf_token": token},
    )
    assert again.status_code == 404  # a submitted ad is not editable
    assert (
        su.execute("SELECT headline FROM ads.ad WHERE id=%s", (ad_id,)).fetchone()[0]
        == FORM["headline"]
    )


def test_a_rejected_ad_shows_the_reason_and_can_be_fixed(me, su):
    client, token, adv = me
    ad_id = make_ad(su, adv, status="submitted")
    su.execute(
        "UPDATE ads.ad SET status='rejected', reject_reason='Headline is vague' WHERE id=%s",
        (ad_id,),
    )
    page = client.get(f"/advertiser/creatives/{ad_id}").text
    assert "Headline is vague" in page
    fix = client.post(
        "/advertiser/creatives/save",
        data={**FORM, "ad_id": ad_id, "csrf_token": token},
        follow_redirects=False,
    )
    assert fix.status_code == 303
    assert su.execute(
        "SELECT status, reject_reason FROM ads.ad WHERE id=%s", (ad_id,)
    ).fetchone() == ("draft", None)


def test_project_ad_needs_a_number_and_a_qr_that_matches_it(su, make_client):
    adv = make_advertiser(su, "Proj Builders", kind="project")
    client, token = signed_in(make_client, adv)
    project = {**FORM, "rera_agent_no": "", "rera_project_no": "PR/GJ/777"}
    ok = client.post(
        "/advertiser/creatives/preview",
        data={**project, "csrf_token": token},
        files={"qr": ("q.png", qr_png("PR/GJ/777"), "image/png")},
        headers={"X-CSRF-Token": token},
    )
    assert checklist(ok)["qr"]["ok"] is True and checklist(ok)["rera_number"]["ok"] is True
    other = client.post(
        "/advertiser/creatives/preview",
        data={**project, "csrf_token": token},
        files={"qr": ("q.png", qr_png("PR/GJ/888"), "image/png")},
        headers={"X-CSRF-Token": token},
    )
    assert checklist(other)["qr"]["ok"] is False and "888" in checklist(other)["qr"]["detail"]
    missing = checklist(preview(client, token, **project))
    assert missing["qr"]["ok"] is False
    assert (
        checklist(preview(client, token, **{**project, "rera_project_no": ""}))["rera_number"]["ok"]
        is False
    )


def test_uploading_a_qr_stores_it_and_the_draft_keeps_it(su, make_client, tmp_path):
    adv = make_advertiser(su, "Proj Builders", kind="project")
    client, token = signed_in(make_client, adv)
    r = client.post(
        "/advertiser/creatives/save",
        data={**FORM, "rera_agent_no": "", "rera_project_no": "PR/GJ/777", "csrf_token": token},
        files={"qr": ("q.png", qr_png("PR/GJ/777"), "image/png"),
               "image": ("i.png", png(), "image/png")},
        follow_redirects=False,
    )  # fmt: skip
    assert r.status_code == 303
    row = su.execute("SELECT rera_qr_asset, image_url, creative_format FROM ads.ad").fetchone()
    assert re.fullmatch(r"/ad-assets/[0-9a-f]{64}\.webp", row[0])
    assert re.fullmatch(r"/ad-assets/[0-9a-f]{64}\.webp", row[1]) and row[2] == "image_text"
    ad_id = su.execute("SELECT id FROM ads.ad").fetchone()[0]
    sub = client.post(
        f"/advertiser/creatives/{ad_id}/submit", data={"csrf_token": token}, follow_redirects=False
    )
    assert sub.status_code == 303  # the stored QR decodes to this ad's number


def test_a_project_ad_whose_stored_qr_names_another_project_cannot_be_submitted(su, make_client):
    adv = make_advertiser(su, "Proj Builders", kind="project")
    client, token = signed_in(make_client, adv)
    client.post(
        "/advertiser/creatives/save",
        data={**FORM, "rera_agent_no": "", "rera_project_no": "PR/GJ/777", "csrf_token": token},
        files={"qr": ("q.png", qr_png("PR/GJ/888"), "image/png")},
    )
    ad_id = su.execute("SELECT id FROM ads.ad").fetchone()[0]
    r = client.post(f"/advertiser/creatives/{ad_id}/submit", data={"csrf_token": token})
    assert r.status_code == 400 and "888" in r.text
    assert su.execute("SELECT status FROM ads.ad").fetchone()[0] == "draft"


# -- the preview is the served HTML ---------------------------------------------------------------

GOLDEN_TEXT_STRIP = (
    '<div class="slot slot-strip" data-slot="strip" data-ad-slot="strip" data-format="text">'
    '<article class="sponsored sp-strip sp-text">'
    '<div class="sp-copy"><p class="sp-meta"><span class="tag sponsored">Sponsored</span> '
    '<span class="sp-adv">Acme &amp; Co</span><span class="sp-rera-inline">RERA A/GJ/9</span></p>'
    '<h3 class="sp-headline">Spacious flats</h3><p class="sp-body">Ready to move</p>'
    '<p class="sp-rera">RERA A/GJ/9</p></div>'
    '<a class="btn sp-cta" href="https://example.com/x" rel="sponsored nofollow noopener" '
    'target="_blank">Learn more</a></article></div>'
)


def test_snapshot_of_the_text_strip_markup():
    item = {
        "slot": "strip", "kind": "sponsored", "ad_kind": "broker", "advertiser": "Acme & Co",
        "headline": "Spacious flats", "body": "Ready to move", "image_url": None,
        "cta_url": "https://example.com/x", "rera_project_no": None, "rera_agent_no": "A/GJ/9",
        "rera_qr_asset": None, "creative_format": "text",
    }  # fmt: skip
    assert render.sponsored_html(item) == GOLDEN_TEXT_STRIP


@pytest.mark.parametrize("slot", SLOTS)
@pytest.mark.parametrize("with_image", [False, True])
def test_preview_html_equals_what_the_api_serves(
    su, migrated, portal_dsn, make_client, slot, with_image
):
    adv = make_advertiser(su, "Acme Brokers")
    image = "/ad-assets/" + "ab" * 32 + ".webp" if with_image else None
    ad_id = make_ad(su, adv, slot=slot, status="approved", image_url=image)
    make_placement(su, ad_id, slot=slot)

    def factory():  # the API's own role, one connection per request
        conn = psycopg.connect(migrated, autocommit=True)
        conn.execute("SET ROLE atlas_public")
        try:
            yield conn
        finally:
            conn.close()

    api = TestClient(create_app(conn_factory=factory))
    served = api.get("/api/v1/pages/gujarat/ahmedabad/bopal/ads").json()["slots"]
    item = {s["slot"]: s for s in served}[slot]
    assert item["kind"] == "sponsored"

    client, _token = signed_in(make_client, adv)
    page = client.get(f"/advertiser/creatives/{ad_id}").text
    served_html = render.sponsored_html(item)
    assert served_html in page  # the builder page contains the exact markup the API would produce
    if with_image:
        assert 'data-format="image_text"' in served_html and image in served_html


def test_a_preview_never_links_to_a_non_https_address():
    item = render.preview_item(
        {"advertiser": "A", "headline": "h", "cta_url": "javascript:alert(1)"}, "strip", "text"
    )
    assert item["cta_url"] == "https://example.com/"
    assert "javascript:" not in render.sponsored_html(item)
