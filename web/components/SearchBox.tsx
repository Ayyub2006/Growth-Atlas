"use client";
import { Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useId, useRef, useState } from "react";
import type { SearchResult } from "@/lib/api";
import { searchOptions } from "@/lib/search-options";

/** Tells the analytics emitter (lib/analytics.ts) about a finished search. n is the number of results; 0 is a real answer. */
const track = (q: string, n: number) => window.dispatchEvent(new CustomEvent("atlas:track", { detail: { type: "search", q, n } }));

type Result = SearchResult;
const DEBOUNCE_MS = 150;

export default function SearchBox({
  inputId = "areasearch",
  placeholder = "Search city, state, or area",
}: {
  inputId?: string;
  placeholder?: string;
} = {}) {
  const router = useRouter();
  const listId = useId();
  const [results, setResults] = useState<Result[]>([]);
  const [note, setNote] = useState("");
  const seq = useRef(0); // every lookup gets a number; only the latest one may update the list
  const ctl = useRef<AbortController | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  /** Looks a query up. Resolves null when a newer lookup has started (this answer is stale and must be ignored).
   *  `ok: false` means search was UNAVAILABLE (non-2xx, offline, malformed body): that is not the same as "no such area". */
  const lookup = async (q: string): Promise<{ results: Result[]; ok: boolean } | null> => {
    ctl.current?.abort();
    const c = new AbortController();
    ctl.current = c;
    const mine = ++seq.current;
    try {
      const res = await fetch(`/api/v1/search?q=${encodeURIComponent(q)}`, { signal: c.signal });
      const json = res.ok ? ((await res.json()) as { results?: unknown }) : null;
      const out = Array.isArray(json?.results) ? { results: json.results as Result[], ok: true } : { results: [], ok: false };
      return mine === seq.current ? out : null;
    } catch {
      return mine === seq.current ? { results: [], ok: false } : null; // an aborted (superseded) lookup is dropped by the seq check
    }
  };

  const onInput = (value: string) => {
    setNote("");
    const hit = searchOptions(results).find((r) => r.value.toLowerCase() === value.toLowerCase()); // a chosen option (its value is unique)
    if (hit) {
      track(value, results.length);
      router.push(hit.url);
      return;
    }
    if (timer.current) clearTimeout(timer.current);
    if (value.trim().length < 2) {
      seq.current++; // a pending answer for an older, longer query must not come back
      ctl.current?.abort();
      setResults([]);
      return;
    }
    timer.current = setTimeout(() => void lookup(value.trim()).then((r) => { if (r) setResults(r.results); }), DEBOUNCE_MS);
  };

  /** Enter or the mobile "search" key: go to the exact match, else the first result, else say there is none. */
  const onSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const q = (new FormData(e.currentTarget).get("q") as string | null)?.trim() ?? "";
    if (q.length < 2) return;
    if (timer.current) clearTimeout(timer.current);
    const found = await lookup(q);
    if (found === null) return; // a newer keystroke took over
    setResults(found.results);
    if (found.ok) track(q, found.results.length);
    if (!found.ok) {
      setNote("Search is temporarily unavailable; try again."); // keep the query and the page; Enter retries
      return;
    }
    const pick = found.results.find((r) => r.name.toLowerCase() === q.toLowerCase()) ?? found.results[0];
    if (pick) router.push(pick.url);
    else setNote(`No area found for "${q}".`);
  };

  return (
    <form className="search ga-search" role="search" onSubmit={(e) => void onSubmit(e)}>
      <label htmlFor={inputId} className="hide-sr">Search an area or city</label>
      <div className="ga-search-field">
        <Search size={16} strokeWidth={1.9} className="ga-search-icon" aria-hidden="true" />
        <input
          id={inputId}
          name="q"
          type="search"
          enterKeyHint="search"
          list={listId}
          placeholder={placeholder}
          autoComplete="off"
          onChange={(e) => onInput(e.target.value)}
        />
      </div>
      <datalist id={listId}>
        {searchOptions(results).map((r) => <option key={r.url} value={r.value} label={r.type} />)}
      </datalist>
      <p className="search-note" role="status" aria-live="polite">{note}</p>
    </form>
  );
}
