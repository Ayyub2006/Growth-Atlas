import fs from "fs";
import path from "path";

export type CaseStatus = "passed" | "failed";

/** The commit the preview is running: line 1 of REVISION when line 2 says clean, else "unknown" (deploy/launch_check.sh then refuses the receipt). */
export function deployedSha(): string {
  for (const f of ["../REVISION", "../../REVISION"]) {
    try {
      const [sha, state] = fs.readFileSync(path.resolve(process.cwd(), f), "utf8").split("\n");
      if (/^[0-9a-f]{7,40}$/.test(sha) && state === "clean") return sha;
    } catch { /* try the next place */ }
  }
  return "unknown";
}

/**
 * Writes a launch receipt (read by deploy/launch_check.sh). complete = every required case ran to a verdict; gate = pass only when
 * all of them passed. A case that never ran (an earlier one failed in serial mode) is simply absent, so the receipt reads incomplete.
 */
export function writeReceipt(file: string, required: readonly string[], results: Map<string, CaseStatus>, extra: Record<string, unknown> = {}) {
  const cases = required.filter((n) => results.has(n)).map((name) => ({ name, status: results.get(name)! }));
  const complete = cases.length === required.length;
  const gate = complete && cases.every((c) => c.status === "passed") ? "pass" : "fail";
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, JSON.stringify({ git_sha: deployedSha(), complete, gate, generated_at: new Date().toISOString(), base_url: process.env.BASE_URL ?? "http://127.0.0.1:8088", cases, ...extra }, null, 2) + "\n");
}
