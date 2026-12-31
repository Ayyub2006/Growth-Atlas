"""A local site running in its own thread, so a separate OS process can crawl it."""

import asyncio
import threading
import time

from aiohttp import web

PAGE = "<html><body><h1>3 BHK Bopal</h1><p>Price 85 lakh</p></body></html>"
CHALLENGE = (
    "<html><head><title>Just a moment...</title></head><body>"
    "<script src='/cdn-cgi/challenge-platform/h/g/orchestrate'></script></body></html>"
)


class ThreadedSite:
    def __init__(self, pages: int = 12, page_delay: float = 0.0):
        self.pages, self.page_delay = pages, page_delay
        self.hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()
        self._ready = threading.Event()
        self._stop: asyncio.Event | None = None
        self.port = 0

    def times(self, prefix: str) -> list[float]:
        with self._lock:
            return sorted(
                t for path, ts in self.hits.items() if path.startswith(prefix) for t in ts
            )

    def count(self, path: str) -> int:
        with self._lock:
            return len(self.hits.get(path, []))

    def _record(self, path: str) -> None:
        with self._lock:
            self.hits.setdefault(path, []).append(time.monotonic())

    async def _serve(self) -> None:
        @web.middleware
        async def track(request, handler):
            self._record(request.path)
            return await handler(request)

        async def sitemap(request):
            urls = "".join(
                f"<url><loc>http://127.0.0.1:{self.port}/p/{i}</loc></url>"
                for i in range(self.pages)
            )
            body = f'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'
            return web.Response(text=body, content_type="application/xml")

        async def page(request):
            if self.page_delay:
                await asyncio.sleep(self.page_delay)
            return web.Response(text=PAGE, content_type="text/html")

        async def challenge(request):
            return web.Response(text=CHALLENGE, content_type="text/html")

        async def no_robots(request):
            return web.Response(status=404, text="")

        app = web.Application(middlewares=[track])
        app.router.add_get("/robots.txt", no_robots)
        app.router.add_get("/sitemap.xml", sitemap)
        app.router.add_get("/p/{i}", page)
        app.router.add_get("/challenge", challenge)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        self.port = runner.addresses[0][1]
        self._stop = asyncio.Event()
        self._ready.set()
        await self._stop.wait()
        await runner.cleanup()

    def start(self) -> None:
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=lambda: self._loop.run_until_complete(self._serve()), daemon=True
        )
        self._thread.start()
        assert self._ready.wait(10), "site failed to start"

    def stop(self) -> None:
        self._loop.call_soon_threadsafe(self._stop.set)
        self._thread.join(10)
