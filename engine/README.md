# atlas-engine

Polite, consent-gated, resumable collection engine for PropertyAtlas. Runs on the Mac (Indian
connection), stores hashed snapshots plus parsed records in local Postgres, exports verified bundles
for the VPS. Blueprint: `docs/Gujarat_Realty_Atlas_Blueprint.pdf`. Plan: `docs/superpowers/plans/`.

## Quick start

```bash
cd engine
cp .env.example .env            # then set ATLAS_PG_PASSWORD, DATABASE_URL, ATLAS_CONTACT_EMAIL
make db-up migrate              # Postgres 16 on 127.0.0.1:5433, apply migrations
make check                      # lint + full test suite (the one green-light command)
uv run atlas-engine status
uv run atlas-engine robots-check <source>
uv run atlas-engine probe <source>        # <= 4 URLs, evidence only (no consent needed)
uv run atlas-engine run <source>          # approved sources only
uv run atlas-engine export --out bundles  # approved sources only, verified bundle
uv run atlas-engine reparse <source>      # re-run parsers over stored snapshots
uv run atlas-engine source clear <id> --reason "..." --by <name>   # lift a persistent block
make db-backup                  # pg_dump + snapshot copy (this Mac holds the only copy)
```

## How a request is made (every request, in this order)

1. host must be in the source's allow-list
2. **access gate**: consent state, decision-file expiry, atomic probe and daily budgets
3. **robots.txt** (fail-closed: 401/403/5xx/timeout/garbage deny; 404 allows)
4. **circuit breaker** per host (3 blocks open it for 1 h, doubling to 24 h; probe mode trips at 1)
5. **rate limiter** per host (default 1 request / 3 s, jitter, adaptive backoff, Retry-After, robots Crawl-delay, 10 s floor in probe mode)
6. response guards: same-host redirects only, 10 MB / 50 MB caps on decoded bytes, content-type allow-list
7. classification: challenge, captcha or interstitial pages are `blocked`. They are never stored as data and never solved.

A block in probe mode persists in `source_state` until a human runs `source clear`.

## Consent model

| consent | allowed |
|---|---|
| `approved` | full runs, needs an unexpired `docs/access_decisions/<id>.md` (template provided) |
| `pending_consent` | `probe`: max 4 URLs per source per day, robots-respecting, 10 s apart, snapshots are `evidence_only` (never parsed, never exported) |
| `blocked`, `excluded` | nothing |

No stealth, fingerprint impersonation, proxy rotation or captcha handling exists in this codebase, by decision.

## Privacy

Contacts (emails, Indian phones in ASCII/Devanagari/Gujarati/fullwidth digits, encoded and obfuscated
forms) are redacted before anything touches disk: snapshot bodies, URLs, parsed record fields (keys and
values), request-log paths, log lines and failure reasons. PDFs are stored as redacted text; the raw PDF is
dropped. Exports are scanned again by `verify_bundle`.

Known tradeoff: a bare 10-digit number starting 6-9 is treated as a mobile number, so an unusually large
integer price can be redacted. Privacy wins. The contact vault is out of scope for this build.

## Data formats

Every body is sniffed from its bytes, decoded conservatively, redacted, parsed into staging records and
projected into typed rows (price, area, BHK, date, locality) with confidence, issues and quarantine for
anything unusable. Drift in a source's markup is detected per run. See `docs/FORMAT_RESILIENCE.md`.

```bash
uv run atlas-engine quarantine list | replay <source>
uv run atlas-engine project <source>
```

## Adding a source

1. `config/sources/<id>.yaml` (see the existing ones), start as `pending_consent`.
2. `robots-check`, then `probe`.
3. When permission exists: write `docs/access_decisions/<id>.md` from the template, set
   `consent: approved` and `decision_file:`.

## Out of scope (by design, for now)

JS rendering (any browser fetch would bypass the gates), contact vault, entity
resolution, scheduler, metric builder. Retention: snapshots indefinite; `atlas-engine prune --days 90` trims
`request_log` only; logs rotate at 5 MB x 5.
