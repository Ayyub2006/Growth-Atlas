"""The creative policy checklist, evaluated as the advertiser types (Plan 4 section 6 step 4).

Every item is a plain fact with a plain reason. `ok` is True / False / None (None = information
only, not a blocker). The banned-claim rules are the A3 database policy, passed in as
`violations`; the QR rule is the same decode-and-match used at approval (ads/qr.py).
"""

import re

from atlas_platform.ads import SLOTS

HEADLINE_MAX, BODY_MAX = 60, 140
HTTPS = re.compile(r"^https://[^\s]+$")


def item(key: str, label: str, ok: bool | None, detail: str, required: bool = True) -> dict:
    return {"id": key, "label": label, "ok": ok, "detail": detail, "required": required}


def evaluate(
    fields: dict,
    kind: str,
    *,
    violations: list[str] | None,
    rera_known: bool | None,
    qr: tuple[str, str] | None,
    image: tuple[str, str],
) -> list[dict]:
    """`qr` is None for broker ads, else (state, message) with state ok|missing|bad.
    `image` is (state, message) with state none|ok|bad."""
    headline = (fields.get("headline") or "").strip()
    body = (fields.get("body") or "").strip()
    out = [
        item("slot", "Slot", fields.get("slot") in SLOTS, "Choose where the creative sits"),
        item(
            "headline",
            f"Headline, 1 to {HEADLINE_MAX} characters",
            1 <= len(headline) <= HEADLINE_MAX,
            f"{len(headline)} of {HEADLINE_MAX} characters",
        ),
        item(
            "body",
            f"Body text, up to {BODY_MAX} characters",
            len(body) <= BODY_MAX,
            f"{len(body)} of {BODY_MAX} characters",
        ),
        item(
            "cta",
            "Link starts with https://",
            bool(HTTPS.match((fields.get("cta_url") or "").strip())),
            "Visitors go here from the Learn more button",
        ),
    ]
    if violations is None:
        out.append(item("policy", "No banned claims", False, "The policy check is unavailable"))
    elif violations:
        out.append(
            item("policy", "No banned claims", False, "Not allowed: " + ", ".join(violations))
        )
    else:
        out.append(
            item("policy", "No banned claims", True, "Nothing in the headline or body is banned")
        )
    if kind == "project":
        number = (fields.get("rera_project_no") or "").strip()
        out.append(item("rera_number", "RERA project number", bool(number), number or "Required"))
        known = (
            "Found in our GujRERA data"
            if rera_known
            else ("Not in our GujRERA data yet; an admin checks it before approval")
        )
        out.append(
            item(
                "rera_known",
                "RERA number in GujRERA data",
                True if rera_known else None,
                known,
                False,
            )
        )
        state, message = qr or ("missing", "")
        out.append(
            item(
                "qr",
                "GujRERA QR matches the number",
                state == "ok",
                message or "Upload the QR from the project's RERA certificate",
            )
        )
    else:
        number = (fields.get("rera_agent_no") or "").strip()
        out.append(item("rera_number", "RERA agent number", bool(number), number or "Required"))
    state, message = image
    out.append(
        item("image", "Image (optional)", state != "bad", message or "Text-only creative", False)
    )
    return out


def ready(checklist: list[dict]) -> bool:
    return all(c["ok"] is True for c in checklist if c["required"])
