"""Server-side enrichment of one collector request: device, browser, OS, bot, referrer, UTM, path.

Only coarse, non-identifying classes are produced. The user agent and the referrer URL are not
stored: the first becomes three short labels, the second a bare host name.
"""

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from atlas_platform.ads.events import is_bot

_UTM = re.compile(r"^[a-z0-9_.+-]{1,64}$")
_HOST = re.compile(r"^[a-z0-9.-]{1,100}$")
_PATH = re.compile(r"^/[A-Za-z0-9/_\-.~%:@!$&'()*+,;=]*$")
MAX_PATH = 200


@dataclass(frozen=True)
class Client:
    device: str
    browser: str
    os: str
    is_bot: bool


def _device(ua: str) -> str:
    if "iPad" in ua or "Tablet" in ua or ("Android" in ua and "Mobile" not in ua):
        return "tablet"
    if "Mobi" in ua or "iPhone" in ua or "Android" in ua:
        return "mobile"
    return "desktop"


def _browser(ua: str) -> str:
    for marker, name in (
        ("Edg", "Edge"), ("OPR/", "Opera"), ("SamsungBrowser", "Samsung Internet"),
        ("Firefox", "Firefox"), ("FxiOS", "Firefox"), ("CriOS", "Chrome"), ("Chrome", "Chrome"),
        ("Safari", "Safari"),
    ):  # fmt: skip
        if marker in ua:
            return name
    return "Other"


def _os(ua: str) -> str:
    for marker, name in (
        ("iPhone", "iOS"), ("iPad", "iOS"), ("iPod", "iOS"), ("Android", "Android"),
        ("Windows", "Windows"), ("CrOS", "ChromeOS"), ("Macintosh", "macOS"),
        ("Mac OS X", "macOS"), ("Linux", "Linux"),
    ):  # fmt: skip
        if marker in ua:
            return name
    return "Other"


def classify(user_agent: str | None) -> Client:
    ua = user_agent or ""
    return Client(_device(ua), _browser(ua), _os(ua), is_bot(user_agent))


def _bare_host(host: str) -> str:
    host = host.lower().rstrip(".").split(":")[0]
    return host.removeprefix("www.")


def domain_of(url: str | None) -> str | None:
    """The host of an absolute URL without `www.`, or None when it is not one."""
    try:
        host = urlsplit(url or "").hostname
    except ValueError:
        return None
    host = _bare_host(host or "")
    return host if _HOST.match(host) and "." in host else None


def referrer_domain(ref: str | None, own_host: str) -> str:
    """The referring site's host, or 'direct' (no referrer, unparseable, or our own site)."""
    host = domain_of(ref)
    if host is None or host == _bare_host(own_host):
        return "direct"
    return host


def clean_utm(value: str | None) -> str | None:
    v = (value or "").strip().lower()
    return v if _UTM.match(v) else None


def clean_path(path: str | None) -> str | None:
    """A site path without query or fragment (they can carry an email or a token), or None."""
    p = (path or "").split("?", 1)[0].split("#", 1)[0]
    if len(p) > MAX_PATH or p.startswith("//") or not _PATH.match(p):
        return None
    return p
