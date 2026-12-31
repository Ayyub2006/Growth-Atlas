import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from atlas_platform import districts, locality, publish, series
from atlas_platform.api.app import POOL_MAX, create_app
from tests.conftest import API_TEST_ROLE
from tests.test_gujrera import AS_OF, gujrera, prow, write_rows
from tests.test_publish import batch, family, listing, two_families

SEEDS = Path(__file__).parents[1] / "seeds"
RBI_AMD = SEEDS / "data" / "rbi_hpi_ahmedabad_all_bases.csv"
RBI18 = SEEDS / "data" / "rbi_hpi_18cities_base2022_23.csv"


@pytest.fixture
def seeded(pg):
    series.load_sources(pg, SEEDS / "sources.yaml")
    locality.seed_gazetteer(pg, SEEDS / "gazetteer" / "ahmedabad.yaml")
    districts.seed_districts(pg, SEEDS / "gazetteer" / "gujarat_districts.yaml")
    return pg


@pytest.fixture
def client(seeded):
    """The real app; its connection is the test transaction viewed through atlas_public."""

    def factory():
        seeded.execute("SET LOCAL ROLE atlas_public")
        try:
            yield seeded
        finally:
            seeded.execute("RESET ROLE")

    return TestClient(create_app(conn_factory=factory))


def bopal_id(conn):
    return conn.execute("SELECT id FROM area WHERE name='Bopal'").fetchone()[0]


def test_bopal_is_coming_soon_with_null_numbers(seeded, client):
    publish.publish(seeded)
    body = client.get("/api/v1/localities/bopal").json()
    price = body["price"]
    assert price["tier"] == "coming_soon"
    assert (price["value"], price["low"], price["high"], price["as_of"]) == (None,) * 4
    assert price["unit"] == "inr_per_sqft" and price["measure"] == "asking_inr_sqft"
    assert body["evidence"] == "tracking"


def test_unpublished_locality_is_still_tracking_never_zero(seeded, client):
    body = client.get("/api/v1/localities/bopal").json()  # publish() never ran
    assert body["price"]["tier"] == "coming_soon" and body["price"]["low"] is None
    assert body["supply"]["projects"]["value"] is None


def test_unknown_locality_is_404(client):
    assert client.get("/api/v1/localities/nowhere").status_code == 404


def test_unknown_city_is_404(client):
    assert client.get("/api/v1/cities/atlantis/localities").status_code == 404


def test_compare_with_four_areas_is_422(client):
    r = client.get("/api/v1/compare", params={"areas": "bopal,shela,gota,thaltej"})
    assert r.status_code == 422


def test_compare_two_areas(seeded, client):
    publish.publish(seeded)
    r = client.get("/api/v1/compare", params={"areas": "bopal,shela"})
    assert r.status_code == 200
    assert [a["slug"] for a in r.json()["areas"]] == ["bopal", "shela"]
    assert client.get("/api/v1/compare", params={"areas": "bopal,nowhere"}).status_code == 404


def test_locality_list_has_city_gate_and_tiers(seeded, client):
    publish.publish(seeded)
    body = client.get("/api/v1/cities/ahmedabad/localities").json()
    assert len(body["localities"]) == 79
    assert {row["price"]["tier"] for row in body["localities"]} == {"coming_soon"}
    assert body["city_gate"]["gate_passed"] is False
    assert body["city_gate"]["localities_known"] == 79


def test_locality_list_search_and_sort(seeded, client):
    publish.publish(seeded)
    url = "/api/v1/cities/ahmedabad/localities"
    names = [r["name"] for r in client.get(url, params={"q": "bopal"}).json()["localities"]]
    assert {"Bopal", "South Bopal"} <= set(names)
    assert all("bopal" in n.lower() for n in names)
    assert client.get(url, params={"sort": "bogus"}).status_code == 422
    assert client.get(url, params={"q": "100%_"}).json()["localities"] == []  # wildcards literal


def test_budget_lens_never_returns_a_size_for_coming_soon(seeded, client):
    publish.publish(seeded)
    params = {"budget_inr": 7_500_000, "type": "flat", "areas": "bopal,shela"}
    r = client.get("/api/v1/budget-lens", params=params)
    assert r.status_code == 200
    for area in r.json()["areas"]:
        assert area["status"] == "tracking"
        assert "size_sqft_range" not in area and "price_range" not in area


def test_budget_lens_computes_size_from_a_range_tier(seeded, client):
    two_families(seeded, bopal_id(seeded), 5000, 5400)
    publish.publish(seeded)
    params = {"budget_inr": 7_500_000, "type": "flat", "areas": "bopal"}
    body = client.get("/api/v1/budget-lens", params=params).json()
    area = body["areas"][0]
    assert area["status"] == "range"
    assert area["size_sqft_range"] == {
        "low": 1190,
        "high": 1790,
    }  # 7.5M / (5400+15% -> 6300) .. 7.5M / (5000-15% -> 4200)
    assert (
        area["price_range"]["low"] < 5000 and area["price_range"]["high"] > 5400
    )  # widened, never a point
    assert "asking" in body["assumptions"][0].lower()


def test_budget_lens_honours_type_and_never_sizes_a_flat_from_plots(seeded, client):
    bopal = bopal_id(seeded)
    a, b, c = family(seeded, "fa"), family(seeded, "fb"), family(seeded, "fc")
    bt = batch(seeded)
    listing(seeded, bt, a, bopal, "f1", 5000)  # one flat family
    for fam, key, price in ((b, "p1", 2000), (c, "p2", 2100)):
        listing(seeded, bt, fam, bopal, key, price, ptype="Plot")
    publish.publish(seeded)
    base = {"budget_inr": 7_500_000, "areas": "bopal"}
    flat = client.get("/api/v1/budget-lens", params={**base, "type": "flat"}).json()["areas"][0]
    plot = client.get("/api/v1/budget-lens", params={**base, "type": "plot"}).json()["areas"][0]
    assert (
        flat["status"] == "range" and flat["indicative"] is True
    )  # one flat family: a wide, indicative range
    assert flat["price_range"]["low"] < 5000 < flat["price_range"]["high"]
    assert plot["status"] == "range" and plot["area_basis"] == "carpet"
    assert (
        plot["size_sqft_range"]["low"] >= 2900
    )  # sized from plot prices only (ranges are widened by 15% each side)


