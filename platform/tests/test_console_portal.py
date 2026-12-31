# ruff: noqa: F811, F401
"""Console slice C: funnel, placements, leads.csv and the creative builder for a signed-in advertiser member.

Isolation is the point: every route is exercised as advertiser A against advertiser B's ids and must answer 404 / only A's rows, with a positive
control (A's own id works) so a route that simply fails for everyone cannot pass. Uploads, the review state machine, escaping and the CSV rules
are pinned here too. Run on a throwaway database only.
"""

import io
import re
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from atlas_platform.members import console_portal
from tests.test_ads_model import ad, adb, advertiser
from tests.test_ads_qr import qr_png
from tests.test_members import BASE, _env, client, login, reg
from tests.test_members_advertiser import (
    ADV_MEMBER,
    OTHER,
    bind,
    seed_advertiser,
    signed_in_advertiser,
)

API = "/api/v1/auth/advertiser"
FORM = {
    "slot": "strip",
    "headline": "2 BHK near the ring road",
    "body": "Ready to move.",
    "cta_url": "https://example.com/flats",
    "rera_agent_no": "A/GJ/9",
}
ORIGIN = {"Origin": BASE}
SHA_PATH = re.compile(r"^/ad-assets/[0-9a-f]{64}\.webp$")


@pytest.fixture(autouse=True)
def _assets(monkeypatch, tmp_path):
    monkeypatch.setenv("ATLAS_AD_ASSET_DIR", str(tmp_path / "assets"))
    console_portal._previews._q.clear()
    console_portal._csv._q.clear()


@pytest.fixture
def app_client(client):
    """The API app with the slice-C router mounted (the one-line registration lives in api/app.py)."""
    client.app.include_router(console_portal.router)
    return client


def png(color=(40, 120, 110), size=(320, 200), exif=False) -> bytes:
    out = io.BytesIO()
    img = Image.new("RGB", size, color)
    if exif:
        e = Image.Exif()
        e[0x010F] = "SecretCameraMaker"
        img.save(out, "JPEG", exif=e.tobytes())
    else:
        img.save(out, "PNG")
    return out.getvalue()


def two_advertisers(app_client, adb):
    """A (broker, signed in as `a`) and B (broker, signed in as `b`), each with an ad, a placement, a lead."""
    a = advertiser(adb, kind="broker", name="Alpha Brokers")
    b = advertiser(adb, kind="broker", name="Beta Brokers")
    ids = {}
    for key, adv in (("a", a), ("b", b)):
        ids[key + "_ad"] = ad(
            adb, adv, kind="broker", headline=f"{key.upper()} headline", status="draft"
        )
        ids[key + "_lead"] = adb.execute(
            "INSERT INTO portal.lead_crm (advertiser_id, ad_id, notes) VALUES (%s, %s, %s) RETURNING id",
            (adv, ids[key + "_ad"], f"{key} private note"),
        ).fetchone()[0]
        ids[key + "_live"] = ad(
            adb,
            adv,
            kind="broker",
            headline=f"{key.upper()} live",
            status="approved",
            agent_verified_at=datetime.now(UTC),
        )
        ids[key + "_pl"] = adb.execute(
            "INSERT INTO ads.placement (ad_id, page_path, slot, lane, during) VALUES (%s, %s, 'strip', %s, '[2026-12-01,2027-03-01)') RETURNING id",
            (ids[key + "_live"], f"gujarat/{key}town/loc", 0 if key == "a" else 1),
        ).fetchone()[0]
    signed_in_advertiser(app_client, adb, ADV_MEMBER, a)
    other = TestClient(app_client.app, base_url=BASE)
    signed_in_advertiser(other, adb, OTHER, b)
    return other, ids, a, b


def status_of(adb, ad_id):
    return adb.execute("SELECT status FROM ads.ad WHERE id = %s", (ad_id,)).fetchone()[0]


