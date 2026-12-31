# MacPc: developer research intake spec (2026-12-12)

Nash asked for a page per Gujarat builder that shows everything knowable about them. Atlas already shows what the GujRERA register gives (projects, declared dates, units, booked and unbooked units, price ranges, extensions). This spec is what Atlas needs from MacPc to fill the rest. The page shows "Not collected yet" for each part until rows exist, and fills with no code change when a delivery is merged.

## Who to research
`developer_research_targets_20261212.csv`: 699 builders with 3 or more registered projects, biggest first (registered name, district, projects, areas). `developer_id` is the exact `id` in `web/data/promoters.json` (for example `shivay-buildcon|partnership-firm`); a builder is keyed by `(developer_id, district)`. Start from the top; partial deliveries are fine and accumulate (newest per key wins).

## Three tables (migration 0090, schema `ext_macpc`)
Deliver one CSV per table in the usual drop, named `developer_web_gujarat.csv`, `developer_project_ext_gujarat.csv`, `developer_mention_gujarat.csv`, with the drop id and sha256 receipts as for every other table.

1. `developer_web`: `developer_id, district, website_url, founded_year, group_name, summary, source_url, fetched_at`. One row per builder. `summary` is one or two plain sentences in your own words (what they build, since when), not copied text. `website_url` is the builder's own site if it exists.
2. `developer_project_ext`: `developer_id, district, project_key, project_name, city, status (completed|ongoing|planned), units_total, units_sold, units_built, area_planned_sqft, area_built_sqft, area_sold_sqft, source_url, as_of`. One row per project NOT fully covered by GujRERA (completed projects before RERA, planned launches, projects in other states) or where a public source gives built/sold figures GujRERA does not. `project_key` is the GujRERA `reg_no` when the project is in the register, else `lower(project_name|city)`. Leave a number blank when the source does not state it; never estimate.
3. `developer_mention`: `developer_id, district, source_site, url, mentioned_on, excerpt, topic, polarity (positive|negative|neutral|mixed, optional), fetched_at`. A short quote (at most 15 words and 120 characters, the schema rejects longer) from a public post, review or article that names the builder, with its link and date. Sources: Reddit, public forums and community pages, news, Google reviews that are public. Do not use Facebook, anything behind a login, or anything that needs bypassing a block or CAPTCHA.

## Rules
- Public sources only, read-only, respect robots and rate limits. No login, no CAPTCHA bypass.
- No personal data: no phone numbers, emails, home addresses, or names of private individuals. Quote only the sentence about the builder; if a quote names a private person, skip it. Companies and public figures acting for the company are fine.
- Contacts are never collected here (Nash 2026-12-10: contacts live in the admin console only).
- A builder is shown mentions only when Atlas holds at least 5 of them from at least 2 different sources. Collect widely, one source is not enough.
- Every row carries `source_url` and a date. A row without a source is rejected.
- Report per delivery: builders attempted, builders with a website, with projects, with mentions, and what could not be read.

## What Atlas does with it
`GET /api/v1/developers/research?id=&district=` returns the newest row per key. The profile page labels quotes as opinion, dated and linked, and never turns them into a score or ranking. Corrections: a builder that disputes a row is handled through Atlas's admin console, not by editing data here.
