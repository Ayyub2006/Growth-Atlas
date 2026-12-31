// Writes <report>.diag.json for one Lighthouse run. The stderr tail is read from a FILE and serialised with JSON.stringify,
// never interpolated into a shell string, so quotes, backslashes, newlines and escape bytes survive intact.
//   node scripts/lh-diag.mjs <out.diag.json> <exit_code> <attempts> <stderr_file>
import { readFileSync, writeFileSync } from "fs";

const TAIL = 800;
export function diagObject(exitCode, attempts, stderrText) {
  return { exit_code: Number(exitCode), attempts: Number(attempts), stderr_tail: stderrText.slice(-TAIL) };
}

if (process.argv[1] && process.argv[1].endsWith("lh-diag.mjs")) {
  const [out, code, attempts, errFile] = process.argv.slice(2);
  let text = "";
  try { text = readFileSync(errFile, "utf8"); } catch (e) { text = `(stderr unreadable: ${e.message})`; }
  writeFileSync(out, JSON.stringify(diagObject(code, attempts, text)));
}
