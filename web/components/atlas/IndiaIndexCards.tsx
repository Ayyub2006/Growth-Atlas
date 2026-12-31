/* India index cards (Nash 2026-11-26, cards 1, 2, 4, 5 of the India list): ranked year-on-year change, a sparkline per city,
   compare two cities, and where RBI and NHB disagree at the same quarter. Server SVG; one small client card (compare). */
import CompareCities from "@/components/atlas/CompareCities";
import PricesVsInflation from "@/components/atlas/PricesVsInflation";
import BorrowingCosts from "@/components/atlas/BorrowingCosts";
import ReraNational from "@/components/atlas/ReraNational";
import HousingCreditNational from "@/components/atlas/HousingCreditNational";
import { sparkPath } from "@/lib/boards/india-cards";
import type { IndiaCardsData } from "@/lib/boards/india-cards-data";

const pct = (v: number) => `${v > 0 ? "+" : ""}${v.toFixed(1)}%`;

function RankBars({ title, note, rows, hrefs }: { title: string; note: string; rows: { city: string; yoy: number }[]; hrefs: Record<string, string> }) {
  const max = Math.max(1, ...rows.map((r) => Math.abs(r.yoy)));
  return (
    <div style={{ display: "grid", gap: "6px", minWidth: 0 }}>
      <div style={{ fontWeight: 600 }}>{title}</div>
      <p className="b-src" style={{ margin: 0 }}>{note}</p>
      <Bars rows={rows.length > 10 ? [...rows.slice(0, 5), ...rows.slice(-5)] : rows} max={max} hrefs={hrefs} split={rows.length > 10} />
      {rows.length > 10 && (
        <details>
          <summary style={{ cursor: "pointer", minHeight: "44px", display: "inline-flex", alignItems: "center", textDecoration: "underline" }}>Show all {rows.length} cities</summary>
          <Bars rows={rows} max={max} hrefs={hrefs} split={false} />
        </details>
      )}
    </div>
  );
}

function Bars({ rows, max, hrefs, split }: { rows: { city: string; yoy: number }[]; max: number; hrefs: Record<string, string>; split: boolean }) {
  return (
      <ol style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: "2px" }}>
        {rows.map((r, i) => (
          <li key={r.city} tabIndex={0} data-tip={`${r.city}: ${pct(r.yoy)} year on year`} style={{ display: "grid", gridTemplateColumns: "minmax(96px, 38%) 1fr 56px", alignItems: "center", gap: "8px", minHeight: "24px", fontSize: "13px", ...(split && i === 5 ? { borderTop: "1px dashed var(--k-border-2E4663)", paddingTop: "6px", marginTop: "4px" } : {}) }}>
            {hrefs[r.city] ? <a href={hrefs[r.city]} style={{ color: "inherit", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{r.city}</a> : <span>{r.city}</span>}
            <span aria-hidden="true" style={{ position: "relative", height: "10px" }}>
              <span style={{ position: "absolute", left: "50%", top: "-3px", bottom: "-3px", width: "1px", background: "var(--k-border-2E4663)" }} />
              <span style={{ position: "absolute", top: 0, height: "10px", borderRadius: "3px", background: r.yoy >= 0 ? "#2FC4B5" : "var(--k-bg-F0825A)",
                left: r.yoy >= 0 ? "50%" : `${50 - (Math.abs(r.yoy) / max) * 50}%`, width: `${(Math.abs(r.yoy) / max) * 50}%` }} />
            </span>
            <span style={{ textAlign: "right", fontVariantNumeric: "tabular-nums", color: r.yoy >= 0 ? "var(--k-text-2FC4B5)" : "var(--k-text-F0825A)" }}>{pct(r.yoy)}</span>
          </li>
        ))}
      </ol>
  );
}

