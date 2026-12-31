/* Card 10: NATIONAL bank housing credit, one dated RBI table. No state/city split and no link to prices: this is lending
   stock, not demand or value. The Sep 2026 workbook is behind a captcha, so this is the July 2026 figure, labelled as such. */
import d from "@/lib/data/rbi-housing-credit.json";
import { dmy, inr, lakhCrore } from "@/lib/format";
import { ads } from "@/lib/boards/common";

const A = ads("India");

export default function HousingCreditNational({ sponsor = false }: { sponsor?: boolean }) {
  return (
    <div className="b-c" data-card="housing-credit" style={{ flex: "1 1 min(100%, 320px)", minWidth: 0 }}>
      <div className="b-h" style={{ fontSize: "20px" }}>Bank housing loans outstanding, India</div>
      <div data-metric="" style={{ display: "flex", flexWrap: "wrap", alignItems: "baseline", gap: "4px 12px" }}>
        <span style={{ whiteSpace: "nowrap" }}><span className="b-h" style={{ fontSize: "28px" }}>₹{lakhCrore(d.outstanding)}</span> <span style={{ fontSize: "15px", fontWeight: 600 }}>lakh crore</span></span>
        <span style={{ whiteSpace: "nowrap", fontSize: "14px", fontWeight: 600 }}>+{d.yoyReported}% year on year</span>
      </div>
      <p style={{ margin: 0, fontSize: "13px" }}>As of {dmy(d.asOf)}, compared with {dmy(d.prevDate)} (growth as RBI reports it).</p>
      <details style={{ fontSize: "13px" }}>
        <summary style={{ cursor: "pointer", minHeight: "24px" }}>Exact figures</summary>
        ₹{inr(d.outstanding)} crore on {dmy(d.asOf)}; ₹{inr(d.prev)} crore on {dmy(d.prevDate)} (₹{lakhCrore(d.prev)} lakh crore).
      </details>
      <p className="b-src" style={{ margin: 0 }}>Provisional. Select banks covering about 95% of non-food bank credit. All of India only: not split by state or city, and not a measure of prices. Source: <a href={d.url} rel="noopener noreferrer" style={{ color: "inherit", textDecoration: "underline", display: "inline-block", minHeight: "24px" }}>RBI Bulletin, table 15</a> (dated {dmy(d.published)}).</p>
      {sponsor && <aside className="b-ad" aria-label="Advertisement" data-ad="housing-credit-card" style={{ alignSelf: "stretch", flex: "1 1 auto", minHeight: "160px", border: "1px dashed var(--k-border-3A5270)", borderRadius: "16px", background: "var(--k-bg-0E1A2C)", padding: "16px" }}><span className="b-adl" style={{ alignSelf: "center" }}>{A.label}</span><b style={{ color: "var(--k-text-EAF0F6)" }}>{A.A2.t}</b><span>{A.A2.b}</span></aside>}
    </div>
  );
}
