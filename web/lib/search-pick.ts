import { slugify } from "@/lib/format";
import { sameSitePath } from "@/lib/safe-href";
import { ALL_STATES } from "@/lib/states";

const ORIGIN = "https://growthatlas.in"; // only to resolve paths: a target must be a plain path on this site

/** One rule for the JS search and the server /search page: go straight to a place only for an exact name match or a single
 *  result, and only when its URL is a plain same-site path; otherwise show the list (/search?q=). Never "the first hit". */
export function pickSearchTarget(q: string, results: { name: string; url: string; match?: string }[]): { go: string } | { list: string } {
  const safe = results.flatMap((r) => { const p = sameSitePath(r.url, ORIGIN); return p ? [{ ...r, url: p }] : []; });
  const exacts = safe.filter((r) => r.name.toLowerCase() === q.trim().toLowerCase());
  // exactly ONE exact name (e.g. Gandhinagar is a city AND an Ahmedabad area: list both), else a single result overall
  const exact = exacts.length === 1 ? exacts[0] : exacts.length === 0 && results.length === 1 && safe.length === 1 && safe[0].match !== "review" ? safe[0] : undefined;
  return exact ? { go: exact.url } : { list: `/search?q=${encodeURIComponent(q.trim())}` };
}

const STATE_BY_SLUG = new Map(ALL_STATES.map((n) => [slugify(n), n]));
const title = (slug: string) => slug.split("-").map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(" ");
const KIND: Record<string, string> = { state: "State or union territory", city: "City", locality: "Area", area: "Area" };

/** Kind + place from a validated path, so same-name results are told apart ("City in Gujarat", "Area in Ahmedabad, Gujarat"). */
export function searchContext(path: string, type?: string): string {
  const [st, city] = path.split("/").filter(Boolean);
  const state = STATE_BY_SLUG.get(st) ?? title(st ?? "");
  const kind = KIND[type ?? ""] ?? (city ? (path.split("/").filter(Boolean).length > 2 ? "Area" : "City") : "State or union territory");
  if (!city || kind.startsWith("State")) return kind;
  return path.split("/").filter(Boolean).length > 2 ? `${kind} in ${title(city)}, ${state}` : `${kind} in ${state}`;
}
