import { execFileSync } from "child_process";

// Read access to the preview database for end-to-end proofs ("did the event really arrive"). It runs psql inside the db container
// with `docker exec`, so the Playwright run needs the docker CLI and socket (see PERF.md). Values are never interpolated from
// the page: callers pass constants and ids made by the test itself.
const CONTAINER = process.env.ATLAS_DB_CONTAINER ?? "realty-atlas-db-1";

export function sql(query: string): string {
  return execFileSync("docker", ["exec", CONTAINER, "psql", "-U", "atlas", "-d", "atlas", "-At", "-F", "|", "-c", query], { encoding: "utf8", timeout: 20_000 }).trim();
}

export const rows = <T = Record<string, unknown>>(query: string): T[] => JSON.parse(sql(`select coalesce(jsonb_agg(t), '[]'::jsonb) from (${query}) t`)) as T[];

/** Polls until fn returns a truthy value (the collector answers 204 before the row is visible to a second connection). */
export async function until<T>(fn: () => T | Promise<T>, what: string, ms = 12_000): Promise<NonNullable<T>> {
  const end = Date.now() + ms;
  let last: unknown;
  while (Date.now() < end) {
    try { const v = await fn(); if (v) return v as NonNullable<T>; } catch (e) { last = e; }
    await new Promise((r) => setTimeout(r, 400));
  }
  throw new Error(`timed out waiting for ${what}${last ? `: ${String(last)}` : ""}`);
}
