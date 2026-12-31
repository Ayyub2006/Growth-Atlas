"""The VPN rule: a source marked `network: vpn` is fetched only through the proxy, and only while its exit is
a recognised real country matching that source's own `vpn_exit` policy (`"us"`, the default, or `"not_india"`
for the PrivadoVPN rotation Nash approved 2026-12-01 for MagicBricks/Square Yards; see the amendment in their
access decisions). Any answer that isn't a recognised country - HTML, a block page, an empty body, malformed
JSON - counts as no vote at all, never as a pass for either policy.

Nothing here ever falls back to the direct (Indian) connection.
"""

from __future__ import annotations

import json
from typing import Literal

import httpx

EXIT_CHECKS = ("https://ifconfig.co/country", "https://ipinfo.io/country", "https://api.country.is")
EXIT_CHECK_TIMEOUT = 12.0
US_NAMES = {"united states", "us", "usa", "united states of america"}
INDIA_NAMES = {"india", "in"}
# Every country PrivadoVPN's SOCKS5 proxy can exit through (its full location list, 2026-12-01) plus US/India,
# as alpha-2 code and the name these geolocation services actually return. An answer matching none of this is
# treated as unrecognised, not as "not India" - that is what keeps the not_india policy fail-closed.
OTHER_RECOGNISED_COUNTRIES = {
    "nl": "netherlands", "gr": "greece", "nz": "new zealand", "th": "thailand", "rs": "serbia",
    "de": "germany", "sk": "slovakia", "be": "belgium", "ro": "romania", "hu": "hungary",
    "ar": "argentina", "dk": "denmark", "ie": "ireland", "fi": "finland", "hk": "hong kong",
    "tr": "turkey", "id": "indonesia", "il": "israel", "za": "south africa", "my": "malaysia",
    "ua": "ukraine", "pt": "portugal", "si": "slovenia", "gb": "united kingdom", "es": "spain",
    "ph": "philippines", "mx": "mexico", "it": "italy", "ca": "canada", "ru": "russia",
    "no": "norway", "fr": "france", "cz": "czechia", "is": "iceland", "lv": "latvia",
    "br": "brazil", "kr": "south korea", "sg": "singapore", "bg": "bulgaria", "se": "sweden",
    "au": "australia", "tw": "taiwan", "al": "albania", "jp": "japan", "at": "austria",
    "pl": "poland", "ch": "switzerland",
}  # fmt: skip
RECOGNISED_COUNTRIES = (
    US_NAMES
    | INDIA_NAMES
    | set(OTHER_RECOGNISED_COUNTRIES)
    | set(OTHER_RECOGNISED_COUNTRIES.values())
)
MIN_US_VOTES = (
    2  # geolocation databases disagree about provider-registered locations; most must agree
)


def _country_text(country_text: str) -> str:
    text = country_text.strip()
    if text.startswith("{"):
        try:
            parsed = json.loads(text)
        except ValueError:
            return ""
        if not isinstance(parsed, dict):
            return ""
        text = str(parsed.get("country") or "")
    return text.strip().lower()


def _is_recognised_country(country_text: str) -> bool:
    return _country_text(country_text) in RECOGNISED_COUNTRIES


def vpn_exit_is_us(country_text: str) -> bool:
    return _country_text(country_text) in US_NAMES


def vpn_exit_is_india(country_text: str) -> bool:
    return _country_text(country_text) in INDIA_NAMES


async def exit_country(proxy_client: httpx.AsyncClient, url: str = EXIT_CHECKS[0]) -> str | None:
    """What one geolocation service says about the proxy's exit, or None when it cannot be reached."""
    try:
        response = await proxy_client.get(url, timeout=EXIT_CHECK_TIMEOUT)
    except httpx.HTTPError:
        return None
    return response.text.strip()[:200] if response.status_code == 200 else None


async def vpn_ready(
    proxy_client: httpx.AsyncClient | None, required: Literal["us", "not_india"] = "us"
) -> bool:
    """True only when a proxy exists, answers, and most geolocation services recognise its exit as meeting
    `required`: a US exit for the default `"us"` policy, or any recognised country except India for
    `"not_india"`. An unrecognised answer (HTML, empty, malformed JSON) is never counted toward either."""
    if proxy_client is None:
        return False
    answers = [await exit_country(proxy_client, url) for url in EXIT_CHECKS]
    recognised = [a for a in answers if a is not None and _is_recognised_country(a)]
    if len(recognised) < MIN_US_VOTES:
        return False
    passes = vpn_exit_is_us if required == "us" else (lambda a: not vpn_exit_is_india(a))
    return sum(1 for a in recognised if passes(a)) >= MIN_US_VOTES
