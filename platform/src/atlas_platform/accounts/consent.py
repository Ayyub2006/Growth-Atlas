"""Consent purposes and the notice version (Task 7b).

The phone number itself is required, OTP-verified account data and needs no consent; `phone_alerts`
gates only SMS/WhatsApp marketing. Each purpose is separate and starts OFF; logging in grants none (no bundling). A grant must quote
the current notice version, so a stale page cannot record consent to a text the visitor never saw.
Bump NOTICE_VERSION whenever the notice wording changes; the ledger keeps the version per event.
"""

NOTICE_VERSION = "2026-11-25.2"
PURPOSES = ("phone_alerts", "ad_interest", "precise_location")
NOTICE = {
    "phone_alerts": "Send me marketing and property alerts by SMS or WhatsApp on my verified number.",
    "ad_interest": "Share my interest (saved areas and property types, never my identity) "
    "with relevant advertisers in my saved areas.",
    "precise_location": "Use my approximate location (rounded to about 1 km) to show what is near me.",
}
