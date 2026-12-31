"""Gujarat Jantri (garvi) hierarchy tracker: district > taluka > village, with what is listed and what is pending.

The calculator is an ASP.NET page whose dropdowns chain through postbacks. This module only reads the option
lists (no personal data) and records progress; rate lookups are a separate, still pending, step.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import time

import httpx
from selectolax.lexbor import LexborHTMLParser

from atlas_engine.pacing import THROTTLE_STATUSES, AdaptivePacer

LEVELS = ("district", "taluka", "village")
PLACEHOLDERS = {
    "-select-",
    "---select district---",
    "---select type---",
    "== select ==",
    "select",
    "--",
}
CHALLENGE = re.compile(
    r"captcha|are you a (?:robot|human)|bot detected|access denied|unusual traffic", re.IGNORECASE
)
PREFIX = {"district": "d", "taluka": "t", "village": "v"}


def parse_hidden(html: str) -> dict[str, str]:
    tree = LexborHTMLParser(html)
    return {
        n.attributes["name"]: n.attributes.get("value") or ""
        for n in tree.css("input[type=hidden]")
        if n.attributes.get("name")
    }


def form_state(html: str) -> dict[str, str]:
    """What a browser would submit: hidden and text inputs (not disabled) and each select's chosen option."""
    tree = LexborHTMLParser(html)
    state: dict[str, str] = {}
    for node in tree.css("input"):
        name = node.attributes.get("name")
        kind = (node.attributes.get("type") or "text").lower()
        if (
            name
            and kind in ("hidden", "text", "number", "search")
            and "disabled" not in node.attributes
        ):
            state[name] = node.attributes.get("value") or ""
    for select in tree.css("select"):
        name = select.attributes.get("name")
        if not name:
            continue
        chosen = select.css_first("option[selected]") or select.css_first("option")
        state[name] = (chosen.attributes.get("value") or "") if chosen else ""
    return state


def read_rates(html: str) -> tuple[str, str, str]:
    """The j1, j2, c1 boxes exactly as the page shows them (they are disabled inputs, so not in form_state)."""
    values = {}
    for node in LexborHTMLParser(html).css("input"):
        short = (node.attributes.get("name") or "").split("$")[-1]
        if short in ("j1", "j2", "c1"):
            values[short] = node.attributes.get("value") or ""
    return values.get("j1", ""), values.get("j2", ""), values.get("c1", "")


def has_alert(html: str) -> bool:
    return bool(re.search(r"alert\(", html))


def parse_selects(html: str) -> dict[str, list[tuple[str, str]]]:
    """Select options keyed by the control's short name (ctl00$MainContent$cmbTaluka -> cmbTaluka)."""
    out = {}
    for select in LexborHTMLParser(html).css("select"):
        name = (select.attributes.get("name") or "").split("$")[-1]
        out[name] = [
            (o.attributes.get("value") or "", (o.text() or "").strip())
            for o in select.css("option")
        ]
    return out


def real_options(options: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return [
        (value, text)
        for value, text in options
        if value not in {"", "-1", "0"} and text.strip().casefold() not in PLACEHOLDERS
    ]


def detect_challenge(html: str) -> bool:
    return bool(CHALLENGE.search(html))


def node_id(level: str, *codes: str) -> str:
    return f"{PREFIX[level]}:{':'.join(codes)}"


def _child_level(level: str) -> str:
    return LEVELS[LEVELS.index(level) + 1]


async def record_children(
    pool,
    parent_level: str,
    parent_id: str,
    parent_code: str,
    options: list[tuple[str, str]],
    parent_name: str | None = None,
) -> int:
    """Upsert the parent as done and its children as pending (existing child progress is kept)."""
    child_level = _child_level(parent_level)
    path = parent_id.split(":")[1:]
    options = real_options(options)
    async with pool.connection() as conn:
        await conn.execute(
            "INSERT INTO jantri_node (node_id, level, parent_id, code, name, status, children, fetched_at) "
            "VALUES (%s, %s, NULL, %s, %s, 'done', %s, now()) "
            "ON CONFLICT (node_id) DO UPDATE SET status = 'done', children = EXCLUDED.children, "
            "fetched_at = now()",
            (parent_id, parent_level, parent_code, parent_name or parent_code, len(options)),
        )
        for code, name in options:
            await conn.execute(
                "INSERT INTO jantri_node (node_id, level, parent_id, code, name) VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (node_id) DO UPDATE SET name = EXCLUDED.name, parent_id = EXCLUDED.parent_id",
                (node_id(child_level, *path, code), child_level, parent_id, code, name),
            )
    return len(options)


async def pending_nodes(pool, level: str) -> list[dict]:
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT node_id, code, name, parent_id FROM jantri_node WHERE level = %s AND status = 'pending' "
            "ORDER BY node_id",
            (level,),
        )
        return [
            {"node_id": r[0], "code": r[1], "name": r[2], "parent_id": r[3]}
            for r in await cur.fetchall()
        ]