def test_budget_lens_unknown_basis_is_tracking(seeded, client):
    bopal = bopal_id(seeded)
    bt = batch(seeded)
    for fam, key, price in (("fa", "u1", 5000), ("fb", "u2", 5100), ("fc", "u3", 5200)):
        listing(seeded, bt, family(seeded, fam), bopal, key, price, basis="unknown")
    publish.publish(seeded)
    params = {"budget_inr": 7_500_000, "areas": "bopal", "type": "flat"}
    area = client.get("/api/v1/budget-lens", params=params).json()["areas"][0]
    assert (
        area["status"] == "range" and area["area_basis"] == "unknown" and area["indicative"] is True
    )
    assert (
        area["price_range"]["high"] / area["price_range"]["low"] > 1.2
    )  # the wider, basis-not-specified band


def test_budget_lens_three_agreeing_flat_carpet_families_give_a_size_range(seeded, client):
    bopal = bopal_id(seeded)
    bt = batch(seeded)
    for fam, key, price in (("fa", "g1", 5000), ("fb", "g2", 5100), ("fc", "g3", 5200)):
        listing(seeded, bt, family(seeded, fam), bopal, key, price)
    publish.publish(seeded)
    params = {"budget_inr": 7_650_000, "areas": "bopal", "type": "flat"}
    area = client.get("/api/v1/budget-lens", params=params).json()["areas"][0]
    assert (
        area["status"] == "range" and area["area_basis"] == "carpet" and area["indicative"] is False
    )
    assert (
        area["size_sqft_range"]["low"] < 1500 < area["size_sqft_range"]["high"]
    )  # never a single size either


def test_budget_lens_validates_input(client):
    bad_budget = client.get("/api/v1/budget-lens", params={"budget_inr": 0, "areas": "bopal"})
    assert bad_budget.status_code == 422
    bad_type = {"budget_inr": 100, "areas": "bopal", "type": "x"}
    assert client.get("/api/v1/budget-lens", params=bad_type).status_code == 422


def test_rbi_latest_point_carries_provisional(seeded, client):
    series.import_series(seeded, RBI_AMD, "rbi_hpi", "registered_txn_index", None)
    body = client.get("/api/v1/india/cities", params={"measure": "rbi_hpi"}).json()
    amd = [c for c in body["cities"] if c["city"] == "Ahmedabad"]
    latest = max(amd, key=lambda c: c["as_of"])
    assert latest["period"] == "Q1.2026-27" and latest["provisional"] is True
    assert all(isinstance(c["provisional"], bool) for c in body["cities"])
    assert latest["unit"] == "index_points" and latest["measure"] == "rbi_hpi"


def test_cities_endpoint_rejects_unknown_measure(client):
    assert client.get("/api/v1/india/cities", params={"measure": "price"}).status_code == 422


def test_locality_series_is_real_index_only_and_provisional_kept(seeded, client):
    series.import_series(seeded, RBI_AMD, "rbi_hpi", "registered_txn_index", None)
    publish.publish(seeded)
    body = client.get("/api/v1/localities/bopal").json()
    assert body["series"], "city index points are shown"
    assert all(p["measure"] in ("rbi_hpi", "nhb_residex") for p in body["series"])
    assert any(p["provisional"] is True for p in body["series"])
    assert "locality_series" not in body


def test_auction_reserve_row_never_affects_any_response(seeded, client):
    bopal = bopal_id(seeded)
    two_families(seeded, bopal, 5000, 5400)
    publish.publish(seeded)
    before = client.get("/api/v1/localities/bopal").json()
    third = family(seeded, "fc")
    fields = json.dumps({"price": "1000", "area": "1000", "project": "Bank Auction Property"})
    eid = seeded.execute(
        "INSERT INTO entity(source_id, source_key, area_id) VALUES (%s,'auc',%s) RETURNING id",
        (third, bopal),
    ).fetchone()[0]
    seeded.execute(
        "INSERT INTO observation(entity_id, batch_id, as_of, fields, fields_hash) "
        "VALUES (%s,%s,%s,%s,'auc')",
        (eid, batch(seeded), date(2026, 11, 20), fields),
    )
    publish.publish(seeded)
    after = client.get("/api/v1/localities/bopal").json()
    assert before == after
    assert (
        after["price"]["tier"] == "range"
        and after["price"]["low"] <= 5000
        and after["price"]["value"] is None
    )


def test_districts_absent_is_null_with_status_and_export_coverage_apart(seeded, client, tmp_path):
    rows = [prow(1, "1", "2"), prow(2, "1", "2")]
    gujrera.import_gujrera(seeded, write_rows(tmp_path, rows), AS_OF)
    body = client.get("/api/v1/states/gujarat/districts").json()
    by_name = {d["district"]: d for d in body["districts"]}
    assert by_name["Ahmedabad"]["projects_total"] == 2
    assert by_name["Ahmedabad"]["count_kind"] == "projects"
    assert by_name["Narmada"]["projects_total"] is None
    assert by_name["Narmada"]["status"] == "no_records_in_export"
    cov = body["export_coverage"]
    assert (cov["rows"], cov["site_reported"], cov["as_of"]) == (2, 17802, "2026-11-24")
    assert client.get("/api/v1/states/atlantis/districts").status_code == 404


def test_locality_wording_never_says_under_construction(seeded, client, tmp_path):
    rows = [prow(1, "1", "2", address="Plot 5, Bopal", completion_date="31/12/2029")]
    gujrera.import_gujrera(seeded, write_rows(tmp_path, rows), AS_OF)
    publish.publish(seeded)
    body = client.get("/api/v1/localities/bopal").json()
    text = json.dumps(body).lower()
    assert "under construction" not in text and "being built" not in text
    pf = body["supply"]["projects_future_completion"]
    assert pf["value"] == 1 and pf["wording"] == "list a future declared completion date"
    assert pf["status"] == "matched"
    assert body["new_projects"][0]["name"] == "Project 1"


