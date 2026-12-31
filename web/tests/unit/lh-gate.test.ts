import { execFileSync } from "child_process";
import { mkdtempSync, readFileSync, rmSync, unlinkSync, writeFileSync } from "fs";
import { tmpdir } from "os";
import path from "path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
// @ts-expect-error plain ESM script shared with the CLI
import { FORMS, PAGES, RUNS, diagnostics, evaluate } from "../../scripts/lh-lib.mjs";

let dir: string;

function report(opts: { perf?: number; seo?: number; crawlable?: boolean; seoFail?: string[] }) {
  const refs = [{ id: "is-crawlable" }, { id: "meta-description" }];
  return {
    categories: { performance: { score: opts.perf ?? 0.99 }, accessibility: { score: 1 }, "best-practices": { score: 1 }, seo: { score: opts.seo ?? 1, auditRefs: refs } },
    audits: {
      "is-crawlable": { score: opts.crawlable === false ? 0 : 1 },
      "meta-description": { score: opts.seoFail?.includes("meta-description") ? 0 : 1 },
      "largest-contentful-paint": { numericValue: 900 }, "cumulative-layout-shift": { numericValue: 0 }, "total-blocking-time": { numericValue: 10 },
      "total-byte-weight": { numericValue: 200 * 1024 }, "network-requests": { details: { items: [{ resourceType: "Script", transferSize: 90 * 1024 }] } },
    },
  };
}
const runs = (n: number) => Array.from({ length: n }, (_, i) => ({ run: `r${i}`, waited_s: 0, busy_pct: 5 }));
const OK = { status: "ok", load1_start: 0.4, load1_end: 0.9, max_busy_pct_seen: 12, runs: runs(50) };
function writeAll(over: (form: string, page: string) => ReturnType<typeof report>) {
  for (const form of FORMS) for (const page of Object.keys(PAGES)) for (let n = 1; n <= RUNS; n++) writeFileSync(path.join(dir, `${form}-${page}-${n}.json`), JSON.stringify(over(form, page)));
  writeFileSync(path.join(dir, "load.json"), JSON.stringify(OK)); // a quiet-box record; load tests overwrite or delete it
}
const base = (_f: string, page: string) => report(PAGES[page].noindexByDesign ? { crawlable: false, seo: 0.92 } : {});

beforeEach(() => { dir = mkdtempSync(path.join(tmpdir(), "lh-")); });
afterEach(() => rmSync(dir, { recursive: true, force: true }));