# ---- polite client -------------------------------------------------------------------------------------------

URL = "https://garvi.gujarat.gov.in/FrmStampDutyCalculation_New.aspx"
PACE_SECONDS = 3.0
PACE_CEILING_FACTOR = 10  # the pacer may slow itself down to ten times the base pace
MAX_ATTEMPTS = 3
MAX_REOPENS = 2  # session re-opens allowed per village
MAX_ESCALATIONS = 3  # slowdowns in one run before the run stops for the day
FIELD = "ctl00$MainContent$"


class ChallengeDetected(RuntimeError):
    """A captcha or bot-protection page appeared. The source stops; nothing is solved or bypassed."""


class SessionExpired(RuntimeError):
    """The server forgot the ViewState session (a page without the calculator's dropdowns); re-open and redo the village."""


class SourceDegraded(RuntimeError):
    """The site keeps slowing down or erroring across the run; stop for the day and let the cap demote itself."""


class UpstreamUnavailable(RuntimeError):
    """The site kept erroring or timing out; the run stops (and the supervisor backs off) instead of hammering it."""


class BudgetExhausted(RuntimeError):
    pass


def _log_fault(kind: str, detail: str, request_no: int) -> None:
    """One structured line per transient fault so a slowdown can be diagnosed afterwards (stderr goes to the job log)."""
    print(
        json.dumps(
            {"event": "jantri_fault", "kind": kind, "detail": detail, "request": request_no}
        ),
        file=sys.stderr,
    )


def _retry_after(response) -> float | None:
    """Seconds from a numeric Retry-After header; dates and junk are ignored."""
    value = response.headers.get("Retry-After", "")
    return float(value) if value.strip().isdigit() else None


class JantriClient:
    def __init__(
        self, http, user_agent: str, *, max_requests: int, sleep, pace: float = PACE_SECONDS
    ):
        self._http = http
        self._ua = user_agent
        self._max = max_requests
        self._sleep = sleep
        self._pacer = AdaptivePacer(pace, ceiling=pace * PACE_CEILING_FACTOR)
        self.requests = 0
        self.errors = 0  # transient failures (network errors, 429, 5xx) seen in this run
        self._html = ""

    async def _send(self, **kwargs) -> str:
        """One page fetch with polite retries: errors and throttling slow the pacer; a challenge page stops everything."""
        if self._pacer.escalations >= MAX_ESCALATIONS:
            raise SourceDegraded(
                f"{self._pacer.escalations} slowdowns in this run; stopping for the day"
            )
        for _ in range(MAX_ATTEMPTS):
            if self.requests >= self._max:
                raise BudgetExhausted(f"request budget of {self._max} used")
            if self.requests:
                await self._sleep(self._pacer.delay())
            self.requests += 1
            started = time.monotonic()
            try:
                response = await self._http.request(
                    url=URL, headers={"User-Agent": self._ua}, **kwargs
                )
            except httpx.TransportError as exc:
                self.errors += 1
                _log_fault("transport", type(exc).__name__, self.requests)
                self._pacer.observe(latency=time.monotonic() - started, ok=False)
                continue
            self._pacer.observe_status(
                response.status_code,
                latency=time.monotonic() - started,
                retry_after=_retry_after(response),
            )
            if response.status_code in THROTTLE_STATUSES:
                self.errors += 1
                _log_fault("status", str(response.status_code), self.requests)
                continue
            response.raise_for_status()
            if detect_challenge(response.text):
                raise ChallengeDetected(f"challenge page at request {self.requests}")
            if kwargs.get("method") == "POST" and "__VIEWSTATE" not in response.text:
                raise SessionExpired(f"calculator state lost at request {self.requests}")
            self._html = response.text
            return self._html
        raise UpstreamUnavailable(f"no usable response after {MAX_ATTEMPTS} attempts")

    @property
    def html(self) -> str:
        return self._html

    @property
    def escalations(self) -> int:
        return self._pacer.escalations

    async def open(self) -> dict[str, list[tuple[str, str]]]:
        await self._send(method="GET")
        return parse_selects(self._html)

    async def select(
        self, control: str, value: str, **others: str
    ) -> dict[str, list[tuple[str, str]]]:
        """Post a dropdown change from the current page state; returns the page's selects."""
        data = {
            **form_state(self._html),
            **{FIELD + k: v for k, v in others.items()},
            FIELD + control: value,
            "__EVENTTARGET": FIELD + control,
            "__EVENTARGUMENT": "",
        }
        await self._send(method="POST", data=data)
        return parse_selects(self._html)


