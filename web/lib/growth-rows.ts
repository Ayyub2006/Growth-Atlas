// Server-safe: GrowingAreas.tsx is a "use client" file, so the server cannot call functions exported from it.
export type GrowthRow = { slug: string; name: string; href: string; total: number; future: number; started: Record<"1" | "3" | "5", number>; before: Record<"1" | "3" | "5", number> };
/** What crosses the server to client boundary: no href (rebuilt from base + slug) and no `future` (never read here). */
export type GrowthClientRow = Omit<GrowthRow, "href" | "future">;
/** An area with no declared start in any window is never ranked and never counted as thin, so it need not be sent. */
export const toClientRows = (rows: GrowthRow[]): GrowthClientRow[] => rows.filter((r) => r.started["1"] > 0 || r.started["3"] > 0 || r.started["5"] > 0).map(({ slug, name, total, started, before }) => ({ slug, name, total, started, before }));
