/** Geometry for the reference band rows (.bd): a value range placed on a log axis as left/width percentages. */
export type Span = { left: string; width: string };

export function axis(values: number[]): { min: number; max: number } {
  const v = values.filter((x) => x > 0);
  if (v.length === 0) return { min: 1, max: 10 };
  return { min: Math.min(...v) / 1.15, max: Math.max(...v) * 1.15 };
}

export function span(low: number, high: number, ax: { min: number; max: number }): Span {
  const f = (x: number) => (Math.log(Math.max(x, ax.min)) - Math.log(ax.min)) / (Math.log(ax.max) - Math.log(ax.min));
  const l = Math.max(0, Math.min(1, f(low))), h = Math.max(l, Math.min(1, f(high)));
  return { left: `${(l * 100).toFixed(1)}%`, width: `${Math.max(1.5, (h - l) * 100).toFixed(1)}%` };
}

/** A share of a total as a whole percent, never a fake 0 for a non-zero part. */
export const share = (n: number, total: number): string => (total > 0 ? `${Math.max(n > 0 ? 1 : 0, Math.round((n / total) * 100))}%` : "");
