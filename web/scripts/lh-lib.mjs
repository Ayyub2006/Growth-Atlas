// Lighthouse gate logic (pure, tested in tests/unit/lh-gate.test.ts). Reads /tmp/lh/<form>-<page>-<n>.json.
import { existsSync, readFileSync } from "fs";

/** Per-run diagnostics for every report that is missing or invalid: exit code and stderr tail written by lighthouse.sh next to the report
 *  (<name>.diag.json) plus the `runtimeError` Lighthouse itself recorded in the LHR. */
export function diagnostics(dir, files) {
  const out = [];
  for (const file of files) {
    const base = file.replace(/\.json$/, "");
    let diag = {}, runtimeError = null;
    const df = `${dir}/${base}.diag.json`;
    if (!existsSync(df)) diag = { note: "no diagnostics file (the run never started?)" };
    else { try { diag = JSON.parse(readFileSync(df, "utf8")); } catch (e) { diag = { note: `diagnostics unreadable: ${e.message}` }; } }
    try { runtimeError = JSON.parse(readFileSync(`${dir}/${file}`, "utf8")).runtimeError ?? null; } catch { /* no usable LHR */ }
    out.push({ file, ...diag, runtime_error: runtimeError });
  }
  return out;
}

export const FORMS = ["mobile", "desktop"];
export const RUNS = 5; // median of 5: TBT swings with host load, and a median of 3 let one noisy run decide the page
// URL path per page; noindex_by_design pages may miss ONLY the is-crawlable SEO audit, and must be noindex in the same run.
export const PAGES = {
  india: { path: "/" },
  gujarat: { path: "/gujarat" },
  ahmedabad: { path: "/gujarat/ahmedabad" },
  // Bopal was noindex while the Ahmedabad city gate failed (no prices). With range prices published it is indexable, so it now has NO exception and must score SEO 100.
  bopal: { path: "/gujarat/ahmedabad/bopal" },
  project: { path: "/projects/37290", noindexByDesign: true },
};
export const THRESHOLD = { performance: { mobile: 95, desktop: 98 }, accessibility: 100, "best-practices": 100, seo: 100 };
export const EXPECTED = FORMS.length * Object.keys(PAGES).length * RUNS;

const med = (xs) => [...xs].sort((a, b) => a - b)[Math.floor(xs.length / 2)];

const REQUIRED_NUMERIC = ["largest-contentful-paint", "cumulative-layout-shift", "total-blocking-time"];

/** {j} for a usable report, {error} otherwise. A missing LCP, CLS or TBT makes the report INVALID, never 0. */
function parse(file) {
  let j;
  try { j = JSON.parse(readFileSync(file, "utf8")); } catch { return { error: "unparsable JSON" }; }
  if (!j.categories?.performance || !j.audits) return { error: "no categories or audits" };
  for (const id of REQUIRED_NUMERIC) {
    const v = j.audits[id]?.numericValue;
    if (typeof v !== "number" || !Number.isFinite(v)) return { error: `no numeric ${id}` };
  }
  return { j };
}

/** lighthouse.sh writes load.json: host CPU busy share sampled before EVERY run (own wait budget per run), plus 1-minute load at start and
 *  end. Returns {problem} when the record is missing, malformed or lacks a numeric waited_s per run: that is INCOMPLETE, never a pass. */
function readLoad(dir) {
  let l;
  try { l = JSON.parse(readFileSync(`${dir}/load.json`, "utf8")); } catch (e) { return { problem: e.code === "ENOENT" ? "no load record" : "load record unreadable" }; }
  if (!l || typeof l !== "object" || !["ok", "incomplete"].includes(l.status) || !Array.isArray(l.runs)) return { problem: "load record malformed" };
  if (!l.runs.every((r) => r && typeof r.waited_s === "number" && Number.isFinite(r.waited_s) && typeof r.busy_pct === "number")) return { problem: "load record malformed (a run has no numeric waited_s)" };
  if (l.status === "ok" && l.runs.length !== EXPECTED) return { problem: `load record covers ${l.runs.length} of ${EXPECTED} runs` };
  return { load: l };
}