def test_missing_declared_price_is_null_with_quality_missing(seeded, client, tmp_path):
    gujrera.import_gujrera(
        seeded, write_rows(tmp_path, [prow(1, "", ""), prow(2, "1", "2")]), AS_OF
    )
    eids = [
        r[0] for r in seeded.execute("SELECT entity_id FROM published.project_public ORDER BY 1")
    ]
    missing = client.get(f"/api/v1/projects/{eids[0]}").json()["declared_unit_price"]
    assert missing["declared_unit_price_min"] is None and missing["declared_unit_price_max"] is None
    assert missing["price_quality"] == "missing" and "quality_note" not in missing
    plain = client.get(f"/api/v1/projects/{eids[1]}").json()["declared_unit_price"]
    assert plain["bounds_swapped"] is False and "quality_note" not in plain


def test_project_endpoint_has_no_contact_and_404s(seeded, client, tmp_path):
    gujrera.import_gujrera(seeded, write_rows(tmp_path, [prow(1, "10", "5")]), AS_OF)
    eid = seeded.execute("SELECT entity_id FROM published.project_public").fetchone()[0]
    body = client.get(f"/api/v1/projects/{eid}").json()
    declared = body["declared_unit_price"]
    assert (declared["declared_unit_price_min"], declared["declared_unit_price_max"]) == (5, 10)
    assert declared["bounds_swapped"] is True and declared["price_quality"] == "ok"
    assert declared["quality_note"] == "source listed these in reverse order; reordered"
    assert declared["label"] == "promoter-declared unit-price bounds (verify in register)"
    assert "declared_cost" not in body and "asking" not in json.dumps(declared)
    assert not any(k in body for k in ("phone", "email", "contact"))
    assert client.get("/api/v1/projects/99999999").status_code == 404


def test_search_finds_localities_and_cities(seeded, client):
    series.import_series(seeded, RBI_AMD, "rbi_hpi", "registered_txn_index", None)
    publish.publish(seeded)
    hits = client.get("/api/v1/search", params={"q": "bopal"}).json()["results"]
    assert {"type": "locality", "name": "Bopal", "url": "/gujarat/ahmedabad/bopal"} in hits
    cities = client.get("/api/v1/search", params={"q": "ahmed"}).json()["results"]
    assert any(h["type"] == "city" and h["url"] == "/gujarat/ahmedabad" for h in cities)
    assert client.get("/api/v1/search", params={"q": "a"}).status_code == 422


def test_search_survives_spelling_variants_and_flags_mere_candidates(seeded, client):
    publish.publish(seeded)
    folded = client.get("/api/v1/search", params={"q": "Bhopal"}).json()["results"]  # no substring hit; folds to Bopal
    assert any(h["name"] == "Bopal" and h["match"] == "folded" for h in folded)
    assert client.get("/api/v1/search", params={"q": "zzzzqx"}).json()["results"] == []


def test_search_finds_states_and_india_and_puts_exact_matches_first(seeded, client):
    series.import_series(seeded, RBI_AMD, "rbi_hpi", "registered_txn_index", None)
    publish.publish(seeded)
    s = client.get("/api/v1/search", params={"q": "gujarat"}).json()["results"]
    assert s[0] == {
        "type": "state",
        "name": "Gujarat",
        "url": "/gujarat",
    }  # a state page is a navigable result
    i = client.get("/api/v1/search", params={"q": "india"}).json()["results"]
    assert i[0] == {"type": "country", "name": "India", "url": "/"}
    assert not any(
        r["type"] == "country"
        for r in client.get("/api/v1/search", params={"q": "ahmed"}).json()["results"]
    )  # only for India-ish queries
    a = client.get("/api/v1/search", params={"q": "ahmedabad"}).json()["results"]
    assert a[0] == {
        "type": "city",
        "name": "Ahmedabad",
        "url": "/gujarat/ahmedabad",
    }  # the exact city name leads
    assert {"type": "locality", "name": "Bopal", "url": "/gujarat/ahmedabad/bopal"} in client.get(
        "/api/v1/search", params={"q": "bopal"}
    ).json()["results"]  # unchanged


def test_summary_and_coverage(seeded, client, tmp_path):
    series.import_series(seeded, RBI18, "rbi_hpi", "registered_txn_index", "2022-23")
    gujrera.import_gujrera(seeded, write_rows(tmp_path, [prow(1, "1", "2")]), AS_OF)
    s = client.get("/api/v1/india/summary").json()
    assert s["rera_projects"]["value"] == 1 and s["rera_projects"]["count_kind"] == "projects"
    assert s["all_india_index"], "country-level RBI points"
    cov = client.get("/api/v1/india/coverage").json()["states"]
    assert all(st["state_metric"] is None for st in cov)  # states are never aggregated from cities


def test_api_connection_is_the_login_role_and_read_only(public_login_dsn, monkeypatch):
    monkeypatch.setenv("API_DATABASE_URL", public_login_dsn)
    with TestClient(create_app()) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        assert client.get("/api/v1/localities/bopal").status_code == 404  # empty published views
        pool = client.app.state.pool
        with pool.connection() as conn:
            assert conn.execute("SELECT current_user").fetchone()[0] == API_TEST_ROLE
            with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
                conn.execute("CREATE TEMP TABLE x(a int)")


def test_fifty_concurrent_requests_never_exceed_the_pool_cap(
    public_login_dsn, migrated, monkeypatch
):
    monkeypatch.setenv("API_DATABASE_URL", public_login_dsn)
    app = create_app()
    peak = 0

    def hit(path):
        return TestClient(app).get(path).status_code

    paths = ["/api/v1/india/cities", "/api/v1/india/summary", "/api/v1/cities/ahmedabad/localities"]
    with (
        ThreadPoolExecutor(max_workers=50) as ex,
        psycopg.connect(migrated, autocommit=True) as mon,
    ):
        futures = [ex.submit(hit, paths[n % 3]) for n in range(50)]
        while not all(f.done() for f in futures):
            peak = max(peak, _api_connections(mon))
            time.sleep(0.01)
        codes = [f.result() for f in futures]
        peak = max(peak, _api_connections(mon))
    assert set(codes) <= {200, 404} and len(codes) == 50  # every request completed, none a 5xx
    assert 1 <= peak <= POOL_MAX
    assert app.state.pool.get_stats()["pool_size"] <= POOL_MAX
    app.state.pool.close()


