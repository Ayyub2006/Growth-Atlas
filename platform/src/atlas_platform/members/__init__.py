"""Members (2026-12-01): email + password sign-up and sign-in on growthatlas.in, a member/admin role and an authenticator-code step-up for admins.

Data model and every write live in migrations/0062_members.sql behind SECURITY DEFINER functions; the public API role has no table access.
Passwords are argon2id hashes made here; the database never sees one. Google sign-in is provisioned (members.identity) and not wired yet.
"""