async def catalogue_district(
    pool, client: JantriClient, district_code: str, district_name: str
) -> dict:
    """List talukas and then villages for one district, recording progress as it goes."""
    selects = await client.open()
    districts = real_options(selects.get("cmbDistrict", []))
    await record_districts(pool, districts)
    names = dict(districts)
    selects = await client.select("cmbDistrict", district_code)
    if (
        "cmbTaluka" not in selects
    ):  # the page did not behave as expected: do not call this district done
        await mark_failed(
            pool, node_id("district", district_code), "taluka list missing in response"
        )
        return {"talukas": 0, "villages": 0, "requests": client.requests, "failed": True}
    talukas = real_options(selects.get("cmbTaluka", []))
    district_node = node_id("district", district_code)
    await record_children(
        pool,
        "district",
        district_node,
        district_code,
        talukas,
        names.get(district_code, district_name),
    )
    villages_found = 0
    for code, _ in talukas:
        try:
            selects = await client.select("cmbTaluka", code, cmbDistrict=district_code)
        except (
            SessionExpired
        ):  # the server forgot us: note this taluka, reopen the district, carry on
            selects = {}
            await client.open()
            await client.select("cmbDistrict", district_code)
        if "cmbVillage" not in selects:
            await mark_failed(
                pool, node_id("taluka", district_code, code), "village list missing in response"
            )
            continue
        villages_found += await record_children(
            pool,
            "taluka",
            node_id("taluka", district_code, code),
            code,
            selects.get("cmbVillage", []),
        )
    return {"talukas": len(talukas), "villages": villages_found, "requests": client.requests}


async def mark_failed(pool, node: str, note: str) -> None:
    async with pool.connection() as conn:
        await conn.execute(
            "UPDATE jantri_node SET status = 'failed', note = %s, fetched_at = now() WHERE node_id = %s",
            (note, node),
        )


async def record_districts(pool, options: list[tuple[str, str]]) -> None:
    async with pool.connection() as conn:
        for code, name in options:
            await conn.execute(
                "INSERT INTO jantri_node (node_id, level, parent_id, code, name) VALUES (%s, 'district', NULL, %s, %s) "
                "ON CONFLICT (node_id) DO UPDATE SET name = EXCLUDED.name",
                (node_id("district", code), code, name),
            )


async def status_counts(pool) -> list[tuple[str, str, int]]:
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT level, status, count(*) FROM jantri_node GROUP BY level, status ORDER BY 1, 2"
        )
        return [(r[0], r[1], r[2]) for r in await cur.fetchall()]


# ---- rate collection -------------------------------------------------------------------------------------------

