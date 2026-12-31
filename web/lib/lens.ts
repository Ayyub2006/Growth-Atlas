import { inr } from "@/lib/format";
// Pure helpers for the Budget lens: which property types have evidence, how the output is labelled, which nearby areas have data.
export type LensType = "flat" | "house" | "plot";
export const LENS_TYPES: { id: LensType; label: string }[] = [{ id: "flat", label: "Flat" }, { id: "house", label: "House" }, { id: "plot", label: "Plot" }];

export type TypicalSize = { area_basis: string; size_sqft: { low: number; high: number }; price_typical: { low: number; high: number }; n_listings: number | null; as_of: string | null };
export type LensArea =
  | { slug: string; name: string; status: "tracking" | "updating"; message: string }
  | { slug: string; name: string; status: "range" | "figure"; size_sqft_range: { low: number; high: number }; price_range: { low: number; high: number }; area_basis: string; as_of: string | null; indicative?: boolean };
export type LensData = { areas: (LensArea & { typical_sizes?: TypicalSize[] })[]; assumptions: string[] };

/** Evidence means some selected area has a range or figure tier for this type. Tracking and updating never count. */
export const hasEvidence = (lens: LensData | null | undefined): boolean => !!lens?.areas.some((a) => "size_sqft_range" in a || (a.typical_sizes?.length ?? 0) > 0);

export function pickType(avail: Record<LensType, boolean>, current: LensType): LensType | null {
  if (avail[current]) return current;
  return LENS_TYPES.find((t) => avail[t.id])?.id ?? null;
}

export const basisLabel = (basis: string): string => (basis === "unknown" ? "" : `${basis.replace(/_/g, " ")} area`);
const cap = (s: string): string => s[0].toUpperCase() + s.slice(1);
export const typeLabel = (type: LensType, basis: string): string => (basis === "unknown" ? cap(type) : `${cap(type)}, ${basisLabel(basis)}`);

type ListCard = { slug: string; name: string; url: string; tier: string };
export type Nearby = { slug: string; name: string; url: string; types: LensType[] };

export type NearbyResult = { nearby: Nearby[]; other: Nearby[] };

/**
 * Areas with a range or figure in some type, minus the chosen ones. `nearby` holds ONLY slugs from `near` (the supplied nearest
 * areas, in that order); `other` holds the rest and is meant for a separately headed list, shown only when `nearby` is empty.
 * The two lists are never merged: a far area is never called nearby.
 */
export function nearbyWithData(lists: Partial<Record<LensType, ListCard[]>>, near: string[], exclude: string[], max = 3): NearbyResult {
  const found = new Map<string, Nearby>();
  for (const t of LENS_TYPES) {
    for (const c of lists[t.id] ?? []) {
      if (exclude.includes(c.slug) || (c.tier !== "range" && c.tier !== "figure")) continue;
      const have = found.get(c.slug) ?? { slug: c.slug, name: c.name, url: c.url, types: [] };
      found.set(c.slug, { ...have, types: [...have.types, t.id] });
    }
  }
  const all = [...found.values()];
  const nearby = near.flatMap((s) => all.filter((a) => a.slug === s)).slice(0, max);
  const other = all.filter((a) => !near.includes(a.slug)).slice(0, max);
  return { nearby, other };
}

/** Budget in lakh: the board's slider range and step; the typed field shares them so both always agree. */
export const BUDGET_MIN = 30, BUDGET_MAX = 200, BUDGET_STEP = 5;

/** A typed budget draft ("85", "85 lakh", "1.5 cr", "1.25 crore") in lakh; null for anything that is not a positive number. */
export function parseBudget(draft: string): number | null {
  const m = draft.trim().toLowerCase().match(/^(\d+(?:\.\d+)?)\s*(lakh|lac|l|crore|cr)?$/);
  if (!m) return null;
  const n = Number(m[1]) * (m[2] === "crore" || m[2] === "cr" ? 100 : 1);
  return Number.isFinite(n) && n > 0 ? n : null;
}

export const clampBudget = (lakh: number): number =>
  Math.min(BUDGET_MAX, Math.max(BUDGET_MIN, Math.round(lakh / BUDGET_STEP) * BUDGET_STEP));

const sqft = (r: { low: number; high: number }) => `${inr(r.low)}–${inr(r.high)}`;

/** One row per area for the same budget: typical carpet and super built-up sizes kept apart; a range whose area measure is
 *  not stated is shown only when no typical size exists, as the wide (indicative) range. Nothing is pooled or converted. */
export function compareRows(lens: LensData, here: string) {
  return lens.areas.map((a) => {
    const ts = a.typical_sizes ?? [];
    const c = ts.find((t) => t.area_basis === "carpet"), s = ts.find((t) => t.area_basis === "super_built_up");
    const wide = !c && !s && "size_sqft_range" in a && a.size_sqft_range ? sqft(a.size_sqft_range) : null;
    return { slug: a.slug, name: a.name, here: a.slug === here, carpet: c ? sqft(c.size_sqft) : null,
      superBuiltUp: s ? sqft(s.size_sqft) : null, wide, n: c?.n_listings ?? null };
  });
}