# ── isolation: A names B's id on every route
def test_creative_get_preview_save_submit_never_reach_another_advertisers_creative(app_client, adb):
    other, ids, _a, _b = two_advertisers(app_client, adb)
    mine, theirs = ids["a_ad"], ids["b_ad"]
    before = adb.execute(
        "SELECT headline, slot, status FROM ads.ad WHERE id = %s", (theirs,)
    ).fetchone()

    assert app_client.get(f"{API}/creatives/{mine}").status_code == 200  # positive control
    assert app_client.get(f"{API}/creatives/{theirs}").status_code == 404
    assert (
        app_client.get(f"{API}/creatives/999999").status_code == 404
    )  # indistinguishable from "not yours"

    assert (
        app_client.post(
            f"{API}/creatives/preview", data={**FORM, "ad_id": str(mine)}, headers=ORIGIN
        ).status_code
        == 200
    )
    assert (
        app_client.post(
            f"{API}/creatives/preview", data={**FORM, "ad_id": str(theirs)}, headers=ORIGIN
        ).status_code
        == 404
    )

    ok = app_client.post(
        f"{API}/creatives/save",
        data={**FORM, "ad_id": str(mine), "headline": "Edited by A"},
        headers=ORIGIN,
    )
    assert ok.status_code == 200 and ok.json()["ad_id"] == mine
    hit = app_client.post(
        f"{API}/creatives/save",
        data={**FORM, "ad_id": str(theirs), "headline": "Hijacked"},
        headers=ORIGIN,
    )
    assert hit.status_code == 404
    assert (
        adb.execute("SELECT headline, slot, status FROM ads.ad WHERE id = %s", (theirs,)).fetchone()
        == before
    )

    assert app_client.post(f"{API}/creatives/{mine}/submit", headers=ORIGIN).status_code == 200
    assert app_client.post(f"{API}/creatives/{theirs}/submit", headers=ORIGIN).status_code == 404
    assert status_of(adb, theirs) == "draft" and status_of(adb, mine) == "submitted"
    # and B can still use their own
    assert other.get(f"{API}/creatives/{theirs}").json()["creative"]["headline"] == "B headline"


def test_save_without_an_ad_id_creates_a_creative_for_the_session_advertiser_only(app_client, adb):
    _other, _ids, a, b = two_advertisers(app_client, adb)
    r = app_client.post(
        f"{API}/creatives/save",
        data={**FORM, "advertiser_id": str(b), "headline": "New one"},
        headers=ORIGIN,
    )
    assert r.status_code == 200
    assert (
        adb.execute(
            "SELECT advertiser_id FROM ads.ad WHERE id = %s", (r.json()["ad_id"],)
        ).fetchone()[0]
        == a
    )  # the form field is ignored


def test_placements_funnel_and_leads_csv_carry_only_own_rows(app_client, adb):
    other, ids, _a, b = two_advertisers(app_client, adb)
    mine = app_client.get(f"{API}/placements", params={"advertiser_id": b}).json()["placements"]
    assert [p["placement_id"] for p in mine] == [
        ids["a_pl"]
    ]  # positive control and isolation in one: the query string is ignored
    assert [p["placement_id"] for p in other.get(f"{API}/placements").json()["placements"]] == [
        ids["b_pl"]
    ]

    f = app_client.get(
        f"{API}/funnel", params={"from": "2026-12-01", "to": "2026-12-31", "advertiser_id": b}
    ).json()
    assert [r["placement_id"] for r in f["rows"]] == [ids["a_pl"]]

    csv_a = app_client.get(f"{API}/leads.csv", params={"advertiser_id": b})
    assert (
        csv_a.status_code == 200
        and "a private note" in csv_a.text
        and "b private note" not in csv_a.text
    )
    assert "b private note" in other.get(f"{API}/leads.csv").text


def test_every_route_refuses_anonymous_and_non_advertiser_sessions(app_client, adb):
    routes = [
        ("get", "/profile"),
        ("get", "/placements"),
        ("get", "/funnel"),
        ("get", "/leads.csv"),
        ("get", "/creatives/1"),
    ]
    posts = ["/creatives/preview", "/creatives/save", "/creatives/1/submit"]
    for m, p in routes:
        assert getattr(app_client, m)(API + p).status_code == 401
    for p in posts:
        assert app_client.post(API + p, headers=ORIGIN).status_code in (401, 403)
    reg(app_client)  # a plain member
    for m, p in routes:
        assert getattr(app_client, m)(API + p).status_code == 403, p
    for p in posts:
        assert app_client.post(API + p, headers=ORIGIN).status_code == 403, p


