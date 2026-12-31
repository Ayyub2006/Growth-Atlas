/* One card per property type: typical asking buy and monthly rent as explicit figures, a small bar as a supporting cue
   (each on its own scale), the full observed range in an expandable detail. Replaces the unlabelled range-bar rows. */
import { measureNote, tileTitle, type PriceTile } from "@/lib/boards/tiles";
import { inr } from "@/lib/format";
import PriceAbout from "@/components/atlas/PriceAbout";

export type TypeTileRow = { label: string; buy: PriceTile | null; rent: PriceTile | null; rentNote?: string };

export function Measure({ kind, t, missing, limited = false, asOf }: { kind: "buy" | "rent"; t: PriceTile | null; missing: string; limited?: boolean; asOf?: string | null }) {
  // label ink darkens in the light theme (contrast); the bar keeps the data colour, its track a theme tint
  const ink = kind === "buy" ? "var(--k-text-2FC4B5)" : "var(--k-text-F0825A)", color = kind === "buy" ? "#2FC4B5" : "#F0825A";
  const soft = kind === "buy" ? "var(--k-bg-1E5E5C)" : "var(--k-bg-6B3A2A)";
  const title = tileTitle(kind, t);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
      <span style={{ fontSize: "12px", fontWeight: 700, letterSpacing: ".04em", color: ink }}>{title}</span>
      {t ? (
        <>
          <b className="b-h" style={{ fontSize: "24px", fontWeight: 700, lineHeight: 1.15 }}>{t.typical}</b>
          <span style={{ fontSize: "12px", color: limited ? "var(--k-text-FFC857)" : "var(--k-text-A9B8C8)" }}>{measureNote(t, limited, asOf)}</span>
          <span aria-hidden="true" style={{ position: "relative", height: "8px", borderRadius: "4px", background: soft }}>
            <span style={{ position: "absolute", top: 0, bottom: 0, left: `${t.typLeft}%`, width: `${t.typWidth}%`, borderRadius: "4px", background: color }} />
          </span>
          <details style={{ fontSize: "12px", color: "var(--k-text-A9B8C8)" }}>
            <summary style={{ cursor: "pointer", minHeight: "32px", display: "flex", alignItems: "center" }}>Full range seen</summary>
            <span>{t.low} to {t.high}{t.hasTypical ? ". The figure above is the middle 80 percent of listings." : ". Too few listings for a typical band, so this is the full range."}</span>
          </details>
        </>
      ) : <span style={{ fontSize: "14px", color: "var(--k-text-A9B8C8)" }}>{missing}</span>}
    </div>
  );
}

export default function PriceTypeTiles({ rows, asOf }: { rows: TypeTileRow[]; asOf: string }) {
  return (
    <div className="b-c" style={{ gridColumn: "1/-1" }}>
      <div className="b-h" style={{ fontSize: "20px", fontWeight: 600 }}>What a home costs here, by type</div>
      <PriceAbout id="why-price" />
      <div style={{ display: "grid", gap: "14px", gridTemplateColumns: "repeat(auto-fit,minmax(min(100%,250px),1fr))" }}>
        {rows.map((r) => (
          <div key={r.label} style={{ background: "var(--k-bg-0E1A2C)", border: "1px solid var(--k-border-22364F)", borderRadius: "14px", padding: "16px", display: "flex", flexDirection: "column", gap: "14px" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: "8px" }}>
              <span className="b-h" style={{ fontSize: "18px", fontWeight: 700 }}>{r.label}</span>
              <span style={{ fontSize: "12px", color: "var(--k-text-A9B8C8)" }}>{inr((r.buy?.n ?? 0) + (r.rent?.n ?? 0))} listings</span>
            </div>
            <Measure kind="buy" t={r.buy} missing="No sale range yet" />
            <Measure kind="rent" t={r.rent} missing={r.rentNote ?? "No rent evidence yet"} />
          </div>
        ))}
      </div>
      <p className="b-src">Asking prices from listings, not sale prices · each price shows its own collection date · page data up to {asOf}</p>
    </div>
  );
}
