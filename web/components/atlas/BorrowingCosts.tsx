/* Cards 6-7: the RBI policy repo rate as a step line (weekly WSS readings) and an ILLUSTRATIVE monthly EMI on Rs 50 lakh
   over 20 years at repo + 2.75 points. The repo rate is RBI's policy rate, not a home-loan offer; the EMI is labelled so. */
import repo from "@/lib/data/rbi-repo-weekly.json";
import { emi, emiSeries, ILLUSTRATIVE_SPREAD, repoSteps, segments } from "@/lib/boards/borrowing";
import { dmy, inr } from "@/lib/format";

const S = (repo as { series: { date: string; repo: number }[]; fetched: string }).series;

export default function BorrowingCosts() {
  if (S.length < 2) return null;
  const steps = repoSteps(S), first = S[0], last = S[S.length - 1];
  const t = (d: string) => new Date(d).getTime(), t0 = t(first.date), t1 = t(last.date);
  const lo = Math.min(...S.map((p) => p.repo)) - 0.25, hi = Math.max(...S.map((p) => p.repo)) + 0.25;
  const W = 560, H = 120, X = (d: string) => ((t(d) - t0) / (t1 - t0)) * W, Y = (v: number) => H - ((v - lo) / (hi - lo)) * H;
  // solid steps only within runs of weekly readings; gaps of more than 14 days are dashed "no reading", never bridged
  const { runs, gaps } = segments(S);
  const runPath = (r: { date: string; repo: number }[]) => r.map((p, i) => (i ? `H${X(p.date).toFixed(1)}V${Y(p.repo).toFixed(1)}` : `M${X(p.date).toFixed(1)} ${Y(p.repo).toFixed(1)}`)).join("") + (r.length === 1 ? `h2` : "");
  const peak = Math.max(...S.map((p) => p.repo));
  const emiNow = emi(5_000_000, last.repo + ILLUSTRATIVE_SPREAD, 20), emiPeak = emi(5_000_000, peak + ILLUSTRATIVE_SPREAD, 20);
  return (
    <div className="b-c" data-card="borrowing" style={{ flex: "1 1 min(100%, 520px)", minWidth: 0 }}>
      <div className="b-h" style={{ fontSize: "20px" }}>What borrowing costs</div>
      <p className="b-src" style={{ margin: 0 }}>Policy repo rate as observed in RBI weekly supplements (not dated to policy decisions). Dashed: no weekly reading in the source, {gaps.length} {gaps.length === 1 ? "gap" : "gaps"}.</p>
      <p style={{ margin: 0, fontSize: "15px" }}>RBI policy repo rate: <b>{last.repo.toFixed(2)}%</b> (week ended {dmy(last.date)}), {last.repo === peak ? "the highest reading in this period" : `against a high of ${peak.toFixed(2)}% in this period`}.</p>
      <svg viewBox={`-4 -8 ${W + 8} ${H + 16}`} role="img" aria-label={`Policy repo rate as observed in RBI weekly supplements: ${steps.map((p) => `${p.repo}% first seen in the week ended ${p.date}`).join("; ")}`} style={{ width: "100%", height: "auto", maxHeight: "200px" }}>
        {runs.map((r) => <path key={r[0].date} d={runPath(r)} fill="none" stroke="#2FC4B5" strokeWidth="2.5" vectorEffect="non-scaling-stroke" />)}
        {gaps.map((g) => { const a0 = S.find((p) => p.date === g.from)!, b0 = S.find((p) => p.date === g.to)!; return <line key={g.from} x1={X(g.from)} x2={X(g.to)} y1={Y(a0.repo)} y2={Y(b0.repo)} strokeDasharray="3 4" style={{ stroke: "var(--k-text-8FA1B4)" }} strokeWidth="1.5" vectorEffect="non-scaling-stroke"><title>{`No weekly reading for ${g.days} days`}</title></line>; })}
        {S.map((p) => <circle key={p.date} cx={X(p.date)} cy={Y(p.repo)} r="7" fill="transparent" tabIndex={0} data-tip={`Week ended ${dmy(p.date)}: policy repo rate ${p.repo.toFixed(2)}%`} />)}
      </svg>
      <DateTicks from={first.date} to={last.date} />
      <ol aria-label="Repo rate changes, as first seen in the weekly supplements" style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexWrap: "wrap", gap: "6px" }}>
        {steps.map((p) => (
          <li key={p.date} style={{ fontSize: "13px", padding: "4px 8px", borderRadius: "8px", border: "1px solid var(--k-border-22364F)", fontVariantNumeric: "tabular-nums" }}>
            <b>{p.repo.toFixed(2)}%</b> <span style={{ color: "var(--k-text-A9B8C8)" }}>first seen {new Date(p.date).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })}</span>
          </li>
        ))}
      </ol>
      <EmiLine />
      <div style={{ display: "grid", gap: "6px", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 200px), 1fr))" }}>
        <div><div className="b-src" style={{ margin: 0 }}>Illustrative EMI, Rs 50 lakh, 20 years, at the latest repo reading</div><div className="b-h" style={{ fontSize: "24px" }}>₹{inr(Math.round(emiNow))}/mo</div></div>
        <div><div className="b-src" style={{ margin: 0 }}>Same loan at the period high ({peak.toFixed(2)}% repo)</div><div className="b-h" style={{ fontSize: "24px" }}>₹{inr(Math.round(emiPeak))}/mo</div></div>
      </div>
      <p className="b-src" style={{ margin: 0 }}>Illustration only: loan rate assumed at repo + {ILLUSTRATIVE_SPREAD} points; actual home-loan rates vary by lender and borrower. Repo rate: RBI Weekly Statistical Supplement, {S.length} weekly readings {dmy(first.date)} to {dmy(last.date)} (a change shows from the first weekly reading at the new rate).</p>
    </div>
  );
}

