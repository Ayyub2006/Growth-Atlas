# ruff: noqa: F811, F401
"""Console parity slice A: the old admin's read pages as admin-only console routes.

Every route is proven to refuse the anonymous visitor, a plain member and an admin whose step-up is stale, and every SQL function is proven to
refuse a caller that is not a live admin even when the API check is bypassed. No contact data and no listing-site name may leave any route.
"""

import json
import uuid

import pytest
from psycopg import errors

from atlas_platform import report
from tests.test_ads_model import adb
from tests.test_members import EMAIL, _env, client, enrol, login, make_admin, reg

API = "/api/v1/auth"
BATCH = "11111111-1111-4111-8111-111111111111"
PHONE = "9876543210"
READ_ROUTES = [
    "/admin/ledger",
    "/admin/sources",
    "/admin/expansion?area=Ahmedabad",
    "/admin/coverage?city=Ahmedabad",
    "/admin/performance",
    "/admin/review",
    f"/admin/imports/{BATCH}",
    f"/admin/imports/{BATCH}/groups/held.csv",
]


@pytest.fixture(autouse=True)
def _mounted(client):
    """The orchestrator registers the router in the real app; the tests mount it themselves so they do not depend on that wiring."""
    from atlas_platform.members import console_admin_read

    if not any(getattr(r, "path", "") == "/api/v1/auth/admin/ledger" for r in client.app.routes):
        client.app.include_router(console_admin_read.router)


def admin_client(client, pg):
    reg(client)
    make_admin(pg)
    login(client)
    enrol(client)


def seed(pg):
    """A city with one locality (+ a review name), a portal-named source with a ledger line, and a staged batch with hostile cells."""

    def area(level, name, parent):
        return pg.execute(
            "INSERT INTO area(level, name, parent_id) VALUES (%s, %s, %s) ON CONFLICT (level, parent_id, name) DO UPDATE SET name = EXCLUDED.name RETURNING id",
            (level, name, parent),
        ).fetchone()[0]

    state = area("state", "Gujarat", area("country", "India", None))
    city = area("city", "Ahmedabad", state)
    loc = area("locality", "Navrangpura", city)
    pg.execute(
        "INSERT INTO locality_review(raw_name, city_area_id) VALUES ('Navrangpura East', %s)",
        (city,),
    )
    pg.execute(
        "INSERT INTO source_registry(id, origin_family, measure_type, routes, allowed_area_levels) "
        "VALUES ('magicbricks_listings', 'magicbricks', 'asking_price', '{\"mapping\": {\"source_key\": \"id\"}}', '{city}')"
    )
    pg.execute(
        "INSERT INTO import_ledger(batch_id, source_id, route, file_sha256, as_of, rows_in, outcome, reason, date_basis, acquired_at, operator) "
        "VALUES (%s, 'magicbricks_listings', 'file', 'abcdef0123456789abcdef', '2026-12-01', 3, 'staged', 'from magicbricks file', 'acquired_only', '2026-12-01', 'admin_x')",
        (BATCH,),
    )
    rows = [
        (
            1,
            {"Project": "=SUM(1)", "Seller Phone": PHONE, "Note": f"call {PHONE} now", "Qty": 5},
            {"reason": "contradiction"},
            "held",
        ),
        (2, {"Project": "-2+3", "Note": "@cmd"}, {"reason": "contradiction"}, "held"),
        (3, {"Project": "Plain"}, {}, "new"),
    ]
    for n, raw, norm, verdict in rows:
        pg.execute(
            "INSERT INTO staging_row(batch_id, row_no, raw, norm, verdict) VALUES (%s, %s, %s, %s, %s)",
            (BATCH, n, json.dumps(raw), json.dumps(norm), verdict),
        )
    return loc


# --- every route refuses what it must ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("path", READ_ROUTES)
def test_read_routes_refuse_anonymous_member_and_stale_step_up(client, adb, path):
    seed(adb)
    assert client.get(API + path).status_code == 401  # anonymous
    reg(client)
    assert client.get(API + path).status_code == 403  # a plain member is not an admin
    make_admin(adb)
    login(client)
    r = client.get(API + path)
    assert (
        r.status_code == 403 and r.json()["error"] == "step_up_required"
    )  # admin, but no authenticator step-up yet
    enrol(client)
    assert client.get(API + path).status_code in (
        200,
        404,
    )  # never a refusal once admin + fresh step-up (404 = no data for that probe)
    adb.execute("UPDATE members.session SET mfa_at = now() - interval '31 minutes'")
    assert client.get(API + path).status_code == 403  # the step-up went stale