def _api_connections(mon) -> int:
    row = mon.execute("SELECT count(*) FROM pg_stat_activity WHERE usename = %s", (API_TEST_ROLE,))
    return row.fetchone()[0]


def test_app_fails_fast_without_a_database_url(monkeypatch):
    monkeypatch.delenv("API_DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="API_DATABASE_URL"):
        create_app()


def test_unreachable_database_is_a_clean_503_with_no_traceback(monkeypatch):
    monkeypatch.setenv("API_DATABASE_URL", "postgresql://nobody:hunter2@127.0.0.1:1/none")
    with TestClient(create_app()) as client:
        r = client.get("/api/v1/india/summary")
    assert r.status_code == 503
    assert r.json() == {"error": "service_unavailable"}
    assert "Traceback" not in r.text and "hunter2" not in r.text


def test_database_error_is_a_503_not_a_stack_trace():
    def broken():
        raise psycopg.OperationalError("password=hunter2 refused")
        yield  # pragma: no cover

    r = TestClient(create_app(conn_factory=broken)).get("/api/v1/india/summary")
    assert r.status_code == 503 and r.json() == {"error": "service_unavailable"}
    assert "hunter2" not in r.text


def test_status_reasons_explain_withheld_price_without_numbers():
    from atlas_platform.api.routes import status_reasons

    base = {"figure": None, "low": None, "high": None, "insufficient_consensus": False}
    assert status_reasons(
        {**base, "tier": "coming_soon", "families_used": 0, "date_basis": None}
    ) == ["no_price_data"]
    assert status_reasons(
        {**base, "tier": "coming_soon", "families_used": 1, "date_basis": "acquired_only"}
    ) == [
        "no_price_data",
        "received_only_date",
    ]  # one family now gives a RANGE; coming_soon means no price at all
    assert status_reasons(
        {**base, "tier": "range", "families_used": 1, "date_basis": "source_observed"}
    ) == ["limited_data"]
    assert (
        status_reasons(  # widely divergent families: still a range, but the disagreement is disclosed
            {
                **base,
                "tier": "range",
                "families_used": 2,
                "insufficient_consensus": True,
                "date_basis": "source_observed",
            }
        )
        == ["prices_vary_widely", "limited_data"]
    )
    assert status_reasons(
        {
            **base,
            "tier": "range",
            "families_used": 3,
            "area_basis": "unknown",
            "date_basis": "source_observed",
        }
    ) == ["area_measure_not_stated"]
    assert status_reasons(
        {**base, "tier": "range", "families_used": 2, "date_basis": "source_observed"}
    ) == ["limited_data"]
    assert status_reasons(
        {
            **base,
            "tier": "coming_soon",
            "families_used": 2,
            "insufficient_consensus": True,
            "date_basis": "source_observed",
        }
    ) == ["prices_vary_widely"]
    assert (
        status_reasons(
            {**base, "tier": "range", "families_used": 3, "date_basis": "source_observed"}
        )
        == []
    )


def test_an_unknown_basis_price_flows_from_publish_to_the_api_and_lens_as_a_range_only(
    seeded, client
):
    """The real preview case: asking prices whose sources state no area basis. Publish -> locality API -> Budget lens."""
    bopal = bopal_id(seeded)
    bt = batch(seeded)
    for fam, key, price in (("fa", "u1", 5000), ("fb", "u2", 5600)):
        listing(seeded, bt, family(seeded, fam), bopal, key, price, basis="unknown")
    publish.publish(seeded)
    loc = client.get("/api/v1/localities/bopal").json()
    p = loc["price"]
    assert p["tier"] == "range" and p["value"] is None and p["area_basis"] == "unknown"
    assert (
        p["low"] < 5000 and p["high"] > 5600 and p["low"] < p["high"]
    )  # a range that covers what the sources say, wider than they are
    assert "area_measure_not_stated" in p["status_reasons"]
    assert (
        "families_used" not in p and p["indicative"] is True
    )  # public JSON never says how many sources stand behind a price
    assert not any(
        w in str(p["status_reasons"]) for w in ("famil", "source", "independent", "agree")
    )
    assert p["as_of"] is not None and p["unit"] == "inr_per_sqft"  # dated, with its unit
    lens = client.get(
        "/api/v1/budget-lens", params={"budget_inr": 7_500_000, "areas": "bopal", "type": "flat"}
    ).json()
    a = lens["areas"][0]
    assert a["status"] == "range" and a["indicative"] is True and a["area_basis"] == "unknown"
    assert (
        a["size_sqft_range"]["low"] < a["size_sqft_range"]["high"]
    )  # a size range, never one size
    assert any("Indicative range" in t for t in lens["assumptions"])
    assert not any(
        w in " ".join(lens["assumptions"]).lower() for w in ("source", "famil", "independent")
    )  # no source talk toward visitors
    assert not any(k in a for k in ("figure", "value"))
    assert "5300" not in str(lens) and "5300" not in str(
        loc["price"]
    )  # the midpoint of the two sources is never printed


def test_a_degenerate_card_never_crashes_the_budget_lens():
    from atlas_platform.api.routes import _lens_area

    card = {
        "slug": "x",
        "name": "X",
        "tier": "range",
        "low": 0,
        "high": 85,
        "figure": None,
        "area_basis": "carpet",
        "families_used": 1,
        "price_as_of": None,
        "date_basis": None,
    }
    area = _lens_area(card, 7_500_000)  # used to raise ZeroDivisionError on budget / low
    assert area["status"] == "tracking" and "size_sqft_range" not in area


def test_locality_page_lists_a_price_for_every_property_type(seeded, client):
    """A locality whose only range is a plot range must not look like Tracking: price_by_type carries all three cards."""
    bopal = bopal_id(seeded)
    bt = batch(seeded)
    for fam, key, price in (("fa", "p1", 2000), ("fb", "p2", 2100)):
        listing(seeded, bt, family(seeded, fam), bopal, key, price, ptype="Plot")
    publish.publish(seeded)
    page = client.get("/api/v1/localities/bopal").json()
    assert page["price"]["tier"] == "coming_soon"  # the default (flat) card is unchanged
    by = page["price_by_type"]
    assert set(by) == {"flat", "house", "plot"}
    assert by["flat"]["tier"] == "coming_soon" and by["house"]["tier"] == "coming_soon"
    assert (
        by["plot"]["tier"] == "range"
        and by["plot"]["ptype"] == "plot"
        and by["plot"]["low"] < 2000 < by["plot"]["high"]
    )


def test_state_cities_lists_a_city_with_localities_but_no_index(seeded, client):
    series.import_series(seeded, RBI_AMD, "rbi_hpi", "registered_txn_index", None)
    locality.seed_gazetteer(seeded, SEEDS / "gazetteer" / "gift_city.yaml", city="GIFT City")
    publish.publish(seeded)
    body = client.get("/api/v1/states/gujarat/cities").json()
    gift = [c for c in body["cities"] if c["city"] == "GIFT City"]
    assert len(gift) == 1 and gift[0]["indices"] == []  # listed, with no invented series
    assert client.get("/api/v1/cities/gift-city/localities").json()["localities"]
    assert any(c["city"] == "Ahmedabad" and c["indices"] for c in body["cities"])


def test_search_finds_a_city_that_has_localities_but_no_index(seeded, client):
    locality.seed_gazetteer(seeded, SEEDS / "gazetteer" / "gift_city.yaml", city="GIFT City")
    publish.publish(seeded)
    results = client.get("/api/v1/search", params={"q": "gift city"}).json()["results"]
    city = [r for r in results if r["type"] == "city"]
    assert city == [{"type": "city", "name": "GIFT City", "url": "/gujarat/gift-city"}]
    assert results[0]["type"] == "city"  # the city sorts before its own zones


def _mcard(
    conn,
    area,
    lt="sale",
    seg="residential",
    pt="flat",
    basis="unknown",
    unit="total",
    low=1_900_000,
    high=57_400_000,
    n=290,
    f=2,
):
    conn.execute(
        "INSERT INTO market_card_calc(area_id, listing_type, segment, ptype, area_basis, price_unit, tier, low, high, n_listings, n_families, "
        "families_used, confidence, price_as_of, date_basis, insufficient_consensus) VALUES (%s,%s,%s,%s,%s,%s,'range',%s,%s,%s,%s,%s,%s,'2026-11-26','acquired_only',true)",
        (
            area,
            lt,
            seg,
            pt,
            basis,
            unit,
            low,
            high,
            n,
            f,
            f,
            "corroborated" if f >= 2 else "indicative",
        ),
    )


def test_locality_market_cards_are_ranges_with_n_date_and_no_source_names(seeded, client):
    a = bopal_id(seeded)
    _mcard(seeded, a)
    _mcard(seeded, a, lt="rent", unit="per_month", low=6_800, high=402_500, n=360, f=1)
    body = client.get("/api/v1/localities/bopal/market", params={"city": "ahmedabad"}).json()
    assert (body["level"], body["name"], body["city"], body["state"]) == (
        "locality",
        "Bopal",
        "Ahmedabad",
        "Gujarat",
    )
    sale = next(c for c in body["cards"] if c["listing_type"] == "sale")
    assert (
        sale["low"] == 1_900_000
        and sale["high"] == 57_400_000
        and sale["n_listings"] == 290
        and sale["confidence"] == "corroborated"
    )
    assert (
        sale["price_as_of"] == "2026-11-26" and sale["wide_spread"] is True and "figure" not in sale
    )
    rent = next(c for c in body["cards"] if c["listing_type"] == "rent")
    assert rent["price_unit"] == "per_month" and rent["confidence"] == "indicative"
    flat = str(body).lower()
    assert "magicbricks" not in flat and "squareyards" not in flat and "family" not in flat


def test_city_market_cards_and_the_city_overview_for_the_hero(seeded, client):
    city = seeded.execute("SELECT id FROM area WHERE level='city' AND name='Ahmedabad'").fetchone()[
        0
    ]
    _mcard(seeded, city, low=510_000, high=442_750_000, n=4403)
    _mcard(seeded, city, lt="rent", unit="per_month", low=2_500, high=2_530_000, n=2871, f=1)
    cards = client.get("/api/v1/cities/ahmedabad/market").json()
    assert cards["level"] == "city" and {c["listing_type"] for c in cards["cards"]} == {
        "sale",
        "rent",
    }
    over = client.get(
        "/api/v1/market/cities",
        params={"listing_type": "sale", "segment": "residential", "ptype": "flat"},
    ).json()
    assert [(c["city"], c["low"], c["high"], c["n_listings"]) for c in over["cities"]] == [
        ("Ahmedabad", 510_000, 442_750_000, 4403)
    ]
    assert client.get("/api/v1/localities/nowhere/market").json()["cards"] == []


def test_index_series_is_one_base_in_date_order_with_provisional_kept(seeded, client):
    series.import_series(seeded, RBI18, "rbi_hpi", "registered_txn_index", "2022-23")
    body = client.get(
        "/api/v1/india/series", params={"measure": "rbi_hpi", "level": "country"}
    ).json()
    pts = body["points"]
    assert len(pts) >= 2 and len({p["base"] for p in pts}) == 1
    assert [p["as_of"] for p in pts] == sorted(p["as_of"] for p in pts)
    assert all(isinstance(p["provisional"], bool) and p["unit"] == "index_points" for p in pts)
    city = client.get(
        "/api/v1/india/series", params={"measure": "rbi_hpi", "level": "city", "name": "Ahmedabad"}
    ).json()
    assert city["points"] and city["name"] == "Ahmedabad"


def test_index_series_rejects_unknown_level_and_city_without_name(client):
    assert client.get("/api/v1/india/series", params={"level": "planet"}).status_code == 422
    assert client.get("/api/v1/india/series", params={"level": "city"}).status_code == 422


def test_city_market_lists_each_area_flat_ranges_and_the_area_range_counts(seeded, client):
    city = seeded.execute("SELECT id FROM area WHERE level='city' AND name='Ahmedabad'").fetchone()[
        0
    ]
    a = bopal_id(seeded)
    _mcard(seeded, city)
    _mcard(seeded, a)
    _mcard(seeded, a, lt="rent", unit="per_month", low=6_800, high=402_500, n=360, f=1)
    body = client.get("/api/v1/cities/ahmedabad/market").json()
    assert body["area_ranges"] == {"ranges": 2, "areas": 1}
    (bopal,) = body["areas"]
    assert (
        bopal["name"] == "Bopal"
        and bopal["sale"]["n_listings"] == 290
        and bopal["rent"]["price_unit"] == "per_month"
    )


def test_district_supply_counts_every_project_of_the_district_by_year_and_type(
    seeded, client, tmp_path
):
    """City pages need the WHOLE district register (matched to an area or not) by declared start/completion year and type."""
    rows = [
        prow(
            1,
            "1",
            "2",
            address="Plot 5, Bopal",
            start_date="01/04/2016",
            completion_date="31/12/2027",
        ),
        prow(
            2,
            "1",
            "2",
            address="Somewhere unmatched",
            start_date="01/04/2016",
            completion_date="31/12/2019",
            project_type="Commercial",
        ),
        prow(
            3,
            "1",
            "2",
            address="Somewhere unmatched",
            start_date="01/04/2024",
            completion_date="31/12/2027",
        ),
        prow(
            4, "1", "2", district="Narmada", start_date="01/04/2020", completion_date="31/12/2021"
        ),
    ]
    gujrera.import_gujrera(seeded, write_rows(tmp_path, rows), AS_OF)
    publish.publish(seeded)
    body = client.get("/api/v1/districts/ahmedabad/supply").json()
    assert (
        body["district"] == "Ahmedabad" and body["projects_total"] == 3
    )  # Narmada is not Ahmedabad
    assert body["supply_by_start_year"] == [
        {"key": 2016, "projects": 2},
        {"key": 2024, "projects": 1},
    ]
    assert body["supply_by_completion_year"] == [
        {"key": 2019, "projects": 1},
        {"key": 2027, "projects": 2},
    ]
    assert {t["key"]: t["projects"] for t in body["types"]} == {
        "Residential/Group Housing": 2,
        "Commercial": 1,
    }
    assert body["matched_to_areas"] <= body["projects_total"] and body["count_kind"] == "projects"
    assert body["as_of"] == "2026-11-24"
    assert client.get("/api/v1/districts/atlantis/supply").status_code == 404


def test_project_profile_reports_declared_build_time_and_new_starts_per_area(seeded, client, tmp_path):
    """Per area: projects, starts in the last 3 calendar years, median DECLARED build time (needs >= 5 dated projects), plus the district series by start year."""
    rows = [
        prow(i, "1", "2", address=f"Plot {i}, Bopal", start_date=f"01/04/{2020 + (i % 5)}", completion_date=f"01/04/{2024 + (i % 5)}")
        for i in range(1, 7)
    ] + [prow(20, "1", "2", address="Plot 20, Shela", start_date="01/04/2025", completion_date="01/04/2027")]
    gujrera.import_gujrera(seeded, write_rows(tmp_path, rows), AS_OF)
    publish.publish(seeded)
    body = client.get("/api/v1/cities/ahmedabad/project-profile?now=2026").json()
    by = {r["slug"]: r for r in body["areas"]}
    assert by["bopal"]["projects"] == 6 and by["bopal"]["median_build_months"] == 48  # four-year declared plans
    assert by["shela"]["median_build_months"] is None  # one dated project: no median is claimed
    assert by["bopal"]["started_3y"] >= 1
    assert body["build_time_kind"] == "declared plan, not delivery" and body["count_kind"] == "projects"
    assert all(r["median_months"] == 48 for r in body["build_time_by_start_year"])  # years with >= 5 projects only
    assert client.get("/api/v1/cities/atlantis/project-profile").status_code == 404
    # declared price and booking are present as keys, empty when the register gives too little (never guessed)
    assert all("declared_price" in r and "booking" in r for r in body["areas"])
    assert by["shela"]["declared_price"] is None and by["shela"]["booking"] is None
    assert client.get("/api/v1/cities/atlantis/area-psf").status_code == 404
    assert client.get("/api/v1/cities/ahmedabad/area-psf").status_code in (200, 404)  # 404 until per sq ft ranges are published; never a 500


def test_area_growth_counts_declared_starts_in_calendar_windows_against_the_stock_before(
    seeded, client, tmp_path
):
    """Per area: projects declared in the last 1/3/5 calendar years against the projects registered BEFORE each window (a supply signal, not a price trend)."""
    rows = [
        prow(
            1,
            "1",
            "2",
            address="Plot 5, Bopal",
            start_date="01/04/2016",
            completion_date="31/12/2027",
        ),
        prow(
            2,
            "1",
            "2",
            address="Plot 6, Bopal",
            start_date="01/04/2024",
            completion_date="31/12/2025",
        ),
        prow(
            3,
            "1",
            "2",
            address="Plot 7, Bopal",
            start_date="01/02/2026",
            completion_date="31/12/2028",
        ),
        prow(4, "1", "2", address="Somewhere unmatched", start_date="01/04/2026"),
        # a FUTURE-dated start (2027) is a plan beyond the window: it must not inflate this year's growth nor count as stock
        prow(
            5,
            "1",
            "2",
            address="Plot 8, Bopal",
            start_date="01/03/2027",
            completion_date="31/12/2030",
        ),
    ]
    gujrera.import_gujrera(seeded, write_rows(tmp_path, rows), AS_OF)
    publish.publish(seeded)
    body = client.get("/api/v1/cities/ahmedabad/area-growth?now=2026").json()
    assert body["now"] == 2026 and body["count_kind"] == "projects"
    bopal = {r["slug"]: r for r in body["areas"]}["bopal"]
    # all four are registered; the 2027, 2028 and 2030 completions are this year or later
    assert (bopal["total"], bopal["future_completion"]) == (4, 3)
    assert (bopal["started"]["1"], bopal["before"]["1"]) == (
        1,
        2,
    )  # 2026 only; stock before 2026 = 2
    assert (bopal["started"]["3"], bopal["before"]["3"]) == (
        2,
        1,
    )  # 2024-2026; stock before 2024 = 1
    assert (bopal["started"]["5"], bopal["before"]["5"]) == (2, 1)
    assert all(r["slug"] for r in body["areas"])  # unmatched projects are not an area
    assert client.get("/api/v1/cities/atlantis/area-growth").status_code == 404


def test_dataset_api_reads_only_catalogued_views_scoped_by_slug(client, seeded):
    seeded.execute("RESET ROLE")
    seeded.execute(
        "INSERT INTO intake.dataset_catalog (id, title, geo_keys, fields, view_name, source, as_of, caveats) VALUES "
        "('city_listing_summary', 't', '{state,city}', '[]', 'city_listing_summary', 's', '2026-11-27', 'c')"
    )
    seeded.execute(
        "INSERT INTO ext_macpc.city_listing_summary (drop_id, source_platform, state, city, transaction_type, property_type, sub_type, bedrooms, as_of, n, price_p10, price_median, price_p90) "
        "VALUES ('d', 'MagicBricks', 'Rajasthan', 'Jaipur', 'Sale', 'Residential', 'Apartment', '3', '2026-11-27', 8, 1, 2, 3), "
        "('d', 'MagicBricks', 'Uttar Pradesh', 'Lucknow', 'Sale', 'Residential', 'Apartment', '3', '2026-11-27', 8, 1, 2, 3)"
    )
    seeded.execute("SET LOCAL ROLE atlas_public")
    assert [d["id"] for d in client.get("/api/v1/datasets").json()["datasets"]] == [
        "city_listing_summary"
    ]
    body = client.get("/api/v1/datasets/city_listing_summary?state=Rajasthan&city=JAIPUR").json()
    assert (
        [r["city"] for r in body["rows"]] == ["Jaipur"]
        and body["caveats"] == "c"
        and body["coverage"] == []
    )
    assert client.get("/api/v1/datasets/intake_secret").status_code == 404
    assert client.get("/api/v1/datasets/city_listing_summary?city=nowhere").json()["rows"] == []
    page = client.get("/api/v1/datasets/city_listing_summary?limit=1&offset=0").json()
    nxt = client.get("/api/v1/datasets/city_listing_summary?limit=1&offset=1").json()
    assert (page["returned"], page["total"], nxt["returned"]) == (1, 2, 1) and page["rows"][0][
        "city"
    ] != nxt["rows"][0]["city"]  # stable pages
    assert (
        client.get("/api/v1/datasets/city_listing_summary?limit=5").json()["rows"]
        == client.get("/api/v1/datasets/city_listing_summary?limit=5").json()["rows"]
    )
    seeded.execute("RESET ROLE")
    seeded.execute("UPDATE intake.dataset_catalog SET geo_keys = '{state}'")
    seeded.execute("SET LOCAL ROLE atlas_public")
    assert (
        client.get("/api/v1/datasets/city_listing_summary?city=Jaipur").status_code == 400
    )  # unsupported filter is refused, not ignored


def test_dataset_api_filters_by_district_and_ships_the_pipeline_coverage(client, seeded):
    seeded.execute("RESET ROLE")
    seeded.execute(
        "INSERT INTO intake.dataset_catalog (id, title, geo_keys, fields, view_name, source, as_of, caveats) VALUES "
        "('gujrera_pipeline_summary', 't', '{state,district}', '[]', 'gujrera_pipeline_summary', 's', '2026-11-27', 'c')"
    )
    seeded.execute(
        "INSERT INTO ext_macpc.gujrera_pipeline_summary (drop_id, state, district, status, projects, projects_with_units, completion_passed, units_residential, units_commercial, units_other, as_of_min, as_of) "
        "VALUES ('d', 'Gujarat', 'Ahmedabad', 'new', 5, 4, 0, 10, 2, 0, '2026-11-24', '2026-11-27'), ('d', 'Gujarat', 'Surat', 'new', 3, 3, 0, 1, 1, 1, '2026-11-25', '2026-11-26')"
    )
    seeded.execute(
        "INSERT INTO ext_macpc.gujrera_pipeline_coverage (drop_id, state, district, projects_total, projects_with_status, projects_with_units) VALUES ('d', 'Gujarat', 'Ahmedabad', 5, 5, 4), ('d', 'Gujarat', 'Surat', 3, 3, 3)"
    )
    seeded.execute("SET LOCAL ROLE atlas_public")
    body = client.get("/api/v1/datasets/gujrera_pipeline_summary?district=AHMEDABAD").json()
    assert [r["district"] for r in body["rows"]] == ["Ahmedabad"] and body["rows"][0][
        "as_of_min"
    ] == "2026-11-24"
    assert [c["district"] for c in body["coverage"]] == ["Ahmedabad"] and body["coverage"][0][
        "projects_total"
    ] == 5
    assert (
        client.get("/api/v1/datasets/gujrera_pipeline_summary?city=Surat").status_code == 400
    )  # this dataset has no city key


def test_listing_detail_serves_aggregates_only_per_portal_and_404s_when_nothing_is_published(seeded, client):
    ins = ("INSERT INTO ext_macpc.city_locality_summary (drop_id, source_platform, state, city, transaction_type, locality_key, locality, as_of, n, "
           "psf_p10, psf_median, psf_p90, price_median, area_median, lat, lon, geo_n) VALUES ('t', %s, 'Delhi', 'Delhi', 'Sale', %s, %s, '2026-11-28', %s, 1, 2, 3, 4, 5, %s, %s, %s)")
    seeded.execute(ins, ("SquareYards", "saket", "Saket", 40, 28.52, 77.21, 40))
    seeded.execute(ins, ("SquareYards", "vasant vihar", "Vasant Vihar", 20, None, None, 0))
    seeded.execute(ins, ("MagicBricks", "saket", "Saket", 10, None, None, 0))
    body = client.get("/api/v1/cities/delhi/delhi/listing-detail").json()
    sy = [r for r in body["localities"] if r["source_platform"] == "SquareYards"]
    assert [r["locality"] for r in sy] == ["Saket", "Vasant Vihar"] and sy[0]["total_localities"] == 2  # most listed first, per portal
    assert sy[0]["lat"] == 28.52 and sy[1]["lat"] is None  # a point only where 5+ listings carry coordinates
    assert {r["source_platform"] for r in body["localities"]} == {"SquareYards", "MagicBricks"} and body["count_kind"] == "listings"
    assert not ({"property_id", "seller_name", "url", "title"} & set(body["localities"][0]))
    assert client.get("/api/v1/cities/delhi/atlantis/listing-detail").status_code == 404


def test_city_context_serves_city_and_state_facts_with_sources_and_404s_when_empty(seeded, client):
    ins = ("INSERT INTO ext_macpc.context_fact (drop_id, dataset, scope, state, city, indicator, period, label, value, unit, source) "
           "VALUES ('t', %s, %s, 'Delhi', %s, %s, %s, '', %s, %s, 'Parliament reply')")
    seeded.execute(ins, ("metro", "city", "Delhi", "metro_km", "2026-06", 65.2, "km"))
    seeded.execute(ins, ("stamp", "state", "", "stamp_duty_revenue", "2024-2025", 6500, "Rs crore"))
    body = client.get("/api/v1/cities/delhi/delhi/context").json()
    assert [(r["indicator"], r["value"], r["source"]) for r in body["city"]] == [("metro_km", 65.2, "Parliament reply")]
    assert [r["indicator"] for r in body["state"]] == ["stamp_duty_revenue"]
    assert client.get("/api/v1/cities/atlantis/atlantis/context").status_code == 404


def test_city_market_rates_combines_feeds_without_naming_them_and_404s_when_empty(seeded, client):
    ins = ("INSERT INTO ext_macpc.market_rate (drop_id, feed, state, city, locality, kind, segment, period, low, avg, high, unit) "
           "VALUES ('t', %s, 'Delhi', 'Delhi', 'Saket', 'micro_rate', '', '', %s, %s, %s, 'Rs/sq ft')")
    seeded.execute(ins, ("A", 100, 120, 140))
    seeded.execute(ins, ("B1", 90, 130, 150))
    body = client.get("/api/v1/cities/delhi/delhi/market-rates").json()
    (row,) = body["rows"]
    assert (row["low"], row["avg"], row["high"], row["feeds"]) == (90, 125, 150, 2)
    assert "feed" not in row and not any(w in repr(body).lower() for w in ("magicbricks", "squareyards"))
    assert client.get("/api/v1/cities/atlantis/atlantis/market-rates").status_code == 404


def test_macro_serves_points_with_sources_hides_state_finance_by_default_and_404s_when_empty(seeded, client):
    assert client.get("/api/v1/macro").status_code == 404
    ins = ("INSERT INTO ext_macpc.macro_point (drop_id, dataset, series, grp, period, state, value, unit, source) VALUES ('t', %s, %s, '', %s, '', %s, 'Rs crore', 'RBI')")
    seeded.execute(ins, ("policy_rates", "Repo rate", "2026-06-06", 5.5))
    seeded.execute(ins, ("state_fiscal", "Land revenue", "2023-2024", 9))
    body = client.get("/api/v1/macro").json()
    assert [(r["dataset"], r["series"], r["value"], r["source"]) for r in body["rows"]] == [("policy_rates", "Repo rate", 5.5, "RBI")]
    assert [r["dataset"] for r in client.get("/api/v1/macro?dataset=state_fiscal").json()["rows"]] == ["state_fiscal"]
    assert client.get("/api/v1/macro?dataset=Bad;DROP").status_code == 422


def test_api_cache_reuses_a_build_within_the_window_and_clear_resets_it():
    from atlas_platform.api import routes

    routes.clear_api_cache()
    calls: list[int] = []
    build = lambda: (calls.append(1), {"n": len(calls)})[1]
    assert routes._cached("k", build) == {"n": 1}
    assert routes._cached("k", build) == {"n": 1}, "second read inside the window must not rebuild"
    routes.clear_api_cache()
    assert routes._cached("k", build) == {"n": 2}, "after a clear the next read rebuilds"


def test_civic_api_serves_wards_stations_and_only_exact_or_folded_colony_matches(seeded, client):
    from atlas_platform.api.routes import clear_api_cache
    from atlas_platform.intake.merge_delhi_civic import merge_delhi_civic
    from tests.test_intake_delhi_civic import stage_all

    clear_api_cache()
    assert client.get("/api/v1/cities/delhi/delhi/civic").status_code == 404
    stage_all(seeded)
    merge_delhi_civic(seeded, "intake_dc1", "dc1")
    clear_api_cache()
    body = client.get("/api/v1/cities/delhi/delhi/civic").json()
    assert [w["ward_name"] for w in body["wards"]] == ["NARELA", "BANKNER"] and body["colonies"] == 2 and body["stations"][0]["line"] == "Yellow"
    assert "2022" in body["note"] and not any(w in repr(body).lower() for w in ("magicbricks", "squareyards"))
    hit = client.get("/api/v1/cities/delhi/delhi/civic-colonies", params={"name": "Saket"}).json()
    assert hit["colonies"][0]["ward_name"] == "NARELA" and hit["colonies"][0]["match"] == "exact"
    assert client.get("/api/v1/cities/delhi/delhi/civic-colonies", params={"name": "Saketh Nagar"}).status_code == 404  # a near name is never joined
    assert client.get("/api/v1/cities/gujarat/surat/civic").status_code == 404


def test_area_cities_registry_lists_every_city_with_published_areas(seeded, client):
    """The sitemap and pages read this list, so a city whose areas arrive in a delivery needs no code change."""
    locality.seed_gazetteer(seeded, SEEDS / "gazetteer" / "gift_city.yaml", city="GIFT City")
    publish.publish(seeded)
    body = client.get("/api/v1/registry/area-cities").json()
    gift = [c for c in body["cities"] if c["slug"] == "gift-city"]
    assert len(gift) == 1 and gift[0]["state"] == "gujarat" and gift[0]["areas"] >= 1
