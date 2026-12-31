"""First-party visitor analytics (Plan 3 Task 7c): collector, rollups, admin reports, retention.

Public entry points: `api.router` (POST /api/v1/t, mounted by api/app.py), `admin_api.build_router`
(read-only JSON reports, mounted by admin/app.py behind the admin session) and `maint` (the
`analytics-maint` Compose service). Data model: migrations/0036_analytics.sql. The raw IP is never
stored; see docs/platform/ANALYTICS_COLLECTOR.md for the payload and the privacy tiers.
"""
