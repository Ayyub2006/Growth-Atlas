"""The collector's request schema. Anything outside it is a 400; nothing is silently coerced."""

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from atlas_platform.analytics import enrich

MAX_EVENTS = 12
MAX_EVENT_BYTES = 4096
# Caddy caps /api/* bodies at 64 KiB: stay well under it so the collector, not the proxy, answers.
MAX_BODY_BYTES = 56 * 1024
EventType = Literal[
    "page_view", "engaged_time", "scroll_depth", "search", "map_open", "locality_select",
    "compare_add", "budget_lens_use", "why_status_open", "project_open", "lead_form_start",
    "lead_form_submit", "save_area", "alert_signup", "outbound_click", "not_found", "js_error",
    "web_vital",
]  # fmt: skip
AREA = re.compile(r"^[a-z0-9-]{1,40}/[a-z0-9-]{1,40}/[a-z0-9-]{1,40}$")
_SLUG = re.compile(r"^[a-z0-9-]{1,80}$")
_BUDGET = re.compile(r"^[0-9]{1,4}-[0-9]{1,4}$")  # a lakh band such as 50-75, never an amount
_LABEL = re.compile(r"^[A-Za-z0-9_.: -]{1,64}$")


def _clean_props(props: dict[str, str]) -> dict[str, str]:
    out = {}
    for key, value in props.items():
        if (key == "ptype" and value in ("flat", "house", "plot")) or (
            key == "budget" and _BUDGET.match(value)
        ):
            out[key] = value
        elif key == "target" and (host := enrich.domain_of(value)):
            out[key] = host  # outbound clicks keep the host only
        elif key in ("status", "kind", "err", "mut") and _LABEL.match(value):  # mut: tag.attribute names changed before hydration (ERR-017 diagnosis)
            out[key] = value
        else:
            raise ValueError(f"invalid prop {key!r}")
    return out


class Event(BaseModel, extra="forbid"):
    type: EventType
    path: str = Field(min_length=1, max_length=300)
    area: str | None = None
    project: str | None = None
    q: str | None = Field(default=None, max_length=2000)  # search text (redacted before storage)
    n: int | None = Field(default=None, ge=0, le=1_000_000)  # search result count
    ms: int | None = Field(default=None, ge=0, le=3_600_000)  # engaged_time
    pct: Literal[25, 50, 75, 100] | None = None  # scroll_depth
    name: Literal["LCP", "CLS", "INP"] | None = None  # web_vital
    value: float | None = Field(default=None, ge=0, le=10_000_000)
    props: dict[str, str] = Field(default_factory=dict, max_length=6)

    @field_validator("path")
    @classmethod
    def _path(cls, v: str) -> str:
        cleaned = enrich.clean_path(v)
        if cleaned is None:
            raise ValueError("path must be a site path")
        return cleaned

    @field_validator("area")
    @classmethod
    def _area(cls, v: str | None) -> str | None:
        if v is not None and not AREA.match(v):
            raise ValueError("area must be state/city/locality slugs")
        return v

    @field_validator("project")
    @classmethod
    def _project(cls, v: str | None) -> str | None:
        if v is not None and not _SLUG.match(v):
            raise ValueError("project must be a slug")
        return v

    @field_validator("props")
    @classmethod
    def _props(cls, v: dict[str, str]) -> dict[str, str]:
        return _clean_props(v)

    @model_validator(mode="after")
    def _required_fields(self) -> "Event":
        need = {
            "engaged_time": self.ms, "scroll_depth": self.pct, "search": self.q,
            "web_vital": self.name if self.value is not None else None,
        }  # fmt: skip
        if self.type in need and need[self.type] is None:
            raise ValueError(f"{self.type} is missing its measurement")
        if (
            self.type == "search" and self.n is None
        ):  # 0 is a valid count: zero-result searches are the point
            raise ValueError("search is missing its result count n (0 is valid)")
        return self


class Utm(BaseModel, extra="forbid"):
    source: str | None = Field(default=None, max_length=100)
    medium: str | None = Field(default=None, max_length=100)
    campaign: str | None = Field(default=None, max_length=100)


class Batch(BaseModel, extra="forbid"):
    v: Literal[1]
    consent: Literal["granted", "denied", "unset"] = "unset"
    vid: str | None = Field(default=None, max_length=200)  # the consent cookie's value
    ref: str | None = Field(default=None, max_length=500)  # document.referrer
    utm: Utm | None = None
    events: list[Event] = Field(min_length=1, max_length=MAX_EVENTS)


class Forget(BaseModel, extra="forbid"):
    vid: str = Field(max_length=200)
