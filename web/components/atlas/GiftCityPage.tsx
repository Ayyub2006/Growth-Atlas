/* GIFT City page (Nash 2026-11-27: "it should be filled with data, charts, graphs and various blocks").
   Built from what is real and sourced:
   - GujRERA: the 21 projects placed in GIFT City (zone buckets, types, start and completion dates) via the zone APIs;
   - two source asking-rate lenses (Source A, Source B), dated and kept apart (lib/data/gift-market-2026-11.json);
   - nearby micro-markets for context, labelled OUTSIDE GIFT City.
   No zone polygons or points (no checked geometry), no blended "true" rate, source listings never counted as projects. */
import BorrowingCosts from "@/components/atlas/BorrowingCosts";
import GiftCityZones from "@/components/atlas/GiftCityZones";
import GujaratBuyerCosts from "@/components/atlas/GujaratBuyerCosts";
import HousingCreditNational from "@/components/atlas/HousingCreditNational";
import { getLocality, type ProjectBrief } from "@/lib/api";
import market from "@/lib/data/gift-market-2026-11.json";
import { dmy, inr } from "@/lib/format";

const ZONES = [
  { slug: "gift-city-dta", label: "DTA", color: "var(--k-text-2FC4B5)" },
  { slug: "gift-city-sez-ifsc", label: "SEZ-IFSC", color: "var(--k-text-9A9DFF)" },
  { slug: "gift-city-zone-not-stated", label: "Zone not stated", color: "var(--k-text-5B7389)" },
] as const;
const link = { color: "inherit", textDecoration: "underline", display: "inline-block", minHeight: "24px" } as const;
const card = { flex: "1 1 320px", minWidth: 0 } as const;
const H = ({ children }: { children: React.ReactNode }) => <h2 className="b-h" style={{ fontSize: "20px", fontWeight: 600, margin: 0 }}>{children}</h2>;

type Proj = ProjectBrief & { zone: string };

/** month index (0 = Jan 2025) for a period label like "Q3 2026" (mid-quarter) or "Sep 2026" */
function monthIdx(p: string): number {
  const q = p.match(/^Q([1-4]) (\d{4})$/);
  if (q) return (Number(q[2]) - 2025) * 12 + (Number(q[1]) - 1) * 3 + 1;
  const m = p.match(/^([A-Z][a-z]{2}) (\d{4})$/);
  const mi = m ? ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"].indexOf(m[1]) : 0;
  return m ? (Number(m[2]) - 2025) * 12 + mi : 0;
}

function TrendChart() {
  const series = [
    { name: market.magicbricks.label, color: "var(--k-text-FFC857)", pts: market.magicbricks.apartment },
    { name: market.squareyards.label, color: "var(--k-text-5EDCCB)", pts: market.squareyards.apartment },
  ];
  const all = series.flatMap((s) => s.pts.map((p) => p.psf));
  const lo = Math.floor(Math.min(...all) / 1000) * 1000 - 1000, hi = Math.ceil(Math.max(...all) / 1000) * 1000;
  const x0 = monthIdx("Oct 2025"), x1 = monthIdx("Oct 2026");
  const X = (p: string) => 40 + ((monthIdx(p) - x0) / (x1 - x0)) * 300, Y = (v: number) => 140 - ((v - lo) / (hi - lo)) * 120;
  const ticks = [lo, (lo + hi) / 2, hi];
  return (
    <svg viewBox="0 0 360 165" role="img" aria-label={`Apartment asking rates in GIFT City by portal: ${series.map((s) => `${s.name} ${s.pts.map((p) => `${p.period} ₹${inr(p.psf)}`).join(", ")}`).join("; ")}`} style={{ width: "100%", height: "auto", display: "block" }}>
      {ticks.map((t) => <g key={t}><line x1="40" x2="340" y1={Y(t)} y2={Y(t)} stroke="var(--k-stroke-1E3149)" /><text x="36" y={Y(t) + 4} textAnchor="end" fontSize="10" fill="var(--k-text-A9B8C8)">₹{inr(t)}</text></g>)}
      {["Oct 2025", "Apr 2026", "Oct 2026"].map((p) => <text key={p} x={X(p)} y="158" textAnchor="middle" fontSize="10" fill="var(--k-text-A9B8C8)">{p}</text>)}
      {series.map((s) => (
        <g key={s.name}>
          <polyline points={s.pts.map((p) => `${X(p.period)},${Y(p.psf)}`).join(" ")} fill="none" stroke={s.color} strokeWidth="2.5" />
          {s.pts.map((p) => <g key={p.period}><circle cx={X(p.period)} cy={Y(p.psf)} r="3.5" fill={s.color} /><circle cx={X(p.period)} cy={Y(p.psf)} r="10" fill="transparent" tabIndex={0} data-tip={`${s.name}, ${p.period}: ₹${inr(p.psf)} per sq ft asking`} /></g>)}
        </g>
      ))}
    </svg>
  );
}

