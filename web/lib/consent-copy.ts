// This text describes what the analytics COLLECTOR can store (platform/src/atlas_platform/analytics) and what the browser emitter
// (lib/analytics.ts) sends. tests/e2e/analytics.spec.ts proves it against a real browser and the database (launch check 7), including that
// the bar, the privacy notice and the cookie list agree with the traffic; the receipt is perf/analytics-e2e.json. The wording below must
// not change without re-running that spec.
//
// The visitor-facing description of what is stored BEFORE a visitor chooses (the "no consent" tier of
// docs/platform/ANALYTICS_COLLECTOR.md and the analytics.event table in platform/migrations/0036_analytics.sql).
// One source for the consent bar and the privacy page; tests/unit/disclosure.test.ts checks it against the table's columns,
// so a new column cannot be stored without being classified here.

/** The consent bar's sentence. Plain words, and not "totals only": it says what is recorded per visit. */
export const CONSENT_SUMMARY =
  "Before you choose we record pages and areas viewed, masked searches and approximate city and state, under a daily code that does not link your visits across days. No cookies. Allow more and we also remember repeat visits and match ads.";

/** What a visit event holds before any choice. `phrase` must appear in `text`; `columns` are the analytics.event columns it covers. */
export const NO_CONSENT_STORED = [
  { id: "pages", phrase: "pages", text: "The pages, areas and projects you view, and what you do on them (for example opening a map, comparing areas or using the budget tool).", columns: ["event_type", "page_path", "area_path", "project", "props"] },
  { id: "search", phrase: "searches", text: "Searches you type, with common phone and address patterns masked, and how many results they found. Some of what you type can remain, so please do not type personal details.", columns: ["search_query", "results"] },
  { id: "device", phrase: "device", text: "The kind of device, browser and operating system, and the website or campaign link you came from.", columns: ["device", "browser", "os", "referrer_domain", "utm_source", "utm_medium", "utm_campaign"] },
  { id: "place", phrase: "approximate city and state", text: "Your approximate city and state, worked out from your IP address. The address is not kept in these records (security logs keep it for 30 days, see below).", columns: ["city", "state"] },
  { id: "speed", phrase: "page-speed", text: "How long things took (time on a page, how far you scrolled, page-speed measurements) and page errors.", columns: ["metric", "vital"] },
  { id: "code", phrase: "changes every day", text: "A code made from your IP address, browser and our site that changes every day, so we can count unique visitors per day. The code does not link your visits across days.", columns: ["anon_id"] },
] as const;

/** Columns that are stored but are not a disclosure of their own, each with the reason. */
export const TECHNICAL_COLUMNS: Record<string, string> = {
  id: "row number",
  received_at: "when the event arrived, kept with the visit events (13 months)",
  day: "the calendar day of the event, the same date as received_at",
  consent: "which tier the event was stored under (none, granted or dnt)",
  is_bot: "marks crawlers, which are not visits",
};

/** Columns that are empty before a choice and only filled under the consent or sign-in tiers described elsewhere. */
export const CONSENT_ONLY_COLUMNS: Record<string, string> = {
  visitor_hash: "set only after you allow repeat-visit counting",
  account_id: "set only when you are signed in and allow ad matching",
};

/** With Do Not Track or Global Privacy Control nothing per visit is stored; only these hourly counts are kept. */
export const DNT_COPY =
  "If your browser sends Do Not Track or Global Privacy Control, none of this is stored per visit. We only add to hourly counts per page, kind of action, device type and approximate city.";
