"""Pilot ads (Plan 3): data model in migrations/0020_ads.sql, serving, measurement beacons.

Public entry points are `ads.api.router` (mounted by api/app.py), `serving`, `events` and `rollup`.
"""

SLOTS = ("strip", "feature", "band", "card1", "card2")  # order = the five reserved web slots
