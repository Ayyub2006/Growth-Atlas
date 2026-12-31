import hashlib
from pathlib import Path

import httpx
import pytest

from atlas_engine.documents import DocumentRefused, fetch_document, route_for


def test_government_hosts_go_direct_and_everything_else_through_the_vpn():
    assert route_for("https://www.nhb.org.in/x.pdf") == "direct"
    assert route_for("https://data.rbi.org.in/") == "direct"
    assert route_for("https://garvi.gujarat.gov.in/") == "direct"
    assert route_for("https://download.geofabrik.de/asia/india.html") == "vpn"
    assert route_for("https://www.squareyards.com/") == "vpn"


async def test_a_downloaded_file_is_stored_by_hash_and_recorded(db, tmp_path):
    body = b"%PDF-1.4 fake pdf body"

    def handler(request):
        return httpx.Response(200, content=body, headers={"content-type": "application/pdf"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        doc = await fetch_document(
            db,
            client,
            "https://www.nhb.org.in/a.pdf",
            source="nhb",
            directory=tmp_path,
            route="direct",
        )
    assert (
        doc.sha256 == hashlib.sha256(body).hexdigest()
        and doc.bytes == len(body)
        and Path(doc.path).read_bytes() == body
    )
    async with db.connection() as conn:
        row = await (
            await conn.execute("SELECT source, route, status, content_type FROM document")
        ).fetchone()
    assert row == ("nhb", "direct", 200, "application/pdf")


async def test_downloading_the_same_content_twice_keeps_one_row_and_one_file(db, tmp_path):
    def handler(request):
        return httpx.Response(200, content=b"same", headers={"content-type": "text/plain"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        first = await fetch_document(
            db, client, "https://x.example/a", source="s", directory=tmp_path, route="vpn"
        )
        second = await fetch_document(
            db, client, "https://x.example/a", source="s", directory=tmp_path, route="vpn"
        )
    assert first.path == second.path
    async with db.connection() as conn:
        assert (await (await conn.execute("SELECT count(*) FROM document")).fetchone())[0] == 1


@pytest.mark.parametrize(
    ("response", "reason"),
    [
        (httpx.Response(403, text="denied"), "blocked"),
        (
            httpx.Response(
                200,
                text="<html><title>Just a moment...</title></html>",
                headers={"content-type": "text/html"},
            ),
            "blocked",
        ),
        (httpx.Response(404, text="gone"), "not_found"),
        (
            httpx.Response(200, content=b"x" * 5000, headers={"content-type": "application/pdf"}),
            "too_large",
        ),
    ],
)
async def test_blocks_missing_pages_and_oversize_files_are_refused_and_never_stored(
    db, tmp_path, response, reason
):
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: response)) as client:
        with pytest.raises(DocumentRefused) as raised:
            await fetch_document(
                db,
                client,
                "https://x.example/f",
                source="s",
                directory=tmp_path,
                route="vpn",
                max_bytes=1000,
            )
    assert raised.value.reason == reason
    assert not list(tmp_path.rglob("*.*"))
    async with db.connection() as conn:
        assert (await (await conn.execute("SELECT count(*) FROM document")).fetchone())[0] == 0


async def test_an_html_page_served_where_a_file_was_expected_is_refused(db, tmp_path):
    response = httpx.Response(
        200,
        text="<html><body>Please enable JavaScript. support ID</body></html>",
        headers={"content-type": "text/html; charset=utf-8"},
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: response)) as client:
        with pytest.raises(DocumentRefused) as raised:
            await fetch_document(
                db,
                client,
                "https://rbidocs.rbi.org.in/rdocs/x/PR1.PDF",
                source="rbi",
                directory=tmp_path,
                route="direct",
            )
    assert raised.value.reason == "not_a_file"


def test_the_human_verification_wording_counts_as_a_block():
    from atlas_engine.blocks import classify

    page = b"<html><body>This question is for testing whether you are a human visitor and to prevent automated spam submission.</body></html>"
    assert classify(200, {}, page) == "blocked"


async def test_a_redirect_that_changes_the_route_or_reaches_an_internal_host_is_refused(
    db, tmp_path
):
    def to_other_host(request):
        return httpx.Response(302, headers={"location": "https://www.example.com/file.pdf"})

    def to_internal(request):
        return httpx.Response(302, headers={"location": "http://127.0.0.1/secret"})

    for handler, reason in (
        (to_other_host, "redirect_route_changed"),
        (to_internal, "redirect_internal"),
    ):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(DocumentRefused) as raised:
                await fetch_document(
                    db,
                    client,
                    "https://www.nhb.org.in/a.pdf",
                    source="nhb",
                    directory=tmp_path,
                    route="direct",
                )
        assert raised.value.reason == reason


async def test_a_same_route_redirect_is_followed_by_hand_and_the_final_url_is_recorded(
    db, tmp_path
):
    def handler(request):
        if request.url.path == "/old.pdf":
            return httpx.Response(301, headers={"location": "/new.pdf"})
        return httpx.Response(
            200, content=b"%PDF final", headers={"content-type": "application/pdf"}
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        doc = await fetch_document(
            db,
            client,
            "https://www.nhb.org.in/old.pdf",
            source="nhb",
            directory=tmp_path,
            route="direct",
        )
    assert (
        doc.final_url == "https://www.nhb.org.in/new.pdf"
        and doc.url == "https://www.nhb.org.in/old.pdf"
    )


async def test_too_many_redirects_are_refused(db, tmp_path):
    def loop(request):
        return httpx.Response(302, headers={"location": "/again"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(loop)) as client:
        with pytest.raises(DocumentRefused) as raised:
            await fetch_document(
                db,
                client,
                "https://www.nhb.org.in/a.pdf",
                source="nhb",
                directory=tmp_path,
                route="direct",
            )
    assert raised.value.reason == "too_many_redirects"


def test_look_alike_domains_do_not_get_the_direct_indian_route():
    assert (
        route_for("https://www.nhb.org.in/a.pdf") == "direct"
        and route_for("https://nhb.org.in/a.pdf") == "direct"
    )
    assert (
        route_for("https://evilnhb.org.in/a.pdf") == "vpn"
        and route_for("https://rbi.org.in.example.com/a.pdf") == "vpn"
    )
    assert (
        route_for("https://evil.gov.in.example.com/a.pdf") == "vpn"
        and route_for("https://cag.gov.in/a.pdf") == "direct"
    )


async def test_a_direct_redirect_to_a_name_that_resolves_to_a_private_address_is_refused(
    db, tmp_path
):
    def handler(request):
        return httpx.Response(302, headers={"location": "https://sneaky.nhb.org.in/file.pdf"})

    async def private(host):
        return ["10.0.0.5"]

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(DocumentRefused) as raised:
            await fetch_document(
                db,
                client,
                "https://www.nhb.org.in/a.pdf",
                source="nhb",
                directory=tmp_path,
                route="direct",
                resolver=private,
            )
    assert raised.value.reason == "redirect_internal"