# ── the database functions themselves refuse a hash that is not an advertiser's
def test_database_functions_need_an_advertiser_session(app_client, adb):
    advertiser(adb, kind="broker")
    reg(app_client)
    h = adb.execute("SELECT token_hash FROM members.session").fetchone()[0]
    for call, args in [
        ("advertiser_profile", ()), ("advertiser_placements", ()), ("advertiser_leads_export", ()),
        ("advertiser_creative_get", (1,)), ("advertiser_creative_submit", (1,)),
        ("advertiser_funnel", (date(2026, 12, 1), date(2026, 12, 2))),
    ]:  # fmt: skip
        marks = ", ".join(["%s"] * (1 + len(args)))
        with pytest.raises(Exception, match="not allowed"), adb.transaction():
            adb.execute(f"SELECT members.{call}({marks})", (h, *args))


# ── leads.csv
def test_leads_csv_neutralises_formulas_and_downloads_as_an_attachment(app_client, adb):
    _o, ids, _a, _b = two_advertisers(app_client, adb)
    adb.execute(
        "UPDATE portal.lead_crm SET notes = %s WHERE id = %s",
        ('=HYPERLINK("http://evil")', ids["a_lead"]),
    )
    r = app_client.get(f"{API}/leads.csv")
    assert r.status_code == 200
    assert r.headers["content-disposition"] == 'attachment; filename="leads.csv"'
    assert (
        r.headers["content-type"].startswith("text/csv")
        and r.headers["cache-control"] == "no-store"
    )
    lines = r.text.splitlines()
    assert lines[0] == "lead_id,received_at,creative,page,status,notes,follow_up"
    assert "'=HYPERLINK" in r.text and ",=HYPERLINK" not in r.text
    for lead in ("+1", "-2", "@x"):
        adb.execute("UPDATE portal.lead_crm SET notes = %s WHERE id = %s", (lead, ids["a_lead"]))
        assert f"'{lead}" in app_client.get(f"{API}/leads.csv").text


def test_leads_csv_is_same_origin_and_rate_limited(app_client, adb):
    two_advertisers(app_client, adb)
    assert (
        app_client.get(f"{API}/leads.csv", headers={"Sec-Fetch-Site": "cross-site"}).status_code
        == 403
    )
    assert (
        app_client.get(f"{API}/leads.csv", headers={"Sec-Fetch-Site": "same-origin"}).status_code
        == 200
    )
    console_portal._csv._q.clear()
    codes = [
        app_client.get(f"{API}/leads.csv").status_code for _ in range(console_portal._csv.limit + 2)
    ]
    assert (
        codes[: console_portal._csv.limit] == [200] * console_portal._csv.limit and codes[-1] == 429
    )


# ── builder: preview, escaping, checklist
def test_preview_returns_five_slots_and_escapes_what_the_advertiser_typed(app_client, adb):
    two_advertisers(app_client, adb)
    r = app_client.post(
        f"{API}/creatives/preview",
        data={
            **FORM,
            "headline": "<script>alert(1)</script>",
            "body": '"><img src=x onerror=alert(1)>',
        },
        headers=ORIGIN,
    )
    assert r.status_code == 200
    body = r.json()
    assert [p["slot"] for p in body["previews"]] == ["strip", "feature", "band", "card1", "card2"]
    html = "".join(p["html"] for p in body["previews"])
    assert "<script>" not in html and "&lt;script&gt;" in html and "<img src=x" not in html
    assert "Alpha Brokers" in html  # the advertiser name comes from the session, not the form
    ids = {c["id"]: c for c in body["checklist"]}
    assert ids["policy"]["ok"] is True
    r2 = app_client.post(
        f"{API}/creatives/preview", data={**FORM, "cta_url": "javascript:alert(1)"}, headers=ORIGIN
    )
    assert "javascript:" not in "".join(p["html"] for p in r2.json()["previews"])
    assert {c["id"]: c for c in r2.json()["checklist"]}["cta"]["ok"] is False
    r3 = app_client.post(
        f"{API}/creatives/preview",
        data={**FORM, "headline": "Guaranteed returns on every flat"},
        headers=ORIGIN,
    )
    assert {c["id"]: c for c in r3.json()["checklist"]}["policy"]["ok"] is False and r3.json()[
        "ready"
    ] is False


