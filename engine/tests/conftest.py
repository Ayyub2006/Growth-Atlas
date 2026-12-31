import os
import uuid
from pathlib import Path

import psycopg
import pytest
import pytest_asyncio

from atlas_engine.db import create_pool


def _load_dotenv() -> None:
    env = Path(__file__).resolve().parents[1] / ".env"
    if not env.exists():
        return
    for line in env.read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


@pytest.fixture(scope="session")
def database_url() -> str:
    _load_dotenv()
    return os.environ["DATABASE_URL"]


@pytest_asyncio.fixture
async def schema_name(database_url: str):
    name = f"t_{uuid.uuid4().hex[:12]}"
    async with await psycopg.AsyncConnection.connect(database_url, autocommit=True) as conn:
        await conn.execute(f"CREATE SCHEMA {name}")
    yield name
    async with await psycopg.AsyncConnection.connect(database_url, autocommit=True) as conn:
        await conn.execute(f"DROP SCHEMA {name} CASCADE")


@pytest_asyncio.fixture
async def pool(database_url: str, schema_name: str):
    created = await create_pool(database_url, schema=schema_name)
    yield created
    await created.close()


@pytest_asyncio.fixture
async def db(pool):
    from atlas_engine.db import migrate

    await migrate(pool)
    return pool


class RobotsServer:
    """Local HTTP server whose /robots.txt response is configurable per test."""

    def __init__(self):
        self.status = 200
        self.body = ""
        self.delay = 0.0
        self.hits = 0
        self.base = ""

    def url(self, path: str) -> str:
        return f"{self.base}{path}"


@pytest_asyncio.fixture
async def robots_server():
    import asyncio

    from aiohttp import web
    from aiohttp.test_utils import TestServer

    state = RobotsServer()

    async def handler(request: web.Request) -> web.Response:
        state.hits += 1
        if state.delay:
            await asyncio.sleep(state.delay)
        return web.Response(status=state.status, text=state.body, content_type="text/plain")

    app = web.Application()
    app.router.add_get("/robots.txt", handler)
    server = TestServer(app)
    await server.start_server()
    state.base = f"http://127.0.0.1:{server.port}"
    yield state
    await server.close()


class Site:
    """Local hostile-ish site: redirects, bombs, challenges, slow responses, conditional GET."""

    def __init__(self):
        self.hits: dict[str, int] = {}
        self.robots_status = 404
        self.robots_body = ""
        self.base = ""
        self.port = 0
        self.ua_seen: list[str] = []
        self.flaky_calls = 0

    def url(self, path: str) -> str:
        return f"{self.base}{path}"

    def count(self, path: str) -> int:
        return self.hits.get(path, 0)


