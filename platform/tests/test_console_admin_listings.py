# ruff: noqa: F811, F401
"""Admin listing explorer (migration 0077): every listing, admin-only; the raw source id never reaches the browser; contacts only via the audited reveal."""

import pytest
from psycopg import errors

from tests.test_ads_model import adb
from tests.test_console_admin_read import API, _mounted, admin_client
from tests.test_members import _env, client, reg

LK = "magicbricks:sale:ABC123"


def seed_listings(pg):
    pg.execute(
        "INSERT INTO ext_macpc.listing_detail (lkey, source_id, listing_type, city, locality, title, price_inr, area_sqft, bhk, usable, link, native_id, drop_id, last_seen, extra) "
        "VALUES (%s, 'magicbricks', 'sale', 'Ahmedabad', 'Bopal', '3 BHK Flat for Sale in Bopal', 7500000, 1500, '3', true, '/propertyDetails/x', 'ABC123', 'd1', now(), "
        '\'{"search_page": "https://www.magicbricks.com/p/page-2"}\')',
        (LK,),
    )
    pg.execute(
        "INSERT INTO ext_macpc.listing_detail (lkey, source_id, listing_type, city, locality, title, price_inr, usable, native_id, drop_id) "
        "VALUES ('squareyards:rent:Z9', 'squareyards', 'rent', 'Surat', 'Adajan', '2 BHK rent', 18000, true, 'Z9', 'd1')"
    )
    pg.execute(
        "INSERT INTO ext_macpc.listing_observation (lkey, observed_on, price_inr) VALUES (%s, '2026-11-01', 7400000), (%s, '2026-12-01', 7500000)",
        (LK, LK),
    )
    pg.execute(
        "SELECT pii.put_listing_contact(%s, 'phone', '9876543210', 'A Seller', 'owner', NULL, NULL, now())",
        (LK,),
    )
    return pg.execute("SELECT ref FROM ext_macpc.listing_detail WHERE lkey = %s", (LK,)).fetchone()[
        0
    ]


@pytest.mark.parametrize(
    "path", ["/admin/listings", "/admin/listings/facets", "/admin/listings/" + "a" * 32]
)
def test_listing_routes_refuse_anonymous_member_and_stale_step_up(client, adb, path):
    seed_listings(adb)
    assert client.get(API + path).status_code == 401
    admin_client(client, adb)
    assert client.get(API + path).status_code in (200, 404)
    adb.execute("UPDATE members.session SET mfa_at = now() - interval '31 minutes'")
    assert client.get(API + path).status_code == 403


def test_search_detail_masking_and_filters(client, adb):
    ref = seed_listings(adb)
    admin_client(client, adb)
    body = client.get(API + "/admin/listings").json()
    assert (
        body["total"] == 2
        and "magicbricks" not in str(body).lower()
        and "squareyards" not in str(body).lower()
    )
    assert body["rows"][0]["contacts"] in (0, 1)
    assert client.get(API + "/admin/listings?city=Surat").json()["total"] == 1
    assert client.get(API + "/admin/listings?q=Bopal").json()["total"] == 1
    assert client.get(API + "/admin/listings?min=1000000").json()["total"] == 1
    src = next(
        s
        for s in client.get(API + "/admin/listings/facets").json()["sources"]
        if s.startswith("Source")
    )
    assert client.get(API + "/admin/listings", params={"source": src}).json()["total"] == 1
    assert client.get(API + "/admin/listings?sort=nope").status_code == 400
    d = client.get(API + f"/admin/listings/{ref}").json()
    assert (
        d["listing"]["title"].startswith("3 BHK")
        and len(d["history"]) == 2
        and "lkey" not in d["listing"]
    )
    assert "magicbricks" not in str(d).lower()
    adb.execute("UPDATE ext_macpc.listing_detail SET title = 'Call 9812345678 now' WHERE ref = %s", (ref,))
    assert "9812345678" not in str(client.get(API + f"/admin/listings/{ref}").json())  # a number printed in captured text is redacted
    c = d["contacts"][0]
    assert "value" not in c and "9876543210" not in str(d)  # never in the clear in the detail


def test_contact_reveal_needs_reason_is_logged_and_refused_without_admin(client, adb):
    seed_listings(adb)
    adb.execute("SET LOCAL ROLE atlas_public")
    with pytest.raises(errors.InsufficientPrivilege), adb.transaction():
        adb.execute("SELECT members.admin_listing_contact_reveal(%s, 1, 'because')", (b"x",))
    adb.execute("RESET ROLE")
    admin_client(client, adb)
    cid = adb.execute("SELECT id FROM pii.listing_contact").fetchone()[0]
    h = {"Origin": client.base_url.__str__().rstrip("/")}
    url = API + f"/admin/listings/contacts/{cid}/reveal"
    assert client.post(url, json={"reason": " "}, headers=h).status_code in (400, 422)
    r = client.post(url, json={"reason": "verify the seller before a site visit"}, headers=h)
    assert r.status_code == 200 and r.json()["value"] == "9876543210"
    assert adb.execute("SELECT count(*) FROM pii.listing_contact_access").fetchone()[0] == 1
    assert (
        adb.execute(
            "SELECT count(*) FROM members.admin_write_log WHERE route LIKE '%listings/contact%'"
        ).fetchone()[0]
        == 1
    )
    assert (
        client.post(
            API + "/admin/listings/contacts/999999/reveal", json={"reason": "x"}, headers=h
        ).status_code
        == 404
    )