function Bars({ rows, unit, max }: { rows: { label: string; v: number; color: string; note?: string }[]; unit: string; max?: number }) {
  const top = max ?? Math.max(...rows.map((r) => r.v), 1);
  return (
    <ul style={{ margin: 0, padding: 0, listStyle: "none", display: "grid", gap: "6px" }}>
      {rows.map((r) => (
        <li key={r.label} style={{ display: "grid", gridTemplateColumns: "minmax(90px, 34%) 1fr auto", gap: "8px", alignItems: "center", fontSize: "13px" }}>
          <span>{r.label}{r.note ? <span style={{ color: "var(--k-text-A9B8C8)" }}> · {r.note}</span> : null}</span>
          <span aria-hidden="true" style={{ height: "12px", borderRadius: "6px", background: "var(--k-bg-1A2B42)" }}><span style={{ display: "block", height: "12px", borderRadius: "6px", background: r.color, width: `${Math.max(2, (r.v / top) * 100)}%` }} /></span>
          <span style={{ fontVariantNumeric: "tabular-nums", fontWeight: 600 }}>{unit}{inr(r.v)}</span>
        </li>
      ))}
    </ul>
  );
}

export default async function GiftCityPage() {
  const zs = await Promise.all(ZONES.map((z) => getLocality(z.slug, "gift-city").catch(() => null)));
  // a failed zone call is "unavailable", never zero: register counts, charts and the table are withheld unless all 3 answered
  const complete = zs.every(Boolean);
  const projects: Proj[] = zs.flatMap((d, i) => (d?.new_projects ?? []).map((p) => ({ ...p, zone: ZONES[i].label })));
  const asOf = zs.map((d) => d?.rera_as_of).filter(Boolean).sort().pop() ?? null;
  const today = new Date().toISOString().slice(0, 10);
  const due = projects.filter((p) => p.completion_date && p.completion_date > today).length;
  const years = [...new Set(projects.map((p) => Number((p.completion_date ?? "").slice(0, 4))).filter(Boolean))].sort();
  const byYear = years.map((y) => ({ y, z: ZONES.map((z) => projects.filter((p) => p.zone === z.label && p.completion_date?.startsWith(String(y))).length) }));
  const maxY = Math.max(...byYear.map((r) => r.z.reduce((a, b) => a + b, 0)), 1);
  const types = Object.entries(projects.reduce<Record<string, number>>((a, p) => ({ ...a, [p.ptype ?? "Not stated"]: (a[p.ptype ?? "Not stated"] ?? 0) + 1 }), {})).sort((a, b) => b[1] - a[1]);
  const sy = market.squareyards, mb = market.magicbricks;
  const syNow = sy.apartment[sy.apartment.length - 1], mbNow = mb.apartment[mb.apartment.length - 1];
  const kpi = (v: string, l: string, sub: string) => (
    <div style={{ background: "var(--k-bg-15263D)", borderRadius: "14px", padding: "14px", display: "grid", gap: "2px" }}>
      <span className="b-h" style={{ fontSize: "26px", fontVariantNumeric: "tabular-nums" }}>{v}</span>
      <span style={{ fontSize: "13px", fontWeight: 600 }}>{l}</span>
      <span className="b-src" style={{ margin: 0 }}>{sub}</span>
    </div>
  );
  return (
    <div data-gift-page="" style={{ flex: "1 1 100%", minWidth: 0, maxWidth: "100%", boxSizing: "border-box", display: "grid", gridTemplateColumns: "minmax(0, 1fr)", gap: "20px" }}>
      <div data-gift-kpis="" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: "10px" }}>
        {complete ? kpi(inr(projects.length), "GujRERA projects", asOf ? `placed in GIFT City · ${dmy(asOf)}` : "placed in GIFT City") : kpi("–", "GujRERA projects", "register data temporarily unavailable")}
        {complete ? kpi(inr(due), "future declared completion dates", "a planned date, not delivery") : kpi("–", "future declared completion dates", "register data temporarily unavailable")}
        {kpi(`₹${inr(Math.min(mbNow.psf, syNow.psf))}–${inr(Math.max(mbNow.psf, syNow.psf))}`, "apartment asking ₹/sq ft: range of two source averages", `${mb.label} ${mbNow.period} · ${sy.label} ${syNow.period}`)}
        {kpi(`₹${inr(sy.rent2bhk.perMonth)}`, "2 BHK rent / month", `${sy.label} · ${sy.rent2bhk.period}`)}
      </div>
      <div id="zones-market" style={{ display: "flex", flexWrap: "wrap", gap: "20px", scrollMarginTop: "12px" }}>
        <GiftCityZones zones={zs.filter((z): z is NonNullable<typeof z> => !!z)} complete={complete} />
        <div className="b-c" data-gift-market="" style={card}>
          <H>Asking rates: two source lenses</H>
          <p className="b-src" style={{ margin: 0 }}>Apartment asking prices as each source publishes them for GIFT City, Gandhinagar. They differ, so both are shown, never averaged. Asking prices, not sale prices.</p>
          <TrendChart />
          <div style={{ display: "flex", flexWrap: "wrap", gap: "8px 16px", fontSize: "12px" }}>
            <span><span aria-hidden="true" style={{ display: "inline-block", width: "12px", height: "3px", background: "var(--k-bg-FFC857)", verticalAlign: "middle" }} /> {mb.label}: {mb.apartment.map((p) => `${p.period} ₹${inr(p.psf)}`).join(", ")}; {mbNow.period} band ₹{inr(mb.band.low)}–{inr(mb.band.high)}</span>
            <span><span aria-hidden="true" style={{ display: "inline-block", width: "12px", height: "3px", background: "var(--k-bg-5EDCCB)", verticalAlign: "middle" }} /> {sy.label}: {sy.apartment.map((p) => `${p.period} ₹${inr(p.psf)}`).join(", ")}</span>
          </div>
          <p className="b-src" style={{ margin: 0 }}>Sources: {mb.label} rate page and quarterly table, checked {dmy(mb.checked)}; {sy.label} rates, checked {dmy(sy.checked)}. Each source&apos;s own period and method.</p>
        </div>
      </div>
      <div style={{ display: "flex", flexWrap: "wrap", gap: "20px" }}>
        <div className="b-c" data-gift-segments="" style={card}>
          <H>Homes, offices and rent</H>
          <p className="b-src" style={{ margin: 0 }}>{sy.label}, {sy.office.period}: asking ₹ per sq ft by property type, and a typical 2 BHK rent.</p>
          <Bars unit="₹" rows={[{ label: "Apartment", v: syNow.psf, color: "var(--k-text-5EDCCB)" }, { label: "Office space", v: sy.office.psf, color: "var(--k-text-9A9DFF)" }]} />
          <p style={{ margin: 0, fontSize: "14px" }}>2 BHK rent: <b>₹{inr(sy.rent2bhk.perMonth)}</b> a month.</p>
        </div>
        <div className="b-c" data-gift-footprint="" style={card}>
          <H>Zone footprint: the original 886-acre plan</H>
          <p className="b-src" style={{ margin: 0 }}>Land, not projects: GIFT City&apos;s development area as GIFT City Co. states it. Separate from the GujRERA project counts above.</p>
          <div role="img" aria-label="GIFT City development area 886 acres: 261 acres notified SEZ, 625 acres the rest (DTA)" style={{ display: "flex", height: "28px", borderRadius: "8px", overflow: "hidden", fontSize: "12px", fontWeight: 700, color: "var(--k-text-0A1424)" }}>
            <span style={{ flex: 625, background: "var(--k-bg-2FC4B5)", display: "flex", alignItems: "center", justifyContent: "center" }}>DTA 625</span>
            <span style={{ flex: 261, background: "var(--k-bg-9A9DFF)", display: "flex", alignItems: "center", justifyContent: "center" }}>SEZ 261</span>
          </div>
          <p style={{ margin: 0, fontSize: "14px" }}><b>886 acres</b> in all: <b>625 acres</b> domestic tariff area and <b>261 acres</b> notified SEZ.</p>
          <p className="b-src" style={{ margin: 0 }}>Sources: <a href="https://api.giftgujarat.in/public/tool-guiedes-for-setting/DoingBusinessInGIFTCity.pdf" rel="noopener noreferrer" style={link}>GIFT City Co., Doing Business in GIFT City (PDF), §1.1</a>; <a href="https://www.giftgujarat.in/gift-sez" rel="noopener noreferrer" style={link}>GIFT SEZ page</a> (886/261). Later added parcels (about 3,300 acres) are a separate expansion, not part of this split. Live occupancy: <a href="https://www.giftgujarat.in/occupancy-dashboard" rel="noopener noreferrer" style={link}>GIFT City occupancy dashboard</a>.</p>
        </div>
        <div className="b-c" data-gift-nearby="" style={card}>
          <H>GIFT City against nearby areas</H>
          <p className="b-src" style={{ margin: 0 }}>Apartment asking ₹ per sq ft, {sy.label} {syNow.period}. The nearby areas are <b>outside GIFT City</b>; shown for context only.</p>
          <Bars unit="₹" rows={[{ label: "GIFT City", v: syNow.psf, color: "var(--k-text-FFC857)" }, ...sy.nearby.map((n) => ({ label: n.name, v: n.psf, color: "var(--k-text-5B7389)", note: "outside" }))]} />
        </div>
      </div>
      {complete ? (<>
      <div id="projects" style={{ display: "flex", flexWrap: "wrap", gap: "20px", scrollMarginTop: "12px" }}>
        <div className="b-c" data-gift-timeline="" style={card}>
          <H>Declared completion schedule</H>
          <p className="b-src" style={{ margin: 0 }}>GujRERA projects by declared completion year, coloured by GIFT zone bucket. A declared date is a plan, not delivery.</p>
          <div role="img" aria-label={`Projects by completion year: ${byYear.map((r) => `${r.y}: ${r.z.reduce((a, b) => a + b, 0)}`).join(", ")}`} style={{ display: "flex", alignItems: "flex-end", gap: "3px", height: "150px", paddingTop: "8px", minWidth: 0 }}>
            {byYear.map((r) => (
              <div key={r.y} style={{ flex: "1 1 0", minWidth: 0, display: "flex", flexDirection: "column", alignItems: "center", gap: "4px", height: "100%", justifyContent: "flex-end" }}>
                <span style={{ fontSize: "11px", fontVariantNumeric: "tabular-nums" }}>{r.z.reduce((a, b) => a + b, 0)}</span>
                <div style={{ width: "100%", display: "flex", flexDirection: "column-reverse", height: `${(r.z.reduce((a, b) => a + b, 0) / maxY) * 100}%`, opacity: String(r.y) < today.slice(0, 4) ? 0.55 : 1 }}>
                  {r.z.map((n, i) => n ? <span key={i} style={{ flex: n, background: ZONES[i].color, minHeight: "3px" }} /> : null)}
                </div>
                <span style={{ fontSize: "11px", color: "var(--k-text-A9B8C8)" }} aria-hidden="true">&apos;{String(r.y).slice(2)}</span>
              </div>
            ))}
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "6px 14px", fontSize: "12px" }}>{ZONES.map((z) => <span key={z.slug}><span aria-hidden="true" style={{ display: "inline-block", width: "10px", height: "10px", borderRadius: "2px", background: z.color, verticalAlign: "middle" }} /> {z.label}</span>)}<span>Faded: past years</span></div>
        </div>
        <div className="b-c" data-gift-types="" style={card}>
          <H>What is being built</H>
          <p className="b-src" style={{ margin: 0 }}>GujRERA project type, all {inr(projects.length)} GIFT City projects.</p>
          <Bars unit="" max={projects.length} rows={types.map(([t, n], i) => ({ label: t.replace("Residential/Group Housing", "Residential"), v: n, color: ["#9A9DFF", "#2FC4B5", "#FFC857", "#5B7389"][i % 4] }))} />
        </div>
      </div>
      <div className="b-c" data-gift-projects="">
        <H>All {inr(projects.length)} GIFT City projects</H>
        <p className="b-src" style={{ margin: 0 }}>From the GujRERA register{asOf ? `, as of ${dmy(asOf)}` : ""}. Zone as placed from the register address, or from a cited GIFT City source where the address names no zone.</p>
        <ul className="gift-proj-cards" style={{ margin: 0, padding: 0, listStyle: "none", display: "grid", gap: "8px" }}>
          {[...projects].sort((a, b) => (a.completion_date ?? "").localeCompare(b.completion_date ?? "")).map((p) => (
            <li key={p.entity_id} style={{ border: "1px solid var(--k-border-22364F)", borderRadius: "12px", padding: "10px 12px", display: "grid", gap: "2px" }}>
              <a href={`/projects/${p.entity_id}`} style={{ ...link, fontWeight: 700 }}>{p.name}</a>
              <span style={{ fontSize: "13px" }}>{p.zone} · {(p.ptype ?? "–").replace("Residential/Group Housing", "Residential")}</span>
              <span className="b-src" style={{ margin: 0 }}>Started {p.start_date ? dmy(p.start_date) : "–"} · declared completion {p.completion_date ? dmy(p.completion_date) : "–"}{p.completion_date && p.completion_date > today ? "" : " (past)"}</span>
            </li>
          ))}
        </ul>
        <div className="gift-proj-table" style={{ overflowX: "auto" }} tabIndex={0} role="region" aria-label="GIFT City projects table">
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "13px", minWidth: "560px" }}>
            <thead><tr>{["Project", "Zone", "Type", "Started", "Completion (declared)"].map((h) => <th key={h} style={{ textAlign: "left", padding: "6px 8px 6px 0", color: "var(--k-text-A9B8C8)" }}>{h}</th>)}</tr></thead>
            <tbody>
              {[...projects].sort((a, b) => (a.completion_date ?? "").localeCompare(b.completion_date ?? "")).map((p) => (
                <tr key={p.entity_id}>
                  <td style={{ padding: "6px 8px 6px 0", borderTop: "1px solid var(--k-border-1A2B42)" }}><a href={`/projects/${p.entity_id}`} style={link}>{p.name}</a></td>
                  <td style={{ padding: "6px 8px 6px 0", borderTop: "1px solid var(--k-border-1A2B42)" }}>{p.zone}</td>
                  <td style={{ padding: "6px 8px 6px 0", borderTop: "1px solid var(--k-border-1A2B42)" }}>{(p.ptype ?? "–").replace("Residential/Group Housing", "Residential")}</td>
                  <td style={{ padding: "6px 8px 6px 0", borderTop: "1px solid var(--k-border-1A2B42)", whiteSpace: "nowrap" }}>{p.start_date ? dmy(p.start_date) : "–"}</td>
                  <td style={{ padding: "6px 0", borderTop: "1px solid var(--k-border-1A2B42)", whiteSpace: "nowrap" }}>{p.completion_date ? dmy(p.completion_date) : "–"}{p.completion_date && p.completion_date > today ? "" : " · past"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      </>) : (
        <p className="b-c" data-gift-unavailable="" style={{ margin: 0 }}>GujRERA project details for GIFT City are temporarily unavailable ({zs.filter(Boolean).length} of 3 zone sources answered), so no partial count or table is shown. The market and context blocks above and below are unaffected.</p>
      )}
      <div data-gift-context-head="" id="context" style={{ scrollMarginTop: "12px" }}>
        <h2 className="b-h" style={{ fontSize: "24px", fontWeight: 600, margin: 0 }}>India and Gujarat context for a GIFT City buyer</h2>
        <p className="b-src" style={{ margin: "4px 0 0" }}>National borrowing and credit figures and Gujarat&apos;s registration costs. These are NOT GIFT City prices; each card names its own source and date.</p>
      </div>
      <div style={{ display: "flex", flexWrap: "wrap", gap: "20px" }} data-gift-context="">
        <BorrowingCosts />
        <HousingCreditNational />
        <GujaratBuyerCosts />
      </div>
    </div>
  );
}
