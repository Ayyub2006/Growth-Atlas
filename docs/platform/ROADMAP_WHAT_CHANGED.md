# Roadmap: the dated "What changed" strip (platform design 2026-11-24, section 9)

Status: **planned, not built** (recorded 2026-11-25 from the Atlas Third Eye product review). Today `web/app/[state]/[city]/[locality]/page.tsx`
shows static counts and charts; there is no What changed component, so a weekly alert email has nothing on the page to point at.

## Why
The design says freshness is shown without raw dates through an "Updated this week" line and a "What changed" strip (3 to 5 bullets),
and that this strip is the hook the alert emails link to. It is the reason a visitor comes back, and it ties an alert email to one
specific update on the page.

## What it shows (evidence only)
Up to 3 short changes for a locality, each from comparing the **two most recent committed imports** that cover it:
1. **Project count:** new or removed registered projects, or a changed count ("3 more registered projects since 17 Nov").
2. **Price range:** only when a range is supported on BOTH sides, or newly supported ("asking range now published", "range moved from A to B").
   Never a movement between a range and "tracking".
3. **Status:** a change of status or tier, with its reason (for example "tracking, now has enough independent sources").

Each bullet carries its date (the later import's as-of date) and links to the existing source explanation (Why this status, Source detail,
How we calculate). No bullet is generated from a single import, a provisional value, or a source that failed the guard.

## When there is nothing to say
- Only one import covers the locality, or nothing changed: show **"Tracking this area; no verified change yet"** (with the as-of date).
  Never fabricate movement, never show a zero-change list as news.
- The strip must not appear to describe a price when the page withholds one.

## Where the data comes from
`import_ledger` (committed batches, `as_of`), the published views (`published.*` locality card and status reasons) and the previous
snapshot of the same views. It needs a small "previous import" read model (what the card said at the prior committed import); until that
exists the strip stays on the "no verified change yet" state.

## Acceptance tests (write first)
- Two imports, +3 registered projects: one bullet, dated, linked; the count in the bullet equals the difference in the cards.
- Range newly supported: bullet says it is now published; range unsupported before and after: no price bullet.
- One import only: the "no verified change yet" line, no bullets.
- Unchanged between imports: the same line, not an empty list.
- A provisional or guard-failed source never produces a bullet.
- The alert email's link opens the locality page with the strip in view (anchor), and the email text matches a bullet that is on the page.
- 360, 375, 768 and 1440 px: at most 3 bullets, no layout shift (reserved height), links reachable by keyboard.
