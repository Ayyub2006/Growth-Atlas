"""PMAY-Urban city-wise progress PDF: one row per city or urban area with financial and physical progress."""

from __future__ import annotations

import re

COLUMNS = ("state", "serial", "city", "urban_body_type", "investment_cr", "central_assistance_sanctioned_cr",
           "central_assistance_released_cr", "houses_sanctioned", "houses_grounded", "houses_completed")  # fmt: skip
AMOUNT = r"[\d,]+(?:\.\d+)?"
ROW = re.compile(
    rf"^(\d{{1,4}})\s+(.*?)\s*({AMOUNT})\s+({AMOUNT})\s+({AMOUNT})\s+({AMOUNT})\s+({AMOUNT})\s+({AMOUNT})\s*$"
)
STATES = (
    "A&N Island (UT)", "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chandigarh (UT)", "Chhattisgarh", "UT of DNH & DD", "Delhi (UT)",
    "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jammu & Kashmir", "Jharkhand", "Karnataka", "Kerala", "Ladakh (UT)", "Lakshadweep (UT)",
    "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Puducherry (UT)", "Punjab", "Rajasthan", "Sikkim",
    "Tamil Nadu", "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
)  # fmt: skip
HEADER_WORDS = (
    "City / Urban Area",
    "Financial Progress",
    "Sr.",
    "No. Houses",
    "Investment",
    "Sanctioned",
    "Assistance",
    "Total",
    "Central",
)
BODY_TYPES = (
    "Municipal Corporation",
    "Municipal Council",
    "Municipality",
    "Nagar Panchayat",
    "Town Panchayat",
    "Cantonment Board",
    "Notified Area Committee",
    "Notified Area Council",
    "Census Town",
    "Development Authority",
    "Urban Area",
    "Corporation",
    "Council",
    "Board",
)


def _number(text: str) -> float:
    return float(text.replace(",", ""))


def _split_body(name: str) -> tuple[str, str]:
    """'Ahmedabad, Municipal Corporation' -> ('Ahmedabad', 'Municipal Corporation'); untyped names get the type their words imply."""
    city, _, kind = name.rpartition(",")
    if city and any(kind.strip().lower().startswith(t.lower()) for t in BODY_TYPES):
        return city.strip(), kind.strip()
    lowered = name.lower()
    for words, label in (
        ("development authority", "Development Authority"),
        ("authority", "Development Authority"),
        ("authroity", "Development Authority"),
        ("municipal corporation", "Municipal Corporation"),
    ):
        if words in lowered:
            return name.strip(), label
    return name.strip(), ""


def parse_city_progress(text: str) -> list[dict]:
    """Rows of the table. A city name may wrap: its first words on the line before the numbers and the rest on the line after."""
    state, rows, prefix, awaiting = "", [], "", None
    for line in (ln.strip() for ln in text.splitlines()):
        if not line or any(line.startswith(w) for w in HEADER_WORDS):
            continue
        if line in STATES:
            state, prefix, awaiting = line, "", None
            continue
        match = ROW.match(line)
        if match:
            serial, name, *values = match.groups()
            full = " ".join(part for part in (prefix, name.strip()) if part)
            city, kind = _split_body(full)
            n = [_number(v) for v in values]
            row = {"state": state, "serial": int(serial), "city": city, "urban_body_type": kind, "investment_cr": n[0], "central_assistance_sanctioned_cr": n[1],
                   "central_assistance_released_cr": n[2], "houses_sanctioned": int(n[3]), "houses_grounded": int(n[4]), "houses_completed": int(n[5])}  # fmt: skip
            rows.append(row)
            awaiting = (
                row if not name.strip() else None
            )  # a name that started on the previous line may continue on the next
            prefix = ""
        elif awaiting is not None:
            awaiting["city"], awaiting["urban_body_type"] = _split_body(
                f"{awaiting['city']} {line}"
            )
            awaiting = None
        elif not re.search(r"\d", line):
            prefix = line
    return rows
