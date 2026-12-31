// Search suggestions as datalist options. Two results can share a name (the state Delhi and the city Delhi): their option values must differ
// so each can be chosen, so a duplicated name gets its type in brackets. Typing the bare name still goes to the broadest match (results arrive broad-first).
import type { SearchResult } from "./api";

export type SearchOption = SearchResult & { value: string };

export function searchOptions(results: SearchResult[]): SearchOption[] {
  return results.map((r) => ({ ...r, value: results.filter((x) => x.name.toLowerCase() === r.name.toLowerCase()).length > 1 ? `${r.name} (${r.type})` : r.name }));
}
