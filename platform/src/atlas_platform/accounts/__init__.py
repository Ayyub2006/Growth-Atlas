"""Visitor accounts (Plan 3 Task 7): email magic-link login, saved areas, weekly teaser alerts.

Data model and every write live in migrations/0023_visitor_accounts.sql behind SECURITY DEFINER
functions; the public API role has no table access. The address is PII: ciphertext + keyed hash only,
never in a log or a public response. Mail leaves only through the outbox and a pluggable transport
(`transport.py`); the sole transport today writes files, there is no real provider.
"""
