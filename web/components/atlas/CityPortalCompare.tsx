import Link from "next/link";
import { GUJ_PATH, type sourceCompare } from "@/lib/gujarat-dataset";
import { dmy, inr, rupeeShort } from "@/lib/format";

/** "Compare source asking prices": one row per source for the SAME date, segment and transaction (residential flats for sale). Shows only when at least two
    sources have a published row for the city. Records, not sale prices or unique homes; sources are not matched or averaged; a small sample is shown with a cue. */
export default function CityPortalCompare({ city, data: c }: { city: string; data: NonNullable<ReturnType<typeof sourceCompare>> }) {
  return (
    <section id="portal-compare" style={{ padding: "0 0 40px" }} aria-labelledby="portal-compare-h" data-portal-compare="">
      <div className="b-w">
        <div className="b-c" style={{ display: "grid", gap: "10px" }}>
          <h2 id="portal-compare-h" className="b-h" style={{ fontSize: "22px", fontWeight: 600, margin: 0 }}>Compare source asking prices in {city}</h2>
          <p data-median-span="" style={{ margin: 0, fontSize: "16px", fontWeight: 600 }}>Source medians span {rupeeShort(c.span.lo)}–{rupeeShort(c.span.hi)} across {c.span.sources} sources</p>
          <p className="b-src" style={{ margin: 0 }}>Residential flats for sale, captured {dmy(c.asOf)}, one row per source.</p>
          <p className="b-src only-narrow" data-swipe-note="" style={{ margin: 0 }}>Swipe sideways for the asking-price spread →</p>
          <div style={{ overflowX: "auto", maxWidth: "100%" }} tabIndex={0} role="region" aria-label={`${city} source asking prices, table`}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "14px", minWidth: "420px" }}>
              <thead><tr>{["Source", "Records", "Median asking", "10th–90th percentile"].map((h) => <th key={h} scope="col" style={{ textAlign: "left", padding: "6px 10px 6px 0", color: "var(--k-text-A9B8C8)" }}>{h}</th>)}</tr></thead>
              <tbody>{c.rows.map((r) => (
                <tr key={r.source} data-portal-row={r.source}>
                  <th scope="row" style={{ textAlign: "left", padding: "8px 10px 8px 0", borderTop: "1px solid var(--k-border-1A2B42)" }}>{r.source}</th>
                  <td style={{ padding: "8px 10px 8px 0", borderTop: "1px solid var(--k-border-1A2B42)" }}>{inr(r.n)}{r.few ? <span className="b-src"> · few listings</span> : null}</td>
                  <td style={{ padding: "8px 10px 8px 0", borderTop: "1px solid var(--k-border-1A2B42)", fontWeight: 600 }}>{rupeeShort(r.median)}</td>
                  <td style={{ padding: "8px 0", borderTop: "1px solid var(--k-border-1A2B42)" }}>{rupeeShort(r.p10)} – {rupeeShort(r.p90)}</td>
                </tr>))}</tbody>
            </table>
          </div>
          <p className="b-src" data-compare-caveat="" style={{ margin: 0 }}>Asking records, not sale prices or unique homes. The span is of the sources&apos; own medians, not a valuation and not an average: each source lists a different mix and sample.</p>
          <p className="b-src" style={{ margin: 0 }}>Every source and capture date is in <Link href={GUJ_PATH}>the Gujarat source asking-price dataset</Link>; these figures are separate from this page&apos;s locality ranges.</p>
        </div>
      </div>
    </section>
  );
}
