/** Cards 6-7: policy repo rate (RBI WSS weekly readings) and an ILLUSTRATIVE EMI. The repo rate is not a home-loan rate;
 *  the EMI uses repo + ILLUSTRATIVE_SPREAD and says so wherever it is shown. */
export const ILLUSTRATIVE_SPREAD = 2.75; // percentage points over repo, a common external-benchmark home-loan spread (illustration only)

export function emi(principal: number, annualPct: number, years: number): number {
  const r = annualPct / 1200, n = years * 12;
  return r === 0 ? principal / n : (principal * r * (1 + r) ** n) / ((1 + r) ** n - 1);
}

export function repoSteps(series: { date: string; repo: number }[]) {
  return series.filter((p, i) => i === 0 || p.repo !== series[i - 1].repo);
}

/** Runs of readings at most 14 days apart, and the gaps between them: a gap is drawn as "no reading", never bridged, so a
 *  rate change inside a gap is not dated to the first reading after it. */
export function segments(series: { date: string; repo: number }[], maxDays = 14) {
  const runs: { date: string; repo: number }[][] = [];
  const gaps: { from: string; to: string; days: number }[] = [];
  for (const p of series) {
    const run = runs.at(-1), prev = run?.at(-1);
    const days = prev ? Math.round((new Date(p.date).getTime() - new Date(prev.date).getTime()) / 86_400_000) : 0;
    if (!run || days > maxDays) { if (prev) gaps.push({ from: prev.date, to: p.date, days }); runs.push([p]); } else run.push(p);
  }
  return { runs, gaps };
}

/** Illustrative EMI (Rs 50 lakh, 20 years, repo + spread) at each weekly reading. Returned in the same {date, repo} shape so
 *  the same run/gap segmentation draws it (the value field holds the EMI in rupees). */
export const emiSeries = (series: { date: string; repo: number }[], principal = 5_000_000, years = 20) =>
  series.map((p) => ({ date: p.date, repo: Math.round(emi(principal, p.repo + ILLUSTRATIVE_SPREAD, years)) }));