@pytest_asyncio.fixture
async def site():
    import asyncio
    import gzip

    from aiohttp import web
    from aiohttp.test_utils import TestServer

    state = Site()
    page = "<html><body><h1>3 BHK Bopal</h1><p>Price 85 lakh</p></body></html>"
    challenge = (
        "<html><head><title>Just a moment...</title></head><body>"
        "<script src='/cdn-cgi/challenge-platform/h/g/orchestrate'></script></body></html>"
    )

    @web.middleware
    async def count(request, handler):
        state.hits[request.path] = state.hits.get(request.path, 0) + 1
        state.ua_seen.append(request.headers.get("User-Agent", ""))
        return await handler(request)

    async def robots(request):
        return web.Response(
            status=state.robots_status, text=state.robots_body, content_type="text/plain"
        )

    async def ok(request):
        return web.Response(text=page, content_type="text/html")

    async def js_page(request):  # a price that exists only after JavaScript runs
        return web.Response(
            text="<html><body><div id='p'></div><script>document.getElementById('p').textContent='3 BHK Satellite 55 L';</script></body></html>",
            content_type="text/html",
        )

    async def redirect_away(
        request,
    ):  # same server, different hostname: leaves a source's allowed hosts
        raise web.HTTPFound(f"http://localhost:{state.port}/ok")

    async def uses_redirecting_script(request):
        return web.Response(
            text="<html><body><script src='/redirecting-script.js'></script></body></html>",
            content_type="text/html",
        )

    async def redirecting_script(request):
        raise web.HTTPFound(f"http://localhost:{state.port}/ok")

    async def gone(request):
        return web.Response(status=404, text="nope")

    async def limited(request):
        return web.Response(status=429, headers={"Retry-After": "120"}, text="slow down")

    async def challenged(request):
        return web.Response(text=challenge, content_type="text/html")

    async def redirect_ok(request):
        raise web.HTTPFound("/ok")

    async def redirect_foreign(request):
        raise web.HTTPFound(f"http://localhost:{state.port}/ok")

    async def redirect_loop(request):
        raise web.HTTPFound("/redirect-loop")

    async def huge(request):
        return web.Response(body=b"a" * (11 * 1024 * 1024), content_type="text/html")

    async def bomb(request):
        packed = gzip.compress(b"0" * (60 * 1024 * 1024))
        return web.Response(
            body=packed, headers={"Content-Encoding": "gzip"}, content_type="text/html"
        )

    async def etag(request):
        if request.headers.get("If-None-Match") == '"v1"':
            return web.Response(status=304, headers={"ETag": '"v1"'})
        return web.Response(text=page, content_type="text/html", headers={"ETag": '"v1"'})

    async def slow(request):
        await asyncio.sleep(2)
        return web.Response(text=page, content_type="text/html")

    async def flaky(request):
        state.flaky_calls += 1
        if state.flaky_calls == 1:
            return web.Response(status=500, text="boom")
        return web.Response(text=page, content_type="text/html")

    async def badpdf(request):
        return web.Response(body=b"%PDF-1.4 truncated nonsense", content_type="application/pdf")

    listing_html = (
        "<html><body>"
        '<div class="card"><a class="t" href="/p/1">3 BHK in Bopal</a><span class="price">₹ 85 Lakh</span>'
        '<span class="area">1200 sq ft (carpet)</span><span class="loc">Bopal, Ahmedabad</span></div>'
        '<div class="card"><a class="t" href="/p/2">2 BHK in Shela</a><span class="price">52 Lakh</span>'
        '<span class="area">900 sq ft</span><span class="loc">Shela</span></div>'
        '<div class="card"><a class="t" href="/p/3">Plot in Sanand</a><span class="price">1.2 Cr</span>'
        '<span class="area">200 sq yd</span><span class="loc">Sanand</span></div>'
        '<div class="card"><a class="t" href="/p/4">Spacious flat, call now</a></div>'
        "</body></html>"
    )

    def twelve(price_class):
        cards = "".join(
            f'<div class="card"><a class="t" href="/p/{i}">3 BHK in Bopal {i}</a>'
            f'<span class="{price_class}">₹ {80 + i} Lakh</span><span class="area">1200 sq ft</span>'
            '<span class="loc">Bopal</span></div>'
            for i in range(12)
        )
        return f"<html><body>{cards}</body></html>"

    async def listing12(request):
        return web.Response(text=twelve("price"), content_type="text/html")

    async def listing12_renamed(request):
        return web.Response(text=twelve("cost-v2"), content_type="text/html")

    async def empty_listing(request):
        return web.Response(
            text="<html><body><div class='renamed-card'>x</div></body></html>",
            content_type="text/html",
        )

    async def listing(request):
        return web.Response(text=listing_html, content_type="text/html")

    async def chain1(request):
        raise web.HTTPFound("/chain2")

    async def chain2(request):
        raise web.HTTPFound("/ok")

    async def binary(request):
        return web.Response(body=b"\x89PNG", content_type="image/png")

    app = web.Application(middlewares=[count])
    app.router.add_get("/robots.txt", robots)
    app.router.add_get("/js", js_page)
    app.router.add_get("/redirect-away", redirect_away)
    app.router.add_get("/uses-redirecting-script", uses_redirecting_script)
    app.router.add_get("/redirecting-script.js", redirecting_script)
    app.router.add_get("/flaky", flaky)
    app.router.add_get("/chain1", chain1)
    app.router.add_get("/listing", listing)
    app.router.add_get("/empty-listing", empty_listing)
    app.router.add_get("/listing12", listing12)
    app.router.add_get("/listing12-renamed", listing12_renamed)
    app.router.add_get("/badpdf", badpdf)
    app.router.add_get("/chain2", chain2)
    for path, handler in {
        "/ok": ok,
        "/a": ok,
        "/b": ok,
        "/c": ok,
        "/gone": gone,
        "/limited": limited,
        "/challenge": challenged,
        "/redirect-ok": redirect_ok,
        "/redirect-foreign": redirect_foreign,
        "/redirect-loop": redirect_loop,
        "/huge": huge,
        "/bomb": bomb,
        "/etag": etag,
        "/slow": slow,
        "/image": binary,
    }.items():
        app.router.add_get(path, handler)
    server = TestServer(app)
    await server.start_server()
    state.port = server.port
    state.base = f"http://127.0.0.1:{server.port}"
    yield state
    await server.close()


@pytest_asyncio.fixture
async def db_url_pool(database_url, schema_name):
    from atlas_engine.db import migrate

    tiny = await create_pool(database_url, schema=schema_name, max_size=1)
    await migrate(tiny)
    yield tiny
    await tiny.close()


@pytest.fixture
def ft():
    from envkit import FakeTime

    return FakeTime()


@pytest.fixture
def wall():
    from envkit import WallClock

    return WallClock()


@pytest_asyncio.fixture
async def env(db, tmp_path, ft, wall):
    from envkit import build_env

    built = build_env(db, tmp_path, ft, wall)
    yield built
    await built.client.aclose()


@pytest.fixture
def sync_schema(database_url):
    name = f"t_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute(f"CREATE SCHEMA {name}")
    yield name
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute(f"DROP SCHEMA {name} CASCADE")
