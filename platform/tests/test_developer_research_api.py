# ruff: noqa: F811, F401  (pytest fixtures imported from another test module)
"""Developer research: MacPc's public facts about a builder, read by the profile page (plan 2026-12-12 Tasks 5-6)."""

import psycopg
import pytest

from tests.test_api import client, seeded

DEV = "alpha-builders|company"


def web(conn, **kw):
    row = {"drop_id": "d1", "developer_id": DEV, "district": "Ahmedabad", "website_url": "https://alpha.example", "founded_year": 1999, "group_name": "Alpha Group",
           "summary": "Residential builder.", "source_url": "https://alpha.example/about", "fetched_at": "2026-12-12T00:00:00Z", **kw}
    conn.execute(
        "INSERT INTO ext_macpc.developer_web (drop_id, developer_id, district, website_url, founded_year, group_name, summary, source_url, fetched_at) "
        "VALUES (%(drop_id)s, %(developer_id)s, %(district)s, %(website_url)s, %(founded_year)s, %(group_name)s, %(summary)s, %(source_url)s, %(fetched_at)s)", row)


def mention(conn, n, site="reddit", excerpt="Handover was on time for us", drop="d1"):
    conn.execute(
        "INSERT INTO ext_macpc.developer_mention (drop_id, developer_id, district, source_site, url, mentioned_on, excerpt, fetched_at) "
        "VALUES (%s, %s, 'Ahmedabad', %s, %s, '2026-11-01', %s, '2026-12-12T00:00:00Z')", (drop, DEV, site, f"https://{site}.example/{n}", excerpt))


def get(client):
    return client.get("/api/v1/developers/research", params={"id": DEV, "district": "Ahmedabad"})


def test_no_rows_is_an_empty_research_object_not_a_404(client):
    r = get(client)
    assert r.status_code == 200
    assert r.json() == {"web": None, "projects": [], "mentions": []}


def test_web_facts_are_returned_with_their_source(seeded, client):
    web(seeded)
    w = get(client).json()["web"]
    assert (w["website_url"], w["group_name"], w["source_url"]) == ("https://alpha.example", "Alpha Group", "https://alpha.example/about")


def test_newest_delivery_wins_per_builder(seeded, client):
    web(seeded)
    web(seeded, drop_id="d2", group_name="Alpha Group Ltd", fetched_at="2026-12-13T00:00:00Z")
    assert get(client).json()["web"]["group_name"] == "Alpha Group Ltd"


def test_mentions_withheld_below_five_rows_or_below_two_sources(seeded, client):
    for i in range(4):
        mention(seeded, i, site="reddit")
    assert get(client).json()["mentions"] == []
    mention(seeded, 4, site="reddit")  # five rows, one source
    assert get(client).json()["mentions"] == []
    mention(seeded, 5, site="google-reviews")  # six rows, two sources
    out = get(client).json()["mentions"]
    assert len(out) == 6 and {m["source_site"] for m in out} == {"reddit", "google-reviews"}
    assert all(m["url"].startswith("https://") and m["excerpt"] for m in out)


def test_an_excerpt_over_fifteen_words_or_120_characters_is_refused_by_the_schema(seeded):
    with pytest.raises(psycopg.errors.CheckViolation):
        mention(seeded, 1, excerpt="one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen")


def test_no_contact_field_is_exposed(seeded, client):
    web(seeded)
    for i in range(5):
        mention(seeded, i, site="reddit" if i % 2 else "facebook")
    body = get(client).text.lower()
    assert not any(k in body for k in ("phone", "email", "mobile", "contact", "tel:"))