SQL_CALLS = [
    "members.admin_read_gate(%s)",
    "members.admin_ledger(%s, '')",
    "members.admin_sources(%s)",
    "members.admin_expansion(%s, 'Ahmedabad')",
    "members.admin_coverage(%s, 'Ahmedabad')",
    "members.admin_review(%s, '')",
    f"members.admin_import_report(%s, '{BATCH}')",
    f"members.admin_import_group(%s, '{BATCH}', 'held')",
]


@pytest.mark.parametrize("call", SQL_CALLS)
def test_sql_functions_recheck_admin_in_the_database(client, adb, call):
    seed(adb)
    adb.execute("SET LOCAL ROLE atlas_public")
    with pytest.raises(errors.InsufficientPrivilege), adb.transaction():
        adb.execute(
            f"SELECT {call}", (b"not-a-session",)
        )  # the API check is bypassed: the database alone must refuse
    adb.execute("RESET ROLE")
    reg(client)  # a signed-in plain member's own session hash is refused too
    h = adb.execute("SELECT token_hash FROM members.session LIMIT 1").fetchone()[0]
    adb.execute("SET LOCAL ROLE atlas_public")
    with pytest.raises(errors.InsufficientPrivilege), adb.transaction():
        adb.execute(f"SELECT {call}", (bytes(h),))
    adb.execute("RESET ROLE")


# --- what each page shows ------------------------------------------------------------------------------------------------------


def test_ledger_sources_and_review_show_what_the_old_pages_showed(client, adb):
    seed(adb)
    admin_client(client, adb)
    led = [
        r for r in client.get(f"{API}/admin/ledger").json()["rows"] if r["batch_id"] == BATCH
    ]  # the fixture DB holds a GujRERA line too
    assert (
        len(led) == 1
        and led[0]["batch_id"] == BATCH
        and led[0]["rows_in"] == 3
        and led[0]["operator"] == "admin_x"
        and led[0]["sha"].startswith("abcdef")
    )
    assert set(led[0]) >= {
        "source_id",
        "outcome",
        "reason",
        "as_of",
        "date_basis",
        "inserted",
        "quarantined",
        "held",
        "created_at",
    }
    src = client.get(f"{API}/admin/sources").json()
    row = next(s for s in src["sources"] if s["id"] == "Source A_listings")
    assert (
        row["id"] == "Source A_listings"
        and row["has_mapping"] is True
        and row["enabled"] is True
        and row["measure"] == "asking_price"
    )
    assert (
        client.get(f"{API}/admin/ledger", params={"source": "Source A_listings"}).json()["rows"][0][
            "batch_id"
        ]
        == BATCH
    )
    assert (
        client.get(f"{API}/admin/ledger", params={"source": "magicbricks_listings"}).json()["rows"]
        == []
    )  # the real name is not a handle
    assert client.get(f"{API}/admin/ledger", params={"source": "nope"}).json()["rows"] == []
    rev = client.get(f"{API}/admin/review", params={"q": "navrang"}).json()
    assert (
        rev["total"] == 1
        and rev["rows"][0]["raw_name"] == "Navrangpura East"
        and rev["rows"][0]["city"] == "Ahmedabad"
    )
    assert [n["name"] for n in rev["names"]] == ["Navrangpura"]
    assert (
        client.get(f"{API}/admin/review", params={"q": "%"}).json()["rows"] == []
    )  # LIKE wildcards are literal


def test_expansion_and_coverage(client, adb):
    seed(adb)
    admin_client(client, adb)
    ex = client.get(f"{API}/admin/expansion", params={"area": "gujarat"}).json()
    assert (
        ex["found"]["level"] == "state"
        and "Ahmedabad" in ex["choices"]
        and any(s["id"] == "Source A_listings" for s in ex["sources"])
    )
    assert (
        "Asking-price portals" in ex["gaps"]
        and "IGR registrations (no source in the registry yet)" in ex["gaps"]
    )
    assert client.get(f"{API}/admin/expansion", params={"area": "Atlantis"}).json()["found"] is None
    cov = client.get(f"{API}/admin/coverage", params={"city": "Ahmedabad"}).json()
    assert (
        len(cov["rows"]) == 12
        and cov["rows"][0]["ptype"] == "flat"
        and cov["rows"][0]["localities_known"] == 1
        and cov["rows"][0]["gate_passed"] is False
    )
    assert client.get(f"{API}/admin/coverage", params={"city": "Atlantis"}).status_code == 404