describe("lighthouse gate", () => {
  it("passes with 50 complete reports above every threshold", () => {
    writeAll(base);
    const r = evaluate(dir);
    expect(r.found).toBe(50);
    expect(r.complete).toBe(true);
    expect(r.reasons).toEqual([]);
    expect(r.gate).toBe("pass");
  });
  it("a box that never got quiet is INCOMPLETE: not a pass, not a fail, and the busy share is recorded", () => {
    writeAll(base);
    writeFileSync(path.join(dir, "load.json"), JSON.stringify({ ...OK, status: "incomplete", reason: "mobile-india-1: host CPU stayed above 25 percent busy for 120 s", max_busy_pct_seen: 71, runs: runs(3) }));
    const r = evaluate(dir);
    expect(r.gate).toBe("incomplete");
    expect(r.complete).toBe(false);
    expect(r.load).toMatchObject({ max_busy_pct_seen: 71 });
    expect(r.reasons.join("\n")).toContain("INCOMPLETE");
  });
  it("a complete quiet-box record passes and is carried into the result", () => {
    writeAll(base);
    writeFileSync(path.join(dir, "load.json"), JSON.stringify(OK));
    const r = evaluate(dir);
    expect(r.gate).toBe("pass");
    expect(r.load).toMatchObject({ status: "ok", load1_end: 0.9 });
  });
  it("invalid (contended) runs recorded in load.json are carried into the result", () => {
    writeAll(base);
    const inv = { run: "mobile-bopal-2", attempt: 1, others_cpu_pct: 61, performance: 68, tbt_ms: 1779 };
    writeFileSync(path.join(dir, "load.json"), JSON.stringify({ ...OK, invalid_runs: [inv] }));
    const r = evaluate(dir);
    expect(r.gate).toBe("pass");
    expect(r.load.invalid_runs).toEqual([inv]);
  });
  it("every run keeps its own numbers next to the median, so an outlier cannot hide", () => {
    writeAll(base);
    const row = evaluate(dir).rows.find((x: { form: string; page: string }) => x.form === "mobile" && x.page === "india");
    if (!row) throw new Error("no mobile india row");
    expect(row.run_details).toHaveLength(5);
    expect(row.run_details[0]).toMatchObject({ n: 1, valid: true });
    expect(Object.keys(row.run_details[0])).toEqual(expect.arrayContaining(["performance", "lcp_ms", "tbt_ms", "fcp_ms", "si_ms", "cpu_busy_pct", "valid"]));
  });
  it("no load record is INCOMPLETE, never a pass", () => {
    writeAll(base);
    unlinkSync(path.join(dir, "load.json"));
    const r = evaluate(dir);
    expect(r.gate).toBe("incomplete");
    expect(r.reasons.join("\n")).toContain("INCOMPLETE: no load record");
  });
  it("a malformed load record is INCOMPLETE", () => {
    writeAll(base);
    writeFileSync(path.join(dir, "load.json"), "{not json");
    expect(evaluate(dir).gate).toBe("incomplete");
    writeFileSync(path.join(dir, "load.json"), JSON.stringify({ status: "ok" }));
    expect(evaluate(dir).gate).toBe("incomplete");
  });
  it("a run entry without a numeric waited_s is INCOMPLETE", () => {
    writeAll(base);
    writeFileSync(path.join(dir, "load.json"), JSON.stringify({ ...OK, runs: [...runs(49), { run: "x", busy_pct: 5 }] }));
    const r = evaluate(dir);
    expect(r.gate).toBe("incomplete");
    expect(r.reasons.join("\n")).toContain("waited_s");
  });
  it("fails and names a deleted report", () => {
    writeAll(base);
    unlinkSync(path.join(dir, "mobile-gujarat-2.json"));
    const r = evaluate(dir);
    expect(r.complete).toBe(false);
    expect(r.gate).toBe("fail");
    expect(r.missing).toEqual(["mobile-gujarat-2.json"]);
    expect(r.reasons.join("\n")).toContain("mobile-gujarat-2.json");
  });
  it("fails on an unparsable report", () => {
    writeAll(base);
    writeFileSync(path.join(dir, "desktop-india-1.json"), "{not json");
    const r = evaluate(dir);
    expect(r.missing).toEqual(["desktop-india-1.json"]);
    expect(r.invalid).toEqual([{ file: "desktop-india-1.json", reason: "unparsable JSON" }]);
  });
  it("treats a report without a numeric LCP as invalid, never as 0", () => {
    writeAll(base);
    const bad = report({});
    delete (bad.audits as Record<string, unknown>)["largest-contentful-paint"];
    writeFileSync(path.join(dir, "mobile-bopal-3.json"), JSON.stringify(bad));
    const r = evaluate(dir);
    expect(r.gate).toBe("fail");
    expect(r.complete).toBe(false);
    expect(r.invalid).toEqual([{ file: "mobile-bopal-3.json", reason: "no numeric largest-contentful-paint" }]);
    expect(r.reasons.join("\n")).toContain("invalid report: mobile-bopal-3.json");
  });
  it("treats a non-finite CLS or TBT as invalid", () => {
    writeAll(base);
    const bad = report({});
    (bad.audits["cumulative-layout-shift"] as { numericValue: unknown }).numericValue = null;
    writeFileSync(path.join(dir, "desktop-gujarat-1.json"), JSON.stringify(bad));
    expect(evaluate(dir).invalid[0].reason).toBe("no numeric cumulative-layout-shift");
  });
  it("fails when a median performance score is 94 on mobile", () => {
    writeAll((f, p) => (f === "mobile" && p === "india" ? report({ perf: 0.94 }) : base(f, p)));
    const r = evaluate(dir);
    expect(r.gate).toBe("fail");
    expect(r.reasons).toContain("mobile india: performance 94 < 95");
  });
  it("holds desktop to 98", () => {
    writeAll((f, p) => (f === "desktop" && p === "gujarat" ? report({ perf: 0.97 }) : base(f, p)));
    expect(evaluate(dir).reasons).toContain("desktop gujarat: performance 97 < 98");
  });
  it("lets a noindex-by-design page miss only the crawlable audit", () => {
    writeAll(base);
    expect(evaluate(dir).gate).toBe("pass");
    writeAll((f, p) => (p === "project" ? report({ crawlable: false, seo: 0.83, seoFail: ["meta-description"] }) : base(f, p)));
    expect(evaluate(dir).reasons.join("\n")).toContain("SEO misses beyond noindex: meta-description");
  });
  it("fails if a page listed as noindex is actually indexable", () => {
    writeAll((f, p) => (p === "project" ? report({}) : base(f, p)));
    expect(evaluate(dir).reasons).toContain("mobile project: expected noindex but the page is indexable");
  });
  it("Bopal is indexable now and gets no noindex exception", () => {
    writeAll((f, p) => (p === "bopal" ? report({ crawlable: false, seo: 0.83, seoFail: ["meta-description"] }) : base(f, p)));
    expect(evaluate(dir).reasons.join("\n")).toContain("mobile bopal: seo 83 < 100");
  });
  it("holds an ordinary page to SEO 100", () => {
    writeAll((f, p) => (p === "ahmedabad" ? report({ seo: 0.92 }) : base(f, p)));
    expect(evaluate(dir).reasons).toContain("mobile ahmedabad: seo 92 < 100");
  });
});

