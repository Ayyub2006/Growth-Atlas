"""Pricing models (Plan 3 A4). Only `flat` is enabled for the pilot; cpm, cpc and cpl are in the
schema behind feature flags (ads.feature_flag) that an admin switches on, audited, after evidence.

rate meaning: flat = INR per week; cpm = INR per 1000 viewable impressions; cpc = INR per card
open; cpl = INR per verified lead."""

from decimal import Decimal

import psycopg

MODELS = ("flat", "cpm", "cpc", "cpl")


def set_flag(conn: psycopg.Connection, name: str, enabled: bool, *, actor: str) -> None:
    conn.execute("SELECT ads.set_flag(%s, %s, %s)", (name, enabled, actor))


def cost(model: str, rate, *, days: int, viewable: int, opens: int, leads: int) -> Decimal | None:
    """What the advertiser owes for the delivered numbers; None when the line item is unpriced."""
    if rate is None:
        return None
    rate = Decimal(str(rate))
    if model == "flat":
        return rate * Decimal(days) / Decimal(7)
    if model == "cpm":
        return rate * Decimal(viewable) / Decimal(1000)
    if model == "cpc":
        return rate * Decimal(opens)
    if model == "cpl":
        return rate * Decimal(leads)
    raise ValueError(f"unknown pricing model {model!r}")


def cost_per_lead(total_cost, verified_leads: int) -> Decimal | None:
    """Total cost divided by verified leads; None without leads (never a divide by zero)."""
    if total_cost is None or not verified_leads:
        return None
    return Decimal(str(total_cost)) / Decimal(verified_leads)