def test_coverage_gate_matches_the_python_gate(client, adb):
    loc = seed(adb)
    adb.execute(
        "INSERT INTO locality_card_calc(area_id, ptype, area_basis, tier, low, high, families_used) VALUES (%s, 'flat', 'carpet', 'range', 1, 2, 2)",
        (loc,),
    )
    admin_client(client, adb)
    flat_carpet = client.get(f"{API}/admin/coverage", params={"city": "Ahmedabad"}).json()["rows"][
        0
    ]
    assert report.GATE_SHARE == 0.4  # the SQL function hard-codes this number
    assert (
        flat_carpet["range"] == 1
        and flat_carpet["share_range_or_better"] == 1
        and flat_carpet["gate_passed"] is True
    )


def test_performance_reads_the_lighthouse_files_behind_the_admin_check(
    client, adb, tmp_path, monkeypatch
):
    monkeypatch.setenv("PERF_DIR", str(tmp_path))
    assert client.get(f"{API}/admin/performance").status_code == 401
    admin_client(client, adb)
    assert (
        client.get(f"{API}/admin/performance").json()["state"] == "none"
    )  # no run yet is a state, not an error
    (tmp_path / "latest.json").write_text(
        json.dumps(
            {
                "complete": True,
                "gate": "pass",
                "expected": 1,
                "results": [
                    {
                        "page": "/",
                        "form": "mobile",
                        "performance": 96,
                        "accessibility": 100,
                        "best_practices": 100,
                        "seo": 100,
                    }
                ],
            }
        )
    )
    out = client.get(f"{API}/admin/performance").json()
    assert out["state"] == "pass" and out["rows"][0]["gates"]["performance"] == "ok"


# --- the import report and its CSVs: no contact data, no formulas, no site names --------------------------------------------


def test_import_report_counts_and_masking(client, adb):
    seed(adb)
    admin_client(client, adb)
    r = client.get(f"{API}/admin/imports/{BATCH}")
    out = r.json()
    assert (
        out["rep"]["rows_in"] == 3
        and out["rep"]["held"] == 2
        and out["rep"]["to_insert"] == 1
        and out["rep"]["held_reasons"] == {"contradiction": 2}
    )
    assert out["batch"]["outcome"] == "staged" and out["groups"][0] == "new"
    assert "magicbricks" not in r.text.lower() and out["batch"]["source_id"] == "Source A_listings"
    assert client.get(f"{API}/admin/imports/{uuid.uuid4()}").status_code == 404


def test_group_csv_is_safe_to_open_and_carries_no_contact_data(client, adb):
    seed(adb)
    admin_client(client, adb)
    r = client.get(f"{API}/admin/imports/{BATCH}/groups/held.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert (
        r.headers["content-disposition"] == f'attachment; filename="{BATCH}-held.csv"'
        and "no-store" in r.headers["cache-control"]
    )
    lines = r.text.splitlines()
    assert (
        lines[0] == "row_no,verdict,reason,Note,Project,Qty"
    )  # the contact-looking column is dropped, the rest kept
    assert PHONE not in r.text  # also redacted inside free text
    assert (
        "'=SUM(1)" in lines[1] and "'-2+3" in lines[2] and "'@cmd" in lines[2]
    )  # formulas are quoted, never executable
    assert client.get(f"{API}/admin/imports/{BATCH}/groups/bogus.csv").status_code == 404
    assert client.get(f"{API}/admin/imports/{uuid.uuid4()}/groups/held.csv").status_code == 404
    other = client.get(f"{API}/admin/imports/{BATCH}/groups/new.csv")
    assert other.status_code == 200 and "Plain" in other.text


@pytest.mark.parametrize(
    "raw,shown",
    [
        ("square_yards", "Source B"),
        ("Square Yards", "Source B"),
        ("drive_square-yards", "drive_Source B"),
        ("magic_bricks listing", "Source A listing"),
        ("squareyards", "Source B"),
        ("no_broker", "Source G"),
        ("housing_rates", "Source D_rates"),
        ("a housing loan", "a housing loan"),
    ],
)
def test_mask_covers_separated_spellings_of_listing_site_names(raw, shown):
    from atlas_platform.members.console_admin_read import mask

    assert mask(raw) == shown