export default function IndiaIndexCards({ d }: { d: IndiaCardsData & { gujProjects?: string; gujAsOf?: string } }) {
  return (
    <>
    <section id="trends" style={{ padding: "48px 0 0" }}>
      <div className="b-w" style={{ display: "grid", gap: "20px", gridTemplateColumns: "minmax(0, 1fr)" }}>
        <div><span className="b-e">City price indices</span><h2 className="b-h" style={{ fontSize: "28px", margin: "4px 0 0" }}>City by city: who is rising, and how fast</h2></div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "20px" }}>
          <CompareCities series={d.series} base={d.base} />
        </div>
        <div className="b-c" data-card="rank">
          <div className="b-h" style={{ fontSize: "20px" }}>Fastest and slowest cities</div>
          <div style={{ display: "grid", gap: "24px", alignItems: "start", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 320px), 1fr))" }}>
            <RankBars title={`RBI house price index, ${d.rbiPeriod}`} note={`Year-on-year change, registered sales, ${d.rbiRank.length} cities. Latest quarter provisional. City indices are volatile: a few cities move more than 30% in a year, so check each one\u2019s momentum line below.`} rows={d.rbiRank} hrefs={d.hrefs} />
            <RankBars title={`NHB RESIDEX, ${d.nhbPeriod}`} note={`Year-on-year change, lender valuations (moving average), ${d.nhbRank.length} cities. A different index and date: never compared bar to bar with RBI.`} rows={d.nhbRank} hrefs={d.hrefs} />
          </div>
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "20px", alignItems: "stretch" }}>
        <div className="b-c" data-card="momentum" style={{ flex: "1.4 1 min(100%, 560px)", minWidth: 0 }}>
          <div className="b-h" style={{ fontSize: "20px" }}>City momentum, {d.sparkFrom} to {d.sparkTo}</div>
          <p className="b-src" style={{ margin: 0 }}>RBI index, one line per city, each on its own scale: the shape of the trend, not the level. The figure is the latest year-on-year change.</p>
          <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: "12px", gridTemplateColumns: "repeat(auto-fill, minmax(min(46%, 128px), 1fr))" }}>
            {d.spark.map((s) => (
              <li key={s.city} tabIndex={0} data-tip={`${s.city}: ${s.points} quarters, ${d.sparkFrom} to ${d.sparkTo}, latest year on year ${s.yoy == null ? "n/a" : pct(s.yoy)}`} style={{ border: "1px solid var(--k-border-22364F)", borderRadius: "12px", padding: "10px 12px", display: "grid", gap: "4px" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: "6px", fontSize: "13px", minWidth: 0 }}>
                  {d.hrefs[s.city] ? <a href={d.hrefs[s.city]} style={{ color: "inherit", fontWeight: 600, minWidth: 0, overflowWrap: "anywhere" }}>{s.city}</a> : <b>{s.city}</b>}
                  <span style={{ flexShrink: 0, fontVariantNumeric: "tabular-nums", color: (s.yoy ?? 0) >= 0 ? "var(--k-text-2FC4B5)" : "var(--k-text-F0825A)" }}>{s.yoy == null ? "–" : pct(s.yoy)}</span>
                </div>
                <svg viewBox="-2 -2 124 34" role="img" aria-label={`${s.city}: ${s.points} quarters, latest ${s.last}`} style={{ width: "100%", height: "34px" }}>
                  <path d={sparkPath(s.values, 120, 30)} fill="none" stroke="#2FC4B5" strokeWidth="2" vectorEffect="non-scaling-stroke" />
                </svg>
              </li>
            ))}
          </ul>
        </div>
          <div className="b-c" data-card="disagree" style={{ flex: "1 1 min(100%, 420px)", minWidth: 0 }}>
            <div className="b-h" style={{ fontSize: "20px" }}>Where the two indices disagree</div>
            <p className="b-src" style={{ margin: 0 }}>Year-on-year change at the same quarter end ({d.disagreeAsOf}): RBI registered sales against NHB lender valuations, {d.disagree.length} cities in both. Sorted by the size of the gap.</p>
            <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: "4px" }}>
              {d.disagree.map((r) => {
                const lo = d.dotMin, span = d.dotMax - d.dotMin || 1, x = (v: number) => `${((v - lo) / span) * 100}%`;
                return (
                  <li key={r.city} tabIndex={0} data-tip={`${r.city}: RBI ${pct(r.rbi)}, NHB ${pct(r.nhb)}, gap ${r.gap > 0 ? "+" : ""}${r.gap.toFixed(1)} points`} style={{ display: "grid", gridTemplateColumns: "minmax(90px, 34%) 1fr 64px", alignItems: "center", gap: "8px", minHeight: "24px", fontSize: "13px" }}>
                    <span>{r.city}</span>
                    <span aria-label={`RBI ${pct(r.rbi)}, NHB ${pct(r.nhb)}`} role="img" style={{ position: "relative", height: "12px" }}>
                      <span aria-hidden="true" style={{ position: "absolute", top: "5px", height: "2px", background: "var(--k-border-2E4663)", left: x(Math.min(r.rbi, r.nhb)), width: `${(Math.abs(r.nhb - r.rbi) / span) * 100}%` }} />
                      <span aria-hidden="true" style={{ position: "absolute", top: 0, width: "12px", height: "12px", marginLeft: "-6px", borderRadius: "50%", background: "var(--k-bg-2FC4B5)", left: x(r.rbi) }} />
                      <span aria-hidden="true" style={{ position: "absolute", top: 0, width: "12px", height: "12px", marginLeft: "-6px", borderRadius: "50%", background: "var(--k-bg-F0825A)", left: x(r.nhb) }} />
                    </span>
                    <span style={{ textAlign: "right", fontVariantNumeric: "tabular-nums" }}>{r.gap > 0 ? "+" : ""}{r.gap.toFixed(1)} pts</span>
                  </li>
                );
              })}
            </ul>
            <p className="b-src" style={{ margin: 0 }}><span style={{ color: "var(--k-text-2FC4B5)" }}>●</span> RBI <span style={{ color: "var(--k-text-F0825A)" }}>●</span> NHB · axis {pct(d.dotMin)} to {pct(d.dotMax)} · gap = NHB minus RBI, percentage points</p>
          </div>
        </div>
      </div>
    </section>
    <section id="context" style={{ padding: "48px 0 0" }}>
      <div className="b-w" style={{ display: "grid", gap: "20px", gridTemplateColumns: "minmax(0, 1fr)" }}>
        <div><span className="b-e">Market context</span><h2 className="b-h" style={{ fontSize: "28px", margin: "4px 0 0" }}>Inflation, borrowing, housing credit and registrations</h2></div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "20px" }}>
          <PricesVsInflation d={d.inflation} />
          <BorrowingCosts />
          <HousingCreditNational sponsor />
          <ReraNational gujaratProjects={d.gujProjects} gujaratAsOf={d.gujAsOf} />
        </div>
      </div>
    </section>
    </>
  );
}
