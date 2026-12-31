/* Axis ticks for the dashboard charts. Pure, so it can be unit-tested. */
export const nice = (max: number, steps: number) => { const raw = max / steps, p = 10 ** Math.floor(Math.log10(raw)), f = raw / p, n = f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10; return n * p; };

/** Ticks up to the first one that reaches `max`. A max that is not a positive finite number (a chart with no data) returns no ticks: the loop
 *  below never ends for NaN (`v >= NaN` is false), which exhausted the server heap on 2026-11-30. */
export const ticks = (max: number, fmt: (v: number) => string, steps = 4) => {
  if (!Number.isFinite(max) || max <= 0) return { max: 1, list: [] as { v: number; text: string }[] };
  const s = nice(max, steps), out: { v: number; text: string }[] = [];
  for (let v = s; ; v += s) { out.push({ v, text: fmt(v) }); if (v >= max) break; }
  return { max: out[out.length - 1].v, list: out };
};
