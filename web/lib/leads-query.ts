/* Filters of the advertiser leads page, turned into the query string the API takes (only set filters are sent; the page is 1-based). */
export type LeadFilters = { q: string; status: string; ad_id: string; from: string; to: string };
export const NO_FILTERS: LeadFilters = { q: "", status: "", ad_id: "", from: "", to: "" };

export function leadsQuery(f: LeadFilters, page?: number): string {
  const p = new URLSearchParams();
  for (const k of ["q", "status", "ad_id", "from", "to"] as const) { const v = f[k].trim(); if (v) p.set(k, v); }
  if (page && page > 1) p.set("page", String(page));
  const s = p.toString();
  return s ? `?${s}` : "";
}

/** "26 to 50 of 61", or "none" when there is nothing. */
export function rangeText(page: number, size: number, total: number): string {
  if (!total) return "none";
  return `${(page - 1) * size + 1} to ${Math.min(page * size, total)} of ${total.toLocaleString("en-IN")}`;
}

/** Select-all for one page: every id selected -> clear them, otherwise add them (ids on other pages are kept). */
export function togglePage(selected: ReadonlySet<number>, pageIds: number[]): Set<number> {
  const next = new Set(selected);
  const all = pageIds.length > 0 && pageIds.every((i) => next.has(i));
  for (const i of pageIds) { if (all) next.delete(i); else next.add(i); }
  return next;
}
