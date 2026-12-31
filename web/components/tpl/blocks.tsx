/** Server-rendered blocks of Nash's reference templates (Main.dc.html, Area.dc.html), values from the live API only. */
import Link from "next/link";
import type { ReactNode } from "react";
import type { Span } from "@/lib/tpl";

export function TableToggle({ children, dark }: { children: ReactNode; dark?: boolean }) {
  return (
    <details className={dark ? "tt dk" : "tt"}>
      <summary className="tb">Table</summary>
      {children}
    </details>
  );
}

export function Bd({ full, typ, buy }: { full: Span; typ?: Span | null; buy: boolean }) {
  return (
    <span className="bd" aria-hidden="true">
      <i style={{ left: full.left, width: full.width, background: buy ? "#8CCFCB" : "#F1B9A2" }} />
      {typ ? <b style={{ left: typ.left, width: typ.width, background: buy ? "#0F8B8D" : "#C4552D" }} /> : null}
    </span>
  );
}

// District tile map: the mockup's 8-column grid positions; Vav-Tharad (split from Banaskantha in 2025) sits beside it.
const TILE: Record<string, [string, number, number]> = {
  "Vav-Tharad": ["VT", 1, 4], Banaskantha: ["BK", 1, 5], Kutch: ["KA", 2, 2], Patan: ["PA", 2, 4], Mehsana: ["ME", 2, 5],
  Sabarkantha: ["SK", 2, 6], Aravalli: ["AR", 2, 7], Morbi: ["MB", 3, 3], Surendranagar: ["SN", 3, 4], Ahmedabad: ["AH", 3, 5],
  Gandhinagar: ["GN", 3, 6], Mahisagar: ["MS", 3, 7], Dahod: ["DH", 3, 8], "Devbhumi Dwarka": ["DD", 4, 1], Jamnagar: ["JM", 4, 2],
  Rajkot: ["RJ", 4, 3], Botad: ["BT", 4, 4], Anand: ["AN", 4, 5], Kheda: ["KH", 4, 6], Panchmahal: ["PM", 4, 7],
  "Chhota Udaipur": ["CU", 4, 8], Porbandar: ["PB", 5, 2], Junagadh: ["JU", 5, 3], Amreli: ["AM", 5, 4], Bhavnagar: ["BV", 5, 5],
  Bharuch: ["BR", 5, 6], Vadodara: ["VD", 5, 7], Narmada: ["NR", 5, 8], "Gir Somnath": ["GS", 6, 3], Surat: ["SU", 6, 6],
  Tapi: ["TP", 6, 7], Navsari: ["NV", 7, 6], Dang: ["DG", 7, 7], Valsad: ["VL", 8, 6],
};
export const TILE_BIN = ["#1F4257", "#2B6777", "#2F9A96", "#63CDBE", "#C8F7EC"];

export function DistrictTiles({ all, counts, hrefOf }: { all: string[]; counts: Map<string, number>; hrefOf: (d: string) => string }) {
  const ranked = [...counts.entries()].sort((a, b) => b[1] - a[1]).map(([d]) => d);
  const bin = (d: string) => 4 - Math.min(4, Math.floor((ranked.indexOf(d) / Math.max(1, ranked.length)) * 5));
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(8,minmax(0,1fr))", gap: 5 }}>
      {all.filter((d) => TILE[d]).map((d) => {
        const [code, r, c] = TILE[d];
        const n = counts.get(d);
        const b = n != null ? bin(d) : -1;
        const style = b < 0
          ? { gridArea: `${r}/${c}`, background: "transparent", color: "#B5C2D0", border: "1.5px dashed #5B7389" }
          : { gridArea: `${r}/${c}`, background: TILE_BIN[b], color: b < 2 ? "#fff" : "#0E1B2C", ...(ranked[0] === d ? { outline: "2px solid #FFC857" } : {}) };
        return <Link key={d} className="t" href={hrefOf(d)} title={n != null ? `${d}: ${n.toLocaleString("en-IN")} registered projects` : `${d}: no records in the export`} style={style}>{code}</Link>;
      })}
    </div>
  );
}

// The three skylines of the mockup's city tiles, in order (teal, coral with sun, indigo domes).
const SKY = [
  { bg: "#0B6E70", svg: <><path d="M0 90V60h30V40h18v20h20V28h26v32h16V46h30v14h22V20h14v40h24V38h34v22h18V50h28v40z" fill="#5EDCCB" /><path d="M0 90v-8q75-14 150 0t150 0v8z" fill="#C8F7EC" /></> },
  { bg: "#B4471F", svg: <><circle cx="232" cy="34" r="20" fill="#FFC857" /><path d="M0 90V54h22V34h30v20h14V44h40v10h20V24h20v30h30V40h26v14h40V30h22v24h36v36z" fill="#F6A183" /></> },
  { bg: "#4347B8", svg: <path d="M0 90V58h40V44h20v14h30V36q10-22 20 0v22h30V18q10-16 20 0v40h30V36q10-22 20 0v22h30V44h20v14h40v32z" fill="#A9ACFF" /> },
];

