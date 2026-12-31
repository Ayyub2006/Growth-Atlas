/* Server search: the home form's no-JS / pre-hydration path (GET /search?q=). Exact name match (or a single result) goes
   straight to its page; otherwise the results are listed as plain links. Never indexed. */
import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { ApiUnavailable, apiGet } from "@/lib/api";
import { sameSitePath } from "@/lib/safe-href";
import { pickSearchTarget, searchContext } from "@/lib/search-pick";

export const metadata: Metadata = { title: "Search · Growth Atlas", robots: { index: false, follow: true } };
type Result = { name: string; url: string; type?: string };
const ORIGIN = "https://growthatlas.in"; // only for path validation: a result must be a plain path on this site

export default async function SearchPage({ searchParams }: { searchParams: Promise<{ q?: string | string[] }> }) {
  const raw = (await searchParams).q;
  const q = (Array.isArray(raw) ? raw[0] : raw ?? "").trim().slice(0, 60); // the API accepts at most 60 characters (longer -> 422, which read as an outage)
  // the no-JS fallback must not itself 500 when the API is down: ONLY ApiUnavailable becomes the "temporarily unavailable"
  // message; any other error still surfaces normally
  let data: { results?: Result[] } | null = null;
  if (q.length >= 2) {
    try { data = await apiGet<{ results?: Result[] }>(`/search?q=${encodeURIComponent(q)}`, { noStore: true }); }
    catch (e) { if (!(e instanceof ApiUnavailable)) throw e; }
  }
  const results = (data?.results ?? []).flatMap((r) => { const p = sameSitePath(r.url, ORIGIN); return p ? [{ ...r, url: p }] : []; });
  const t = pickSearchTarget(q, data?.results ?? []);
  if ("go" in t) redirect(t.go);
  return (
    <section aria-labelledby="search-h" style={{ padding: "12px 16px", maxWidth: "720px", margin: "0 auto", boxSizing: "border-box", width: "100%", display: "grid", gridTemplateColumns: "minmax(0, 1fr)", gap: "16px", alignContent: "start" }}>
      <h1 id="search-h" style={{ margin: 0 }}>Search</h1>
      <form action="/search" method="get" role="search" style={{ display: "flex", gap: "8px", alignItems: "center" }}>
        <label htmlFor="q" style={{ position: "absolute", left: "-9999px" }}>Search a state, city or area</label>
        <input id="q" name="q" type="search" maxLength={60} defaultValue={q} placeholder="Find a place" autoComplete="off" style={{ flex: "1 1 0", minWidth: 0, minHeight: "44px", padding: "0 12px", fontSize: "16px" }} />
        <button type="submit" className="btn" style={{ minHeight: "44px" }}>Search</button>
      </form>
      {q.length < 2 ? <p>Type at least two letters of a state, city or area.</p>
        : data === null ? <p>Search is temporarily unavailable. Try again, or start from <Link href="/">India</Link>.</p>
        : results.length === 0 ? <p>No state, city or area found for &ldquo;{q}&rdquo;. Try a nearby city, or start from <Link href="/">India</Link>.</p>
        : <>
            <p>{results.length} {results.length === 1 ? "place matches" : "places match"} &ldquo;{q}&rdquo;:</p>
            <ul style={{ margin: 0, paddingLeft: "20px", display: "grid", gap: "4px" }}>
              {results.map((r) => <li key={r.url}><a href={r.url} style={{ display: "inline-block", minHeight: "24px" }}>{r.name}</a> <span style={{ color: "var(--ink2)" }}>· {searchContext(r.url, r.type)}</span></li>)}
            </ul>
          </>}
    </section>
  );
}