describe("run diagnostics", () => {
  it("keeps exit code, stderr and the LHR runtimeError for a crashed run, and says so when there is no diagnostics file", () => {
    const d = mkdtempSync(path.join(tmpdir(), "lhdiag-"));
    writeFileSync(path.join(d, "mobile-india-1.json"), JSON.stringify({ runtimeError: { code: "TARGET_CRASHED" }, audits: {} }));
    writeFileSync(path.join(d, "mobile-india-1.diag.json"), JSON.stringify({ exit_code: 1, attempts: 2, stderr_tail: "Browser tab has unexpectedly crashed" }));
    const got = diagnostics(d, ["mobile-india-1.json", "mobile-india-2.json"]);
    expect(got[0]).toMatchObject({ file: "mobile-india-1.json", exit_code: 1, attempts: 2, runtime_error: { code: "TARGET_CRASHED" } });
    expect(got[1].note).toMatch(/no diagnostics/);
    rmSync(d, { recursive: true });
  });
  it("round-trips a stderr tail with quotes, backslashes, newlines and escape bytes into valid JSON", () => {
    const d = mkdtempSync(path.join(tmpdir(), "lhdiag-"));
    const nasty = 'Error: "bad" C:\\tmp\\x \n second line\u001b[31mred\u001b[0m \ttab';
    writeFileSync(path.join(d, "err.tmp"), nasty);
    execFileSync("node", ["scripts/lh-diag.mjs", path.join(d, "mobile-india-1.diag.json"), "1", "2", path.join(d, "err.tmp")]);
    const got = JSON.parse(readFileSync(path.join(d, "mobile-india-1.diag.json"), "utf8"));
    expect(got).toEqual({ exit_code: 1, attempts: 2, stderr_tail: nasty });
    rmSync(d, { recursive: true });
  });
  it("says diagnostics are unreadable, with the parse error, instead of pretending there are none", () => {
    const d = mkdtempSync(path.join(tmpdir(), "lhdiag-"));
    writeFileSync(path.join(d, "mobile-india-1.diag.json"), "{not json");
    expect(diagnostics(d, ["mobile-india-1.json"])[0].note).toMatch(/^diagnostics unreadable: /);
    rmSync(d, { recursive: true });
  });
});
