// Plain-language copy for each price status reason the API can send. No vendor names, no invented numbers.
export const REASON_COPY: Record<string, string> = {
  no_price_data: "We do not have price data for this area yet.",
  limited_data: "Based on limited data, so the range is broad.",
  prices_vary_widely: "Prices here vary widely, so the range is wide.",
  area_measure_not_stated: "Indicative: the area measure is not stated.",
  received_only_date: "We cannot date this price, so we do not trend it.",
  public_refresh_pending: "This area is being refreshed. Numbers return shortly.",
};
export const REASON_FALLBACK = "We do not have price data for this area yet.";

export function reasonLines(reasons: string[] | undefined, tier: string): string[] {
  const known = (reasons ?? []).map((r) => REASON_COPY[r]).filter((t): t is string => !!t);
  if (known.length > 0) return known;
  return tier === "range" || tier === "figure" ? [] : [REASON_FALLBACK];
}

const BASIS: Record<string, string> = { carpet: "carpet area", built_up: "built-up area", super_built_up: "super built-up area" };
export const basisText = (b: string | null): string | null => (b && b !== "unknown" ? (BASIS[b] ?? b.replace(/_/g, " ")) : null);
