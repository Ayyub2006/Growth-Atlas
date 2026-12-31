"""Number objects shared by every endpoint (UI_REQUIREMENTS cross-cutting rules).

Money is integral rupees (int), index values are index points (float). A missing number is
None, never 0. `tier` is the only authority on whether a price may be shown.
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel

Tier = Literal["figure", "range", "coming_soon", "updating"]
EVIDENCE = {"figure": "range", "range": "range", "coming_soon": "tracking", "updating": "tracking"}
PROJECTS_FUTURE_WORDING = "list a future declared completion date"


class PriceNumber(BaseModel):
    value: int | None = None
    low: int | None = None
    high: int | None = None
    tier: Tier
    unit: str = "inr_per_sqft"
    measure: str = "asking_inr_sqft"
    as_of: date | None = None
    date_basis: str | None = None
    indicative: bool = False  # limited data or the area measure is not stated; never exposes how many sources stand behind a price
    ptype: str | None = None
    area_basis: str | None = None
    status_reasons: list[str] = []


class IndexNumber(BaseModel):
    value: float
    unit: str = "index_points"
    measure: str
    base: str
    period: str
    as_of: date | None
    provisional: bool
    yoy_pct: float | None = None
    yoy_basis: Literal["published", "derived_from_index"] | None = None


class CountNumber(BaseModel):
    value: int | None
    count_kind: Literal["projects", "units"] = "projects"
    source_field: str
    as_of: date | None = None
    status: str
    wording: str | None = None
