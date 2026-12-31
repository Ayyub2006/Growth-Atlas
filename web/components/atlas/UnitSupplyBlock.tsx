/* Unit supply + planning documents, rendered inside a reference board (its b-* classes and palette).
   Server-only, no client JS: every chart has a <details> table so the numbers read without the picture. */
import type { PlanningNotice } from "@/lib/api";
import { noticeTitle, type UnitSupplyView } from "@/lib/boards/supply";
import { dmy, inr } from "@/lib/format";

const th = { textAlign: "left" as const, fontWeight: 600, color: "var(--k-text-A9B8C8)", padding: "6px 8px 6px 0", borderBottom: "1px solid var(--k-border-22364F)" };
const td = { padding: "6px 8px 6px 0", borderBottom: "1px solid var(--k-border-1A2B42)" };
const num = { ...td, textAlign: "right" as const, fontVariantNumeric: "tabular-nums" as const };

function TableToggle({ children, label }: { children: React.ReactNode; label: string }) {
  return (
    <details>
      <summary className="b-tb" style={{ display: "inline-flex", alignItems: "center", listStyle: "none" }}>Table</summary>
      <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "13px", marginTop: "10px" }} aria-label={label}>{children}</table>
    </details>
  );
}

export default function UnitSupplyBlock({ v, scopeNote, notices }: { v: UnitSupplyView | null; scopeNote?: string; notices?: PlanningNotice[] }) {
  if (!v && !notices?.length) return null;
  return (
    <section id="units" style={{ padding: "48px 0 0" }} aria-labelledby="units-h">
      <div className="b-w" style={{ display: "flex", flexDirection: "column", gap: "20px" }}>
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-end", justifyContent: "space-between", gap: "10px" }}>
          <div>
            <span className="b-e" style={{ color: "var(--k-text-5EDCCB)" }}>Supply · GujRERA filings</span>
            <h2 id="units-h" className="b-h" style={{ fontSize: "34px", fontWeight: 700, marginTop: "6px" }}>What units are registered in {v?.where ?? "this area"}?</h2>
          </div>
          {v?.badge ? <span style={{ fontSize: "12px", fontWeight: 700, color: "var(--k-text-0A1424)", background: "var(--k-bg-FFC857)", borderRadius: "8px", padding: "5px 9px" }}>{v.badge}</span> : null}
        </div>
        {scopeNote ? <p className="b-src" style={{ fontSize: "13px", color: "var(--k-text-C9D4E0)" }}>{scopeNote}</p> : null}
        <div className="b-g">
          {v ? (
            <div className="b-c" style={{ gridColumn: "1/-1" }}>
              <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: "12px", alignItems: "baseline" }}>
                <div className="b-h" style={{ fontSize: "20px", fontWeight: 600 }}>Units declared in registered projects, by type</div>
                <div><b className="b-h" style={{ fontSize: "30px", color: "var(--k-text-FFC857)" }}>{inr(v.total)}</b> <span style={{ fontSize: "13px", color: "var(--k-text-A9B8C8)" }}>units declared</span></div>
              </div>
              <div role="img" aria-label={`Units by type: ${v.segments.map((s) => `${s.label} ${inr(s.units)}`).join(", ")}`}
                style={{ display: "flex", height: "28px", borderRadius: "8px", overflow: "hidden", gap: "2px", background: "var(--k-bg-0E1A2C)" }}>
                {v.segments.map((s) => <span key={s.label} data-tip={`${s.label}: ${inr(s.units)} units (${s.pct < 1 ? "<1" : Math.round(s.pct)}%) in ${inr(s.projects)} projects`} style={{ flex: `0 0 ${s.pct}%`, background: s.color, minWidth: s.units ? "3px" : 0 }} />)}
              </div>
              <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: "8px 24px", gridTemplateColumns: "repeat(auto-fit,minmax(min(100%,230px),1fr))" }}>
                {v.segments.map((s) => (
                  <li key={s.label} className="b-r" style={{ fontWeight: 500 }}>
                    <span aria-hidden="true" style={{ width: "12px", height: "12px", borderRadius: "3px", background: s.color, flex: "none" }} />
                    <span style={{ flex: 1 }}>{s.label}</span>
                    <b style={{ fontVariantNumeric: "tabular-nums" }}>{inr(s.units)}</b>
                    <span style={{ color: "var(--k-text-A9B8C8)", width: "40px", textAlign: "right" }}>{s.pct < 1 ? "<1" : Math.round(s.pct)}%</span>
                  </li>
                ))}
              </ul>
              <TableToggle label="Units declared by type">
                <thead><tr><th style={th}>Type</th><th style={{ ...th, textAlign: "right" }}>Units</th><th style={{ ...th, textAlign: "right" }}>Projects with this type</th></tr></thead>
                <tbody>{v.segments.map((s) => <tr key={s.label}><td style={td}>{s.label}</td><td style={num}>{inr(s.units)}</td><td style={num}>{inr(s.projects)}</td></tr>)}</tbody>
              </TableToggle>
              <p className="b-src">GujRERA project filings, {v.date}. {v.coverage} Units as declared by developers: not a count of homes sold or finished. A project with two types appears in both.</p>
            </div>
          ) : null}
          {v && (v.due.length || v.booking) ? (
            <div style={{ gridColumn: "1/-1", display: "flex", flexWrap: "wrap", gap: "20px", minWidth: 0 }}>
          {v.due.length ? (
            <div className="b-c" style={{ flex: "2 1 420px" }}>
              <div className="b-h" style={{ fontSize: "20px", fontWeight: 600 }}>When are these units due?</div>
              <div role="img" aria-label={`Units by declared completion year: ${v.due.map((d) => `${d.year} ${inr(d.units)}`).join(", ")}`}
                style={{ display: "flex", alignItems: "flex-end", gap: "6px", height: "168px", paddingTop: "18px", boxSizing: "border-box", borderBottom: "1px solid var(--k-border-2E4663)" }}>
                {v.due.map((d) => (
                  <span key={d.year} data-tip={`${d.year}: ${inr(d.units)} units in ${inr(d.projects)} projects, declared to complete (a plan, not delivery)`}
                    style={{ position: "relative", flex: 1, minWidth: "8px", height: `${d.h}%`, background: "var(--k-bg-2FC4B5)", borderRadius: "5px 5px 0 0" }}>
                    <em aria-hidden="true" style={{ position: "absolute", top: "-16px", left: "50%", transform: "translateX(-50%)", fontSize: "11px", fontStyle: "normal", fontWeight: 600, whiteSpace: "nowrap", color: "var(--k-text-EAF0F6)" }}>{d.units >= 1000 ? `${(d.units / 1000).toFixed(1)}k` : d.units}</em>
                  </span>
                ))}
              </div>
              <div style={{ display: "flex", gap: "6px", fontSize: "11px", color: "var(--k-text-A9B8C8)" }}>
                {v.due.map((d, i) => <span key={d.year} style={{ flex: 1, minWidth: "8px", textAlign: "center" }}>{i % 2 === 0 || v.due.length <= 8 ? `’${String(d.year).slice(2)}` : ""}</span>)}
              </div>
              <TableToggle label="Units by declared completion year">
                <thead><tr><th style={th}>Declared year</th><th style={{ ...th, textAlign: "right" }}>Units</th><th style={{ ...th, textAlign: "right" }}>Projects</th></tr></thead>
                <tbody>{v.due.map((d) => <tr key={d.year}><td style={td}>{d.year}</td><td style={num}>{inr(d.units)}</td><td style={num}>{inr(d.projects)}</td></tr>)}</tbody>
              </TableToggle>
              <p className="b-src">{v.dueNote} {v.dueEarlier ?? ""}</p>
            </div>
          ) : null}
          {v.booking ? (
            <div className="b-c" style={{ flex: "1 1 260px", background: "var(--k-bg-15263D)" }}>
              <span className="b-e" style={{ color: "var(--k-text-A9B8C8)" }}>Booked, as reported</span>
              <b className="b-h" style={{ fontSize: "44px", color: v.booking.value ? "var(--k-text-F6A183)" : "var(--k-text-A9B8C8)" }}>{v.booking.value ?? "No share"}</b>
              <p data-booking-scope="" style={{ margin: 0, fontSize: "13px", fontWeight: 600, color: "var(--k-text-EAF0F6)" }}>{v.booking.scope}</p>
              <p style={{ margin: 0, fontSize: "14px", lineHeight: 1.45, color: "var(--k-text-C9D4E0)" }}>{v.booking.note}</p>
              <p className="b-src" style={{ marginTop: "auto" }}>Booked counts as developers report them to GujRERA, {v.date}.</p>
            </div>
          ) : null}
            </div>
          ) : null}
          {notices?.length ? (
            <div className="b-c" style={{ gridColumn: "1/-1" }}>
              <div className="b-h" style={{ fontSize: "20px", fontWeight: 600 }}>Planning documents · AUDA</div>
              <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column" }}>
                {notices.map((n) => (
                  <li key={n.url} className="b-r" style={{ minHeight: "48px", flexWrap: "wrap", borderBottom: "1px solid var(--k-border-1A2B42)", fontWeight: 500 }}>
                    <a href={n.url} rel="noopener noreferrer nofollow" target="_blank" style={{ flex: "1 1 240px", padding: "12px 0", wordBreak: "break-word" }}>{noticeTitle(n.file_name)}</a>
                    {n.scheme ? <span style={{ fontSize: "12px", color: "var(--k-text-0A1424)", background: "var(--k-bg-C8F7EC)", borderRadius: "6px", padding: "3px 8px" }}>TP scheme {n.scheme}</span> : null}
                    <span style={{ fontSize: "12px", color: "var(--k-text-A9B8C8)" }}>PDF</span>
                  </li>
                ))}
              </ul>
              <p className="b-src">Documents as published on auda.org.in, seen {dmy(notices[0].observed_at)}. Atlas links to them and does not summarise them or tie them to an area.</p>
            </div>
          ) : null}
        </div>
      </div>
    </section>
  );
}
