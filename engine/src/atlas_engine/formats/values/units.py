"""Area units and their conversion to square feet.

Gujarat/Maharashtra convention: sq yd (vaar, gaj) = 9 sq ft, guntha = 1089 sq ft.
Bigha is NOT converted by default: its size depends on the district, so it is configured per source.
"""

from __future__ import annotations

import re
from decimal import Decimal

AREA_UNIT = (
    r"(?<![A-Za-z])(?:"
    r"sq\.?\s*(?:feet|foot|ft|yards|yard|yds|yd|meters|meter|metres|metre|mtrs|mtr|mt|m)"
    r"|square\s+(?:feet|foot|yards?|met(?:er|re)s?)"
    r"|sqft|sft|sqyd|sqm|ft2|ft²|yd2|yd²|m2|m²|gaj|vaar|var|ચોરસ\s*વાર|ચો\.?\s*વાર|ચોરસ\s*ફૂટ|ચો\.?\s*ફૂટ|વાર"
    r"|acres?|gunthas?|gunta|bighas?|beegha|vigha|વીઘા|hectares?|ha"
    r")(?![A-Za-z઀-૿ऀ-ॿ])"
)

SQFT_PER_UNIT: dict[str, Decimal | None] = {
    "sqft": Decimal(1),
    "sqyd": Decimal(9),
    "sqm": Decimal("10.7639"),
    "acre": Decimal(43560),
    "guntha": Decimal(1089),
    "hectare": Decimal(107639),
    "bigha": None,
}

_CANONICAL = {
    "sqft": {
        "sqft",
        "sqfeet",
        "sqfoot",
        "sft",
        "ft2",
        "ft²",
        "squarefeet",
        "squarefoot",
        "ચોરસફૂટ",
        "ચોફૂટ",
    },
    "sqyd": {
        "sqyd",
        "sqyds",
        "sqyard",
        "sqyards",
        "yd2",
        "yd²",
        "squareyard",
        "squareyards",
        "gaj",
        "vaar",
        "var",
        "વાર",
        "ચોરસવાર",
        "ચોવાર",
    },
    "sqm": {
        "sqm",
        "sqmt",
        "sqmtr",
        "sqmtrs",
        "sqmeter",
        "sqmeters",
        "sqmetre",
        "sqmetres",
        "m2",
        "m²",
        "squaremeter",
        "squaremeters",
        "squaremetre",
        "squaremetres",
    },
    "acre": {"acre", "acres"},
    "guntha": {"guntha", "gunthas", "gunta"},
    "bigha": {"bigha", "bighas", "beegha", "vigha", "વીઘા"},
    "hectare": {"hectare", "hectares", "ha"},
}
_LOOKUP = {variant: name for name, variants in _CANONICAL.items() for variant in variants}
_STRIP = re.compile(r"[.\s]")


def canonical_unit(text: str) -> str | None:
    return _LOOKUP.get(_STRIP.sub("", text.lower()))