# ── builder: the review state machine
def test_save_then_submit_follows_the_review_workflow(app_client, adb):
    two_advertisers(app_client, adb)
    r = app_client.post(f"{API}/creatives/save", data=FORM, headers=ORIGIN)
    new_id = r.json()["ad_id"]
    assert status_of(adb, new_id) == "draft"
    assert app_client.post(f"{API}/creatives/{new_id}/submit", headers=ORIGIN).json() == {
        "ok": True,
        "status": "submitted",
    }
    assert status_of(adb, new_id) == "submitted"
    assert (
        app_client.post(f"{API}/creatives/{new_id}/submit", headers=ORIGIN).status_code == 404
    )  # not submittable twice
    assert (
        app_client.post(
            f"{API}/creatives/save", data={**FORM, "ad_id": str(new_id)}, headers=ORIGIN
        ).status_code
        == 404
    )  # not editable once submitted
    adb.execute(
        "UPDATE ads.ad SET status = 'rejected', reject_reason = 'blurry' WHERE id = %s", (new_id,)
    )
    again = app_client.post(
        f"{API}/creatives/save",
        data={**FORM, "ad_id": str(new_id), "headline": "Sharper"},
        headers=ORIGIN,
    )
    assert again.status_code == 200
    assert adb.execute(
        "SELECT status, reject_reason FROM ads.ad WHERE id = %s", (new_id,)
    ).fetchone() == ("draft", None)  # same reset as the old portal
    assert app_client.get(f"{API}/creatives/{new_id}").json()["editable"] is True


def test_submit_and_save_enforce_the_policy_and_the_checklist(app_client, adb):
    two_advertisers(app_client, adb)
    bad = app_client.post(f"{API}/creatives/save", data={**FORM, "headline": ""}, headers=ORIGIN)
    assert bad.status_code == 400 and "Headline" in bad.json()["message"]
    assert (
        app_client.post(
            f"{API}/creatives/save", data={**FORM, "slot": "billboard"}, headers=ORIGIN
        ).status_code
        == 400
    )
    # a banned claim is saved as a draft (as in the old portal) but cannot be submitted
    r = app_client.post(
        f"{API}/creatives/save",
        data={**FORM, "headline": "Guaranteed returns on flats"},
        headers=ORIGIN,
    )
    assert r.status_code == 200
    s = app_client.post(f"{API}/creatives/{r.json()['ad_id']}/submit", headers=ORIGIN)
    assert s.status_code == 400 and "guaranteed returns" in s.json()["message"].lower()
    assert status_of(adb, r.json()["ad_id"]) == "draft"


def test_a_project_creative_needs_a_matching_qr_to_submit(app_client, adb):
    adv = advertiser(adb, kind="project", name="Proj Builders")
    signed_in_advertiser(app_client, adb, ADV_MEMBER, adv)
    form = {
        "slot": "strip",
        "headline": "Flats at Bopal",
        "body": "",
        "cta_url": "https://example.com/p",
        "rera_project_no": "PR/GJ/1",
    }
    no_qr = app_client.post(f"{API}/creatives/save", data=form, headers=ORIGIN).json()["ad_id"]
    s = app_client.post(f"{API}/creatives/{no_qr}/submit", headers=ORIGIN)
    assert s.status_code == 400 and status_of(adb, no_qr) == "draft"
    good = app_client.post(
        f"{API}/creatives/save",
        data=form,
        files={"qr": ("q.png", qr_png("PR/GJ/1"), "image/png")},
        headers=ORIGIN,
    )
    assert good.status_code == 200
    assert (
        app_client.post(
            f"{API}/creatives/{good.json()['ad_id']}/submit", headers=ORIGIN
        ).status_code
        == 200
    )
    wrong = app_client.post(
        f"{API}/creatives/save",
        data=form,
        files={"qr": ("q.png", qr_png("PR/GJ/999"), "image/png")},
        headers=ORIGIN,
    )
    wid = wrong.json().get("ad_id")
    if wid:  # saved as a draft, but the QR does not match the number: submit refuses
        assert app_client.post(f"{API}/creatives/{wid}/submit", headers=ORIGIN).status_code == 400
        assert status_of(adb, wid) == "draft"