ARTICLE = "74-5"  # 20(a) Conveyance - Immovable Property
TYPE_ORDER = (
    "1",
    "3",
    "5",
    "2",
    "4",
)  # T.P/F.P urban, survey urban, rural, city survey, block urban
TALUKA_PRIORITY = {
    "101": 0,
    "102": 1,
    "103": 2,
    "1": 3,
    "2": 4,
}  # AMC, AUDA revenue, AUDA TP, city, Daskroi first


# Quick pass: the land types that matter for residential and commercial value, first survey only.
CORE_LANDTYPES = frozenset({"51", "52", "53", "54", "55", "101", "102", "103", "104", "107", "108"})
# The cheapest useful pass: residential land and flats (urban) and residential land (rural).
QUICK_LANDTYPES = frozenset({"51", "52", "101", "107"})
SKIP_TYPE_AFTER = (
    8  # failures with no success in a taluka before that property type is no longer tried there
)


def _picks(surveys: list[tuple[str, str]], count: int = 3) -> list[tuple[str, str]]:
    """First, middle and last survey offered, without repeats."""
    chosen = [surveys[0], surveys[len(surveys) // 2], surveys[-1]][:count]
    return list(dict.fromkeys(chosen))


async def _ensure_context(client: JantriClient, district: str, taluka: str, village: str) -> None:
    ctx = getattr(client, "ctx", None)
    if ctx is None:
        await client.open()
        await client.select("cmbArticle", ARTICLE)
        await client.select("cmbDistrict", district)
        ctx = (district, None, None)
    if ctx[0] != district:
        await client.select("cmbDistrict", district)
        ctx = (district, None, None)
    if ctx[1] != taluka:
        await client.select("cmbTaluka", taluka)
        ctx = (district, taluka, None)
    if ctx[2] != village:
        await client.select("cmbVillage", village)
        ctx = (district, taluka, village)
    client.ctx = ctx


async def _record_rates(pool, node: str, rows: list[dict]) -> None:
    async with pool.connection() as conn:
        for row in rows:
            await conn.execute(
                "INSERT INTO jantri_rate (node_id, type_code, type_text, landtype_code, landtype_text, survey_code, "
                "survey_count, j1, j2, c1, article_code, observed_at, status, page_sha256) "
                "VALUES (%(node_id)s, %(type_code)s, %(type_text)s, %(landtype_code)s, %(landtype_text)s, "
                "%(survey_code)s, %(survey_count)s, %(j1)s, %(j2)s, %(c1)s, %(article_code)s, now(), "
                "%(status)s, %(page_sha256)s) "
                "ON CONFLICT DO NOTHING",
                row,
            )
        await conn.execute(
            "UPDATE jantri_node SET rates_status = %s, fetched_at = now() WHERE node_id = %s",
            ("done" if any(r["status"] == "ok" for r in rows) else "blocked", node),
        )


def _row(
    node, type_code, type_text, land_code, land_text, survey_code, count, rates, status, html
) -> dict:
    return {
        "node_id": node, "type_code": type_code, "type_text": type_text, "landtype_code": land_code,
        "landtype_text": land_text, "survey_code": survey_code, "survey_count": count,
        "j1": rates[0], "j2": rates[1], "c1": rates[2], "article_code": ARTICLE, "status": status,
        "page_sha256": hashlib.sha256(html.encode()).hexdigest(),
    }  # fmt: skip


def ordered_types(stats: dict, district: str, taluka: str) -> list[str]:
    """Property types best-first for this district and taluka: most worked first, fewest failures next, then the default order."""

    def rank(type_code: str) -> tuple[int, int]:
        failed, worked = stats.get((district, taluka, type_code), (0, 0))
        return -worked, failed

    return sorted(TYPE_ORDER, key=rank)  # sorted is stable: ties keep TYPE_ORDER


async def load_type_stats(pool) -> dict[tuple[str, str, str], tuple[int, int]]:
    """(district, taluka, type) -> (failed villages, worked villages) from the last 30 days of stored rates, so every run starts warm
    and a transient outage cannot blacklist a type forever."""
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT split_part(node_id, ':', 2), split_part(node_id, ':', 3), type_code, "
            "count(DISTINCT node_id) FILTER (WHERE status <> 'ok'), count(DISTINCT node_id) FILTER (WHERE status = 'ok') "
            "FROM jantri_rate WHERE observed_at > now() - interval '30 days' GROUP BY 1, 2, 3"
        )
        return {
            (d, t, code): (failed, worked) for d, t, code, failed, worked in await cur.fetchall()
        }


async def collect_village_rates(
    client: JantriClient, pool, district: str, taluka: str, village: str, mode: str = "quick"
) -> list[dict]:
    """One village's rates. quick: core land types, first survey. deep: every land type, first, middle and last survey.

    A property type that fails SKIP_TYPE_AFTER times in a taluka without ever working is no longer tried there.
    """
    await _ensure_context(client, district, taluka, village)
    node = node_id("village", district, taluka, village)
    rows: list[dict] = []
    stats = client.__dict__.setdefault("type_stats", {})
    if not client.__dict__.get("stats_loaded"):
        client.__dict__["stats_loaded"] = True
        stats.update(await load_type_stats(pool))
    for type_code in ordered_types(stats, district, taluka):
        failed, worked = stats.get((district, taluka, type_code), (0, 0))
        if failed >= SKIP_TYPE_AFTER and worked == 0:
            continue
        before = len(rows)
        selects = await client.select("drpType", type_code)
        type_text = dict(selects.get("drpType", [])).get(type_code, type_code)
        lands = real_options(selects.get("cmbLandtype", []))
        if mode in ("quick", "standard"):
            wanted = QUICK_LANDTYPES if mode == "quick" else CORE_LANDTYPES
            lands = [land for land in lands if land[0] in wanted]
        for index, (land_code, land_text) in enumerate(lands):
            selects = await client.select("cmbLandtype", land_code)
            surveys = real_options(selects.get("cmbsurvey", []))
            if not surveys:
                if index == 0 and has_alert(client.html):
                    rows.append(
                        _row(
                            node,
                            type_code,
                            type_text,
                            land_code,
                            land_text,
                            "*",
                            0,
                            ("", "", ""),
                            "no_data",
                            client.html,
                        )
                    )
                    break  # the site rejects this type for this village; skip the rest of its land types
                continue
            for survey_code, _ in surveys[:1] if mode in ("quick", "standard") else _picks(surveys):
                await client.select("cmbsurvey", survey_code)
                rows.append(
                    _row(node, type_code, type_text, land_code, land_text, survey_code, len(surveys),
                         read_rates(client.html), "ok", client.html)
                )  # fmt: skip
        worked_now = any(r["status"] == "ok" for r in rows[before:])
        stats[(district, taluka, type_code)] = (
            failed + (0 if worked_now else 1),
            worked + (1 if worked_now else 0),
        )
        if worked_now and mode == "quick":
            break  # 97% of villages use one property type; a later standard pass looks for the rest
    await _record_rates(pool, node, rows)
    return rows


async def _village_with_reopen(client, pool, district, taluka, village, mode) -> list[dict]:
    """A forgotten session is not a server fault: reopen the calculator and redo the village (bounded)."""
    for attempt in range(MAX_REOPENS + 1):
        try:
            return await collect_village_rates(client, pool, district, taluka, village, mode)
        except SessionExpired:
            client.ctx = None  # force a fresh open and re-selection of district, taluka and village
            if attempt == MAX_REOPENS:
                raise UpstreamUnavailable("session keeps expiring") from None
    raise AssertionError("unreachable")


async def collect_rates(
    pool,
    client: JantriClient,
    district: str,
    mode: str = "quick",
    flush=None,
    limit: int | None = None,
    flushed: int = 0,
) -> dict:
    """Walk pending villages of a district in priority order; resumable; stops on budget or challenge.

    `client` is shared across many calls in a real run (cli.py's jantri-rates command calls this once per district
    visited, reusing one JantriClient so `client.requests` is cumulative for the whole run). `flushed` is how much
    of that cumulative count the caller has already reported via `flush`; starting it at 0 on every call (ERR-025)
    re-added the client's WHOLE running total each time, not just the new requests since the last flush. The final
    value is returned as `summary["flushed"]` so the caller can carry it into the next call.
    """
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT node_id, value_score FROM jantri_node WHERE level = 'village' AND rates_status = 'pending' "
            "AND node_id LIKE %s",
            (f"v:{district}:%",),
        )
        value = dict(await cur.fetchall())
    pending = list(value)

    def order(node: str) -> tuple[int, int, int]:
        _, _, taluka, village = node.split(
            ":"
        )  # most valuable first, then urban talukas, then code
        return (
            -value[node],
            TALUKA_PRIORITY.get(taluka, 9),
            int(village) if village.isdigit() else 0,
        )

    pending.sort(key=order)
    pending = pending[:limit] if limit else pending
    summary = {"villages_attempted": 0, "villages_done": 0, "villages_blocked": 0, "stopped": None}

    async def flush_usage() -> None:
        nonlocal flushed
        if flush is not None and client.requests > flushed:
            await flush(client.requests - flushed)
            flushed = client.requests

    for node in pending:
        _, _, taluka, village = node.split(":")
        try:
            rows = await _village_with_reopen(client, pool, district, taluka, village, mode)
        except BudgetExhausted:
            summary["stopped"] = "budget"
            break
        except ChallengeDetected:
            summary["stopped"] = "challenge"
            break
        except UpstreamUnavailable:
            summary["stopped"] = "upstream_unavailable"
            break
        except SourceDegraded:
            summary["stopped"] = "degraded"
            break
        await flush_usage()
        summary["villages_attempted"] += 1
        summary[
            "villages_done" if any(r["status"] == "ok" for r in rows) else "villages_blocked"
        ] += 1
    await flush_usage()
    summary["requests"] = client.requests
    summary["flushed"] = flushed
    return summary