export function CityTile({ v, name, href, cue, buy, src }: { v: number; name: string; href: string; cue: ReactNode; buy: boolean; src: string }) {
  const s = SKY[v % SKY.length];
  return (
    <Link href={href} style={{ textDecoration: "none", color: "#0E1B2C", background: "#fff", border: "1px solid #DCE3EA", borderRadius: 18, overflow: "hidden", display: "flex", flexDirection: "column" }}>
      <div style={{ background: s.bg, height: 130, display: "flex", alignItems: "flex-end" }}>
        <svg viewBox="0 0 300 90" preserveAspectRatio="none" style={{ width: "100%", height: 90, display: "block" }} aria-hidden="true">{s.svg}</svg>
      </div>
      <div style={{ padding: 18, display: "flex", flexDirection: "column", gap: 6 }}>
        <h3 className="h" style={{ fontSize: 22, fontWeight: 700 }}>{name}</h3>
        <div style={{ fontSize: 14, color: buy ? "#0B6E70" : "#B4471F", fontWeight: 600 }}>{cue}</div>
        <p className="src">{src}</p>
      </div>
    </Link>
  );
}

export function MoreTile({ href, line, cta }: { href: string; line: string; cta: string }) {
  return (
    <Link href={href} style={{ textDecoration: "none", color: "#0E1B2C", background: "#FFC857", borderRadius: 18, padding: 22, display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 20, minHeight: 200 }}>
      <span className="e">More cities</span>
      <span className="h" style={{ fontSize: 26, fontWeight: 700, lineHeight: 1.1 }}>{line}</span>
      <span style={{ fontWeight: 700, fontSize: 14 }}>{cta} →</span>
    </Link>
  );
}

export function Donut({ parts, center, sub, label }: { parts: { label: string; n: number; color: string }[]; center: string; sub: string; label: string }) {
  const total = parts.reduce((a, p) => a + p.n, 0) || 1;
  let acc = 0;
  const stops = parts.map((p) => { const a = acc; acc += (p.n / total) * 100; return `${p.color} ${a.toFixed(2)}% ${acc.toFixed(2)}%`; }).join(",");
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 20, flexWrap: "wrap" }}>
      <div role="img" aria-label={label} style={{ width: 150, height: 150, borderRadius: "50%", background: `conic-gradient(${stops})`, display: "flex", alignItems: "center", justifyContent: "center" }}>
        <div style={{ width: 86, height: 86, borderRadius: "50%", background: "#fff", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center" }}>
          <span className="h" style={{ fontSize: 20, fontWeight: 700 }}>{center}</span><span style={{ fontSize: 11, color: "#55606E" }}>{sub}</span>
        </div>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 8, fontSize: 14 }}>
        {parts.map((p) => <span key={p.label} style={{ display: "flex", alignItems: "center", gap: 8 }}><span style={{ width: 12, height: 12, borderRadius: 3, background: p.color }} />{p.label} {Math.round((p.n / total) * 100)}%</span>)}
      </div>
    </div>
  );
}

export function Cols({ cols, label, color, hiColor, gap = 10 }: { cols: { label: string; n: number; hi?: boolean }[]; label: string; color: string; hiColor?: string; gap?: number }) {
  const max = Math.max(1, ...cols.map((c) => c.n));
  return (
    <>
      <div role="img" aria-label={label} style={{ display: "flex", alignItems: "flex-end", gap, height: 150, borderBottom: "2px solid #DCE3EA" }}>
        {cols.map((c) => <span key={c.label} title={`${c.label}: ${c.n.toLocaleString("en-IN")}`} style={{ flex: 1, height: `${Math.max(2, (c.n / max) * 100)}%`, background: c.hi === false && hiColor ? hiColor : color, borderRadius: "6px 6px 0 0" }} />)}
      </div>
      <div style={{ display: "flex", gap, fontSize: 12, fontWeight: 600, textAlign: "center" }}>{cols.map((c) => <span key={c.label} style={{ flex: 1 }}>{c.label}</span>)}</div>
    </>
  );
}

export function RankBars({ items }: { items: { name: string; href: string; n: number }[] }) {
  const max = Math.max(1, ...items.map((i) => i.n));
  return (
    <ol style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 10, fontSize: 14, fontWeight: 600 }}>
      {items.map((it, i) => (
        <li key={it.name} style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <span style={{ width: 18, color: "#55606E" }}>{i + 1}</span><Link href={it.href} style={{ width: 96 }}>{it.name}</Link>
          <span style={{ flex: it.n / max, height: 14, borderRadius: 7, background: "#F2A93B" }} /><span style={{ flex: 1 - it.n / max }} /><span>{it.n.toLocaleString("en-IN")}</span>
        </li>
      ))}
    </ol>
  );
}