export function evaluate(dir) {
  const { load, problem } = readLoad(dir);
  const missing = [], invalid = [], reasons = [], rows = [];
  let found = 0;
  for (const form of FORMS) {
    for (const [page, spec] of Object.entries(PAGES)) {
      const reports = [], tuples = [];
      for (let n = 1; n <= RUNS; n++) {
        const f = `${dir}/${form}-${page}-${n}.json`;
        const name = `${form}-${page}-${n}.json`;
        const p = existsSync(f) ? parse(f) : { error: "file missing" };
        if (p.j) {
          reports.push(p.j); found++;
          // every run's own numbers, so a median can never hide an outlier
          const a = p.j.audits, lr = load?.runs?.find((r) => r.run === `${form}-${page}-${n}`);
          tuples.push({ n, performance: Math.round((p.j.categories.performance.score ?? 0) * 100), lcp_ms: Math.round(a["largest-contentful-paint"].numericValue), tbt_ms: Math.round(a["total-blocking-time"].numericValue),
            fcp_ms: Math.round(a["first-contentful-paint"]?.numericValue ?? NaN), si_ms: Math.round(a["speed-index"]?.numericValue ?? NaN), cpu_busy_pct: lr?.busy_pct ?? null, others_cpu_pct: lr?.others_cpu_pct ?? null, valid: true });
        } else {
          tuples.push({ n, valid: false, reason: p.error });
          missing.push(name);
          if (p.error !== "file missing") { invalid.push({ file: name, reason: p.error }); reasons.push(`invalid report: ${name} (${p.error})`); }
        }
      }
      if (reports.length === 0) continue;
      const score = (cat) => Math.round(med(reports.map((r) => r.categories[cat].score ?? 0)) * 100);
      const row = {
        page, form, url: spec.path,
        performance: score("performance"), accessibility: score("accessibility"), best_practices: score("best-practices"), seo: score("seo"),
        noindex_by_design: !!spec.noindexByDesign,
        lcp_ms: Math.round(med(reports.map((r) => r.audits["largest-contentful-paint"].numericValue))),
        cls: +med(reports.map((r) => r.audits["cumulative-layout-shift"].numericValue)).toFixed(3),
        tbt_ms: Math.round(med(reports.map((r) => r.audits["total-blocking-time"].numericValue))),
        inp_ms: null,
        total_kb: Math.round(med(reports.map((r) => (r.audits["total-byte-weight"]?.numericValue ?? 0) / 1024))),
        js_kb: Math.round(med(reports.map((r) => (r.audits["network-requests"]?.details?.items ?? []).filter((i) => i.resourceType === "Script").reduce((a, i) => a + (i.transferSize ?? 0), 0) / 1024))),
        runs: reports.length,
        run_details: tuples,
      };
      rows.push(row);
      const need = (cat, min, have) => { if (have < min) reasons.push(`${form} ${page}: ${cat} ${have} < ${min}`); };
      need("performance", THRESHOLD.performance[form], row.performance);
      need("accessibility", THRESHOLD.accessibility, row.accessibility);
      need("best-practices", THRESHOLD["best-practices"], row.best_practices);
      if (spec.noindexByDesign) {
        for (const r of reports) {
          if (r.audits["is-crawlable"]?.score !== 0) reasons.push(`${form} ${page}: expected noindex but the page is indexable`);
          const others = Object.keys(r.audits).filter((id) => r.categories.seo.auditRefs?.some((a) => a.id === id) && id !== "is-crawlable" && r.audits[id].score === 0);
          if (others.length) reasons.push(`${form} ${page}: SEO misses beyond noindex: ${others.join(", ")}`);
        }
      } else {
        need("seo", THRESHOLD.seo, row.seo);
      }
    }
  }
  for (const m of missing) if (!invalid.some((i) => i.file === m)) reasons.push(`missing report: ${m}`);
  const busy = !!problem || load.status === "incomplete";
  if (problem) reasons.unshift(`INCOMPLETE: ${problem}`);
  else if (busy) reasons.unshift(`INCOMPLETE: ${load.reason || "the box never got quiet"} (busiest sample ${load.max_busy_pct_seen} percent)`);
  const complete = missing.length === 0 && !busy;
  const gate = busy ? "incomplete" : complete && reasons.length === 0 ? "pass" : "fail";
  return { complete, expected: EXPECTED, found, missing, invalid, gate, load: load ?? null, reasons: [...new Set(reasons)], rows };
}