# ---- shared daily budget and district choice -----------------------------------------------------------------

JANTRI_SOURCE = "garvi_jantri"
JANTRI_DAILY_BUDGET = (
    3000  # requests per UTC day, enforced here so no runner or restart can exceed it
)
PRIORITY_DISTRICTS = ("AHMEDABAD", "GANDHINAGAR", "VADODARA", "SURAT", "RAJKOT")


async def budget_left(pool, day, cap: int = JANTRI_DAILY_BUDGET) -> int:
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT fetch_count FROM gate_usage WHERE source_id = %s AND day = %s",
            (JANTRI_SOURCE, day),
        )
        row = await cur.fetchone()
    return max(0, cap - (row[0] if row else 0))


async def add_usage(pool, day, requests: int) -> None:
    async with pool.connection() as conn:
        await conn.execute(
            "INSERT INTO gate_usage (source_id, day, fetch_count) VALUES (%s, %s, %s) "
            "ON CONFLICT (source_id, day) DO UPDATE SET fetch_count = gate_usage.fetch_count + EXCLUDED.fetch_count",
            (JANTRI_SOURCE, day, requests),
        )


async def next_district(pool) -> str | None:
    """The district code to collect next: a district with no village done yet, before any district already started (density over
    depth: every district gets some coverage before a started one is mined deeper); within each group, highest pending value_score,
    then priority districts, then by name. None when nothing is pending."""
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT d.code FROM jantri_node d WHERE d.level = 'district' AND EXISTS ("
            "  SELECT 1 FROM jantri_node v WHERE v.level = 'village' AND v.rates_status = 'pending' "
            "  AND v.node_id LIKE 'v:' || d.code || ':%%') "
            "ORDER BY "
            "(EXISTS (SELECT 1 FROM jantri_node v WHERE v.level = 'village' AND v.rates_status = 'done' "
            "  AND v.node_id LIKE 'v:' || d.code || ':%%')) ASC, "
            "(SELECT COALESCE(MAX(v.value_score), 0) FROM jantri_node v WHERE v.level = 'village' "
            "  AND v.rates_status = 'pending' AND v.node_id LIKE 'v:' || d.code || ':%%') DESC, "
            "(d.name = ANY(%s)) DESC, d.name LIMIT 1",
            (list(PRIORITY_DISTRICTS),),
        )
        row = await cur.fetchone()
    return row[0] if row else None
