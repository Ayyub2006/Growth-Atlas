// Gate: exit 1 unless all 50 reports exist and every median meets its threshold (see lh-lib.mjs).
//   node scripts/lh-gate.mjs [--write perf]   writes perf/latest.json and perf/history/<stamp>.json for /admin/performance
import { mkdirSync, readFileSync, writeFileSync } from "fs";
import { diagnostics, evaluate } from "./lh-lib.mjs";

const dir = process.env.LH_OUT ?? "/tmp/lh";
const r = evaluate(dir);
const at = process.argv.indexOf("--write");
if (at > 0) {
  // the single revision: REVISION at the repo root (written by deploy/sync.sh), line 1
  let sha = "unknown";
  try { sha = readFileSync(process.env.REVISION_FILE ?? "../REVISION", "utf8").split("\n")[0].trim() || "unknown"; } catch { /* missing REVISION: recorded as unknown, which the launch check rejects */ }
  const out = process.argv[at + 1];
  const run = { run_at: new Date().toISOString(), git_sha: sha, complete: r.complete, expected: r.expected, found: r.found, missing: r.missing, invalid: r.invalid, gate: r.gate, load: r.load, reasons: r.reasons, results: r.rows, diagnostics: diagnostics(dir, r.missing) };
  mkdirSync(`${out}/history`, { recursive: true });
  // every failed or invalid run keeps its own diagnostics next to the history: perf/runs/<stamp>/<report>.json
  const stamp = run.run_at.replace(/[-:]/g, "").replace(/\.\d+Z/, "Z");
  if (run.diagnostics.length) { mkdirSync(`${out}/runs/${stamp}`, { recursive: true }); for (const d of run.diagnostics) writeFileSync(`${out}/runs/${stamp}/${d.file}`, JSON.stringify(d, null, 2)); }
  writeFileSync(`${out}/latest.json`, JSON.stringify(run, null, 2));
  writeFileSync(`${out}/history/${run.run_at.replace(/[-:]/g, "").replace(/\.\d+Z/, "Z")}.json`, JSON.stringify(run, null, 2));
}
console.log(r.gate === "pass" ? `GATE PASS (${r.found}/${r.expected} reports)` : `GATE ${r.gate === "incomplete" ? "INCOMPLETE" : "FAIL"} (${r.found}/${r.expected} reports)\n- ${r.reasons.join("\n- ")}`);
process.exit(r.gate === "pass" ? 0 : 1);