/* Card 7: illustrative EMI over time, one value per weekly repo reading (same runs and dashed source gaps as the repo line). */
function EmiLine() {
  const E = emiSeries(S);
  const { runs, gaps } = segments(E);
  const t = (d: string) => new Date(d).getTime(), t0 = t(E[0].date), t1 = t(E[E.length - 1].date);
  const lo = Math.min(...E.map((p) => p.repo)), hi = Math.max(...E.map((p) => p.repo));
  const W = 560, H = 70, X = (d: string) => ((t(d) - t0) / (t1 - t0)) * W, Y = (v: number) => H - ((v - lo) / (hi - lo || 1)) * H;
  const runPath = (r: { date: string; repo: number }[]) => r.map((p, i) => (i ? `H${X(p.date).toFixed(1)}V${Y(p.repo).toFixed(1)}` : `M${X(p.date).toFixed(1)} ${Y(p.repo).toFixed(1)}`)).join("") + (r.length === 1 ? "h2" : "");
  return (
    <div data-emi-line="" style={{ display: "grid", gap: "4px" }}>
      <div className="b-src" style={{ margin: 0 }}>Illustrative EMI over time, Rs 50 lakh over 20 years at each week&rsquo;s repo + {ILLUSTRATIVE_SPREAD} points: ₹{inr(lo)} to ₹{inr(hi)} a month</div>
      <svg viewBox={`-4 -6 ${W + 8} ${H + 12}`} role="img" aria-label={`Illustrative monthly EMI on Rs 50 lakh over 20 years at repo + ${ILLUSTRATIVE_SPREAD} points, from ₹${inr(E[0].repo)} (${E[0].date}) to ₹${inr(E[E.length - 1].repo)} (${E[E.length - 1].date})`} style={{ width: "100%", height: "auto", maxHeight: "110px" }}>
        {runs.map((r) => <path key={r[0].date} d={runPath(r)} fill="none" stroke="#F0825A" strokeWidth="2" vectorEffect="non-scaling-stroke" />)}
        {gaps.map((g) => { const a0 = E.find((p) => p.date === g.from)!, b0 = E.find((p) => p.date === g.to)!; return <line key={g.from} x1={X(g.from)} x2={X(g.to)} y1={Y(a0.repo)} y2={Y(b0.repo)} strokeDasharray="3 4" style={{ stroke: "var(--k-text-8FA1B4)" }} strokeWidth="1.5" vectorEffect="non-scaling-stroke"><title>{`No weekly reading for ${g.days} days`}</title></line>; })}
        {E.map((p) => <circle key={p.date} cx={X(p.date)} cy={Y(p.repo)} r="7" fill="transparent" tabIndex={0} data-tip={`Week ended ${dmy(p.date)}: illustrative EMI ₹${inr(Math.round(p.repo))} a month (Rs 50 lakh, 20 years, repo + ${ILLUSTRATIVE_SPREAD} points)`} />)}
      </svg>
      <DateTicks from={E[0].date} to={E[E.length - 1].date} />
    </div>
  );
}

/* Start / mid / end month labels under a time chart, in HTML so they stay readable at 320px (SVG text would scale down). */
function DateTicks({ from, to }: { from: string; to: string }) {
  const mid = new Date((new Date(from).getTime() + new Date(to).getTime()) / 2).toISOString().slice(0, 10);
  return (
    <div aria-hidden="true" data-ticks="" style={{ position: "relative", height: "16px", fontSize: "12px", color: "var(--k-text-A9B8C8)", marginTop: "-6px" }}>
      {[from, mid, to].map((d, i) => (
        <span key={d} style={{ position: "absolute", left: `${(i / 2) * 100}%`, transform: i === 0 ? "none" : i === 1 ? "translateX(-50%)" : "translateX(-100%)", whiteSpace: "nowrap" }}>
          {new Date(d).toLocaleDateString("en-IN", { month: "short", year: "numeric", timeZone: "UTC" })}
        </span>
      ))}
    </div>
  );
}