export function HowToRead() {
  return (
    <section id="read" aria-labelledby="read-h" style={{ padding: "56px 0" }}>
      <div className="w" style={{ display: "flex", flexWrap: "wrap", gap: 32, alignItems: "center" }}>
        <div style={{ flex: "1 1 340px", minWidth: 0 }}><span className="e" style={{ color: "#0B6E70" }}>How to read a range</span><h2 id="read-h" className="h" style={{ fontSize: 34, fontWeight: 700, marginTop: 6, lineHeight: 1.1 }}>Always a range. Never one invented price.</h2></div>
        <div className="c" style={{ flex: "1.4 1 460px", minWidth: 0, gap: 18 }}>
          <div style={{ position: "relative", height: 64 }} role="img" aria-label="Diagram of a price range: thin line for the full range, thick bar for the middle 80 percent">
            <span style={{ position: "absolute", left: "4%", width: "92%", top: 40, height: 2, background: "#8CCFCB" }} />
            <span style={{ position: "absolute", left: "24%", width: "44%", top: 31, height: 20, borderRadius: 10, background: "#0F8B8D" }} />
            <span style={{ position: "absolute", left: "24%", top: 0, fontSize: 12, fontWeight: 700, color: "#0B6E70" }}>Typical band · middle 80%</span>
            <span style={{ position: "absolute", left: "4%", top: 50, fontSize: 12, color: "#55606E" }}>lowest − 15%</span>
            <span style={{ position: "absolute", right: "4%", top: 50, fontSize: 12, color: "#55606E" }}>highest + 15%</span>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(180px,1fr))", gap: 12, fontSize: 13, lineHeight: 1.45 }}>
            <div><b>5 listings minimum.</b> Smaller groups stay hidden.</div>
            <div><b>20 or more</b> earns a typical band.</div>
            <div><span style={{ background: "#FFE7B0", borderRadius: 6, padding: "2px 8px", fontWeight: 700 }}>Indicative</span> one source.</div>
            <div><span style={{ background: "#C8F7EC", borderRadius: 6, padding: "2px 8px", fontWeight: 700 }}>Corroborated</span> two or more.</div>
          </div>
        </div>
      </div>
    </section>
  );
}

export function IndiaStrip({ rbi, nhb, states }: { rbi: number; nhb: number; states: number }) {
  return (
    <section id="india" aria-labelledby="india-h" style={{ padding: "56px 0 0" }}>
      <div className="w">
        <div style={{ background: "#2A2D7C", color: "#fff", borderRadius: 22, padding: 32, display: "flex", flexWrap: "wrap", gap: 28, alignItems: "center" }}>
          <div style={{ flex: "1 1 320px", minWidth: 0, display: "flex", flexDirection: "column", gap: 10 }}>
            <span className="e" style={{ color: "#C5C7FF" }}>India context · a different measure</span>
            <h2 id="india-h" className="h" style={{ fontSize: 30, fontWeight: 700, lineHeight: 1.1 }}>Indices show direction, not price per square foot.</h2>
            <p style={{ margin: 0, fontSize: 15, lineHeight: 1.5, color: "#DADBFF" }}>Registered-transaction and lender-valuation indices sit apart from asking prices and are always labelled.</p>
          </div>
          <div style={{ flex: "1 1 420px", minWidth: 0, display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(130px,1fr))", gap: 12 }}>
            <div style={{ background: "#383BA0", borderRadius: 14, padding: 16 }}><div className="h" style={{ fontSize: 34, fontWeight: 700 }}>{rbi}</div><div style={{ fontSize: 13, color: "#DADBFF" }}>cities in the RBI house price index</div></div>
            <div style={{ background: "#383BA0", borderRadius: 14, padding: 16 }}><div className="h" style={{ fontSize: 34, fontWeight: 700 }}>{nhb}</div><div style={{ fontSize: 13, color: "#DADBFF" }}>cities in the NHB index</div></div>
            <Link href="/" style={{ background: "#FFC857", color: "#0E1B2C", borderRadius: 14, padding: 16, textDecoration: "none" }}><div className="h" style={{ fontSize: 34, fontWeight: 700 }}>{states}</div><div style={{ fontSize: 13, fontWeight: 600 }}>states and UTs, each with a page →</div></Link>
          </div>
        </div>
      </div>
    </section>
  );
}

export function SectionHead({ id, eyebrow, color, title, right }: { id: string; eyebrow: string; color: string; title: string; right?: ReactNode }) {
  return (
    <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "flex-end", gap: 12 }}>
      <div><span className="e" style={{ color }}>{eyebrow}</span><h2 id={id} className="h" style={{ fontSize: 34, fontWeight: 700, marginTop: 6 }}>{title}</h2></div>
      {right}
    </div>
  );
}
