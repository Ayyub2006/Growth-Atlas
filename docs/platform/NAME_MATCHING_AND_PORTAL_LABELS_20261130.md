# Name matching and portal labels (2026-11-30)

## Name matcher (Nash: "build smart name normalizers for area, city and state, so we do not lose insights")
- Code: `web/lib/name-key.ts` and `platform/src/atlas_platform/name_key.py` (twins). Shared test vectors: `shared/name_key_vectors.json`; both test files read it, so the two cannot drift.
- Tiers: `exact` (case, accents, punctuation, "(DRAFT)" removed), `folded` (w/v, doubled letters, vowel pairs, silent h, village suffixes, one dropped vowel: Kubernagr = Kubernagar), `review` (same consonant skeleton or one edit apart: a candidate for a person), `none`.
- Rule: only `exact` and `folded` may join data, and only when ONE candidate fits. `review` is shown or logged, never linked. Vastral and Vastrapur stay apart.
- In use: Jantri village and district links on the city page, API search fallback (`/api/v1/search` returns `match: folded|review` only when the substring search finds nothing; the search box jumps straight only for exact/folded).
- To use it for a new join: call `matchName`/`nameIndex` (TS) or `match_name`/`find_name` (Python). Add a vector for each new spelling variant to the shared file.

## Portal labels
Public pages never name a listing portal. `web/lib/portal-label.ts` maps the raw source to a fixed letter (Portal A to D; append only). The raw name stays in the data layer and the API. The e2e test "no public page names a listing portal" scans seven pages.

## ERR-017 guard
`web/lib/settle.ts` resolves async server components before they enter a board tree; `tests/unit/settle-guard.test.ts` fails if a board page places one unsettled.
