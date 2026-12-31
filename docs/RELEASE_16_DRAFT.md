# Atlas release 16 (DRAFT, NOT SCHEDULED): keyboard bypass past the RERA map's state links

> **Status:** unscheduled. This release follows r14 and r15 in the chain. Nothing is armed until r13's live gate is verified.

## Contents (0d209dd..f0c207d)
- **Skip link.** A "Skip map to state ranking" link sits before the RERA preview's 36 state links.
  - It is hidden until focused, then shows as a 44px pill in the page flow.
  - The label stays accurate after the interactive map replaces the preview links.
- **Ranking focus target.** The ranking card (`#rera-top`, `tabindex=-1`) is a named group (`aria-labelledby` its heading "Most projects registered").
  - Its focus ring shows on `:focus-visible` only.
- All 36 state links stay, and the no-JS behaviour is preserved.

## Evidence
- **e2e at 390px, JS and no-JS:** RED before the change, GREEN after. The test covers this path:
  1. Tab from the RERA radio lands on the skip link (in view, 44px).
  2. Enter lands on the named ranking group, focused, in view, with a ring.
  3. The next Tab lands on the first ranked state.
- **Fable:** PROCEED. Its three fixes are applied in f0c207d: the label, the named group, and `:focus-visible`.
  - Accepted: a keyboard-only layout shift of about 58px (exempt from CLS).
  - Accepted: the no-JS `:target` fail-open, where both maps can show.
- **Suites:**
  - Affected suites on eb6884d: 221 passed, 6 skipped, 1 failed (the known local-only API 403). Third Eye confirmed all 228 cases completed.
  - Focused re-run on f0c207d (skip link, switch, RERA map, Load hand-off, map cards, heading outline): 76/76 over 2 repeats.
- **Third Eye browser QA:** the focus path was confirmed with JS and without JS.

## Added after the first draft: 70d2319 (area copy, live Paldi QA)
- **What changed:** the "Earlier evidence" lead now branches on the collection date.
  - Date known: "From an earlier collection, dated {date}."
  - Date missing: "Collection date unavailable."
  - Both continue with "Shown for context and never merged into today's range."
  - The lead is bound in `scripts/boards/bind.py`, so a board rebuild keeps it.
- **Tests:**
  - Unit: failed before the fix, passes now for both the dated and the missing-date case.
  - e2e on Paldi and Bopal: the page never shows "dated date not stated". Area and first-screen tests: 55/55.
- **Not done yet:** Fable review of 70d2319. Batch it with the next item before arming.

## Added: c30de77 + 0b1878d (area copy, round 2)
- **Older-evidence caption.** It is now one sentence, either dated or "Collection date unavailable.", followed by "Shown for context and never merged into today's range."
  - If there is no older range, it reads "No earlier collection for this area." with no context tail. This was Fable's REVISE, now fixed.
- **Unit-supply card.** It reads "Unit figures use filings for N matched projects in X; the M above is the separate linked-register count (GujRERA addresses matched to X, date)."
  - The two counts come from two sources with their own dates, and are never shown as a ratio.
  - Live examples: Paldi 94/131, Ambawadi 27/39, Bopal 79/79. Bopal is the equal-count control.
- **Fable:** PROCEED, after the REVISE above was fixed.
  - Its test tightening is applied. The hero count now matches only as a whole number. A new test checks the hero line sits above the unit card at 390, as "above" requires.
- **Tests:**
  - Unit: 10/10, plus the older-evidence lead tests.
  - Area and supply e2e: 59/59, then the tightened unit-supply tests at 3/3.
  - Third Eye rendered all three pages.
- **Deferred regeneration risk** (Fable). This does NOT block scheduling: Third Eye challenged it and it was verified 2026-11-26.
  - The `bind.py` regex is unverified against the reference source, which is not on this box.
  - No build or deploy path runs `make_boards.sh` or `bind.py`. `web/package.json` builds with plain `next build`, and no script, Dockerfile or compose file references the generator. A deploy uses the committed `Area.tsx`, and Paldi and Bopal were verified rendered.
  - The risk only applies to a future manual template regeneration. The loud asserts stay, so that rebuild fails rather than silently dropping the copy.
  - `olderLead` checks the date's format only, so "31 Feb" would pass. Acceptable for register data.
