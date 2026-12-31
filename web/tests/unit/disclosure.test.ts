import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { CONSENT_ONLY_COLUMNS, CONSENT_SUMMARY, DNT_COPY, NO_CONSENT_STORED, TECHNICAL_COLUMNS } from "@/lib/consent-copy";

// The published "what we record before you choose" text must match what the collector can store (the analytics.event table).
const sql = readFileSync(path.join(__dirname, "../../../platform/migrations/0036_analytics.sql"), "utf8");

function eventColumns(): string[] {
  const body = sql.slice(sql.indexOf("CREATE TABLE analytics.event ("));
  const block = body.slice(body.indexOf("(") + 1, body.indexOf(") PARTITION BY"));
  return block
    .split("\n")
    .map((l) => l.replace(/--.*$/, "").trim())
    .filter((l) => !l.startsWith("'"))
    .flatMap((l) => [...l.matchAll(/(?:^|,\s*)([a-z][a-z_0-9]*)\s+(?:bigint|timestamptz|date|text|bytea|boolean|integer|double precision|jsonb)\b/g)].map((m) => m[1]));
}

describe("what we publish before a choice matches the no-consent schema", () => {
  const columns = eventColumns();
  const disclosed = new Set(NO_CONSENT_STORED.flatMap((f) => f.columns as readonly string[]));

  it("reads the real column list", () => {
    expect(columns.length).toBeGreaterThan(20);
    expect(columns).toEqual(expect.arrayContaining(["anon_id", "search_query", "city", "referrer_domain", "visitor_hash"]));
  });

  it("every stored column is either disclosed, technical with a reason, or consent-only: a new column fails this test", () => {
    const known = new Set([...disclosed, ...Object.keys(TECHNICAL_COLUMNS), ...Object.keys(CONSENT_ONLY_COLUMNS)]);
    expect(columns.filter((c) => !known.has(c)), "classify every new analytics.event column in lib/consent-copy.ts").toEqual([]);
  });

  it("claims no column the table does not have", () => {
    const all = new Set(columns);
    const claimed = [...disclosed, ...Object.keys(TECHNICAL_COLUMNS), ...Object.keys(CONSENT_ONLY_COLUMNS)];
    expect(claimed.filter((c) => !all.has(c))).toEqual([]);
  });

  it("each disclosure uses the words it promises", () => {
    for (const f of NO_CONSENT_STORED) expect(f.text.toLowerCase(), f.id).toContain(f.phrase.toLowerCase());
  });

  it("the consent bar says what is recorded per visit, with the daily code and no cookies, and never claims totals only", () => {
    const s = CONSENT_SUMMARY.toLowerCase();
    for (const w of ["pages and areas", "masked searches", "approximate city and state", "daily code", "does not link your visits across days", "no cookies"]) expect(s).toContain(w);
    expect(s).not.toMatch(/in total|totals only|without a profile/);
  });

  it("does not claim the IP address is never stored while the privacy page keeps it for 30 days for security", () => {
    const privacy = readFileSync(path.join(__dirname, "../../app/privacy/page.tsx"), "utf8");
    expect(privacy).toContain("Raw IP address: 30 days");
    const all = NO_CONSENT_STORED.map((f) => f.text).join(" ") + CONSENT_SUMMARY;
    expect(all).not.toMatch(/never stored|cannot recognise|numbers and addresses removed/i);
    expect(all).toContain("Some of what you type can remain"); // the redaction is a mask of common patterns, not a guarantee
  });

  it("the Do Not Track copy matches the hourly-count table and promises nothing per visit", () => {
    expect(sql).toContain("CREATE TABLE analytics.dnt_hour");
    expect(DNT_COPY).toContain("hourly counts");
    expect(DNT_COPY).toContain("none of this is stored per visit");
  });

  // The launch blockers are proven in a real browser by tests/e2e/analytics.spec.ts, which writes the receipt deploy/launch_check.sh check 7 reads.
  // This keeps the two lists from drifting apart: every case the check requires must exist by name in the spec, and nothing else may be required.
  it("every browser case that launch_check.sh check 7 requires exists in analytics.spec.ts, and the check requires exactly those", () => {
    const check = readFileSync(path.join(__dirname, "../../../deploy/launch_check.sh"), "utf8");
    const block = check.slice(check.indexOf("# 7 Browser analytics"), check.indexOf("# 8 Cross-browser"));
    const set = block.slice(block.indexOf("need = {"), block.indexOf("}", block.indexOf("need = {")));
    const need = [...set.matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
    const spec = readFileSync(path.join(__dirname, "../e2e/analytics.spec.ts"), "utf8");
    const declared = [...spec.slice(spec.indexOf("const CASES"), spec.indexOf("] as const")).matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
    expect(need.length).toBe(7);
    expect([...declared].sort()).toEqual([...new Set(need)].sort());
    for (const n of need) expect(spec, `a test named ${n}`).toContain(`test("${n}"`);
  });
});