# ── uploads
def test_an_image_is_stored_under_a_hash_name_with_metadata_stripped(app_client, adb, tmp_path):
    two_advertisers(app_client, adb)
    jpg = png(exif=True)
    assert b"SecretCameraMaker" in jpg
    r = app_client.post(
        f"{API}/creatives/save",
        data=FORM,
        files={"image": ("../../etc/evil.php", jpg, "text/html")},
        headers=ORIGIN,
    )
    assert r.status_code == 200
    url = adb.execute(
        "SELECT image_url FROM ads.ad WHERE id = %s", (r.json()["ad_id"],)
    ).fetchone()[0]
    assert SHA_PATH.fullmatch(url)  # the file name and content type from the request play no part
    stored = (tmp_path / "assets" / url.rsplit("/", 1)[1]).read_bytes()
    assert stored[:4] == b"RIFF" and b"SecretCameraMaker" not in stored
    assert [p.name for p in (tmp_path / "assets").iterdir()] == [
        url.rsplit("/", 1)[1]
    ]  # nothing else was written


@pytest.mark.parametrize(
    "name,payload",
    [
        ("a.png", b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>"),
        ("a.png", b"GIF89a" + b"0" * 50),
        ("a.jpg", b"just text pretending to be a picture"),
        ("a.png", png()[:40]),  # a truncated PNG: magic bytes right, undecodable
    ],
)
def test_uploads_are_checked_by_content_not_by_name(app_client, adb, tmp_path, name, payload):
    two_advertisers(app_client, adb)
    r = app_client.post(
        f"{API}/creatives/save",
        data=FORM,
        files={"image": (name, payload, "image/png")},
        headers=ORIGIN,
    )
    assert r.status_code == 400
    assert (
        adb.execute(
            "SELECT count(*) FROM ads.ad WHERE advertiser_id IS NOT NULL AND headline = %s",
            (FORM["headline"],),
        ).fetchone()[0]
        == 0
    )
    assert not (tmp_path / "assets").exists() or not list((tmp_path / "assets").iterdir())


def test_size_caps(app_client, adb):
    two_advertisers(app_client, adb)
    big = io.BytesIO()
    Image.effect_noise((1000, 1000), 90).convert("RGB").save(
        big, "PNG"
    )  # incompressible: over 2 MB
    assert len(big.getvalue()) > 2 * 1024 * 1024
    r = app_client.post(
        f"{API}/creatives/save",
        data=FORM,
        files={"image": ("big.png", big.getvalue(), "image/png")},
        headers=ORIGIN,
    )
    assert r.status_code == 400 and "2 MB" in r.json()["message"]
    huge = app_client.post(
        f"{API}/creatives/save",
        data=FORM,
        files={"image": ("h.png", b"\x89PNG\r\n\x1a\n" + b"0" * (5 * 1024 * 1024), "image/png")},
        headers=ORIGIN,
    )
    assert huge.status_code == 413


def test_uploads_answer_503_when_the_asset_volume_is_not_configured(app_client, adb, monkeypatch):
    two_advertisers(app_client, adb)
    monkeypatch.delenv("ATLAS_AD_ASSET_DIR")
    r = app_client.post(
        f"{API}/creatives/save",
        data=FORM,
        files={"image": ("a.png", png(), "image/png")},
        headers=ORIGIN,
    )
    assert r.status_code == 503 and r.json()["error"] == "uploads_unavailable"
    assert (
        app_client.post(f"{API}/creatives/save", data=FORM, headers=ORIGIN).status_code == 200
    )  # text-only creatives never need the volume


def test_an_image_is_only_ever_attached_to_the_uploaders_own_creative(app_client, adb):
    other, ids, _a, _b = two_advertisers(app_client, adb)
    other.post(
        f"{API}/creatives/save",
        data={**FORM, "ad_id": str(ids["b_ad"])},
        files={"image": ("i.png", png((9, 9, 9)), "image/png")},
        headers=ORIGIN,
    )
    b_url = adb.execute("SELECT image_url FROM ads.ad WHERE id = %s", (ids["b_ad"],)).fetchone()[0]
    assert b_url
    r = app_client.post(
        f"{API}/creatives/save",
        data={**FORM, "ad_id": str(ids["b_ad"])},
        files={"image": ("i.png", png((1, 1, 1)), "image/png")},
        headers=ORIGIN,
    )
    assert r.status_code == 404
    assert (
        adb.execute("SELECT image_url FROM ads.ad WHERE id = %s", (ids["b_ad"],)).fetchone()[0]
        == b_url
    )
    assert (
        app_client.get(f"{API}/creatives/{ids['b_ad']}").status_code == 404
    )  # A cannot even read B's image path


# ── same-origin and rate limits on the writes
def test_writes_need_this_sites_origin_and_are_rate_limited(app_client, adb):
    two_advertisers(app_client, adb)
    for p in ("/creatives/preview", "/creatives/save", "/creatives/1/submit"):
        assert app_client.post(API + p, data=FORM).status_code == 403  # no Origin: refused
        assert (
            app_client.post(
                API + p, data=FORM, headers={"Origin": "https://evil.example"}
            ).status_code
            == 403
        )
    n = adb.execute("SELECT count(*) FROM ads.ad").fetchone()[0]
    assert (
        app_client.post(
            f"{API}/creatives/save", data=FORM, headers={"Origin": "https://evil.example"}
        ).status_code
        == 403
    )
    assert adb.execute("SELECT count(*) FROM ads.ad").fetchone()[0] == n
    console_portal._previews._q.clear()
    codes = [
        app_client.post(f"{API}/creatives/preview", data=FORM, headers=ORIGIN).status_code
        for _ in range(console_portal._previews.limit + 1)
    ]
    assert codes[-1] == 429 and codes[0] == 200


def test_funnel_range_rules_and_counts(app_client, adb):
    _o, ids, _a, _b = two_advertisers(app_client, adb)
    adb.execute(
        "INSERT INTO ads.ad_event (session_id, page_path, slot, ad_id, event_type, minute_bucket, visible_ms, visible_ratio, placement_id)"
        " VALUES ('s', 'gujarat/atown/loc', 'strip', %s, 'impression', '2026-12-02 10:00+05:30', 2000, 0.9, %s),"
        " ('s', 'gujarat/atown/loc', 'strip', %s, 'open', '2026-12-02 10:01+05:30', 0, 0, %s)",
        (ids["a_live"], ids["a_pl"], ids["a_live"], ids["a_pl"]),
    )
    r = app_client.get(f"{API}/funnel", params={"from": "2026-12-01", "to": "2026-12-31"}).json()
    row = r["rows"][0]
    assert (row["viewable"], row["opens"], row["ctr"]) == (1, 1, "100.0%")
    assert (
        app_client.get(
            f"{API}/funnel", params={"from": "2026-12-31", "to": "2026-12-01"}
        ).status_code
        == 400
    )
    assert (
        app_client.get(
            f"{API}/funnel", params={"from": "2020-01-01", "to": "2026-12-01"}
        ).status_code
        == 400
    )
    assert app_client.get(f"{API}/funnel", params={"from": "nope"}).status_code == 400
    assert app_client.get(f"{API}/funnel").json()["rows"] is not None  # the default 28-day window


def test_profile_reports_name_kind_and_slots(app_client, adb):
    two_advertisers(app_client, adb)
    p = app_client.get(f"{API}/profile").json()
    assert (
        p["advertiser"] == "Alpha Brokers"
        and p["kind"] == "broker"
        and p["slots"] == ["strip", "feature", "band", "card1", "card2"]
    )
