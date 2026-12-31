/* Asking prices by bedrooms (flats): one tile per BHK with buy and monthly rent as explicit figures (each on its own scale).
   Groups of 2-4 listings are labelled limited evidence with their exact count; a single listing is never shown. */
import type { BhkBand, BhkBands, MarketCard } from "@/lib/api";
import { priceTile } from "@/lib/boards/tiles";
import { Measure } from "./PriceTypeTiles";

const asCard = (b: BhkBand | undefined) => (b ? ({ ...b } as unknown as MarketCard) : null);

const TYPES = [["flat", "Flats"], ["house", "Houses and villas"]] as const;
const order = (g: string) => (g === "5+" ? 99 : Number(g));

function TypeSection({ data, ptype, title, open }: { data: BhkBands; ptype: string; title: string; open: boolean }) {
  const sale = data.sale[ptype] ?? [], rent = data.rent[ptype] ?? [];
  const groups = [...new Set([...sale, ...rent].map((b) => b.bhk))].sort((a, b) => order(a) - order(b));
  if (groups.length === 0) return null;
  return (
    <details open={open} style={{ borderTop: "1px solid var(--k-border-22364F)", paddingTop: "10px" }}>
      <summary style={{ cursor: "pointer", minHeight: "44px", display: "flex", alignItems: "center", fontWeight: 700 }}>{title} · {groups.length} bedroom groups</summary>
      <div style={{ display: "flex", flexDirection: "column" }}>
        {groups.map((g) => {
          const s = sale.find((b) => b.bhk === g), r = rent.find((b) => b.bhk === g);
          const bt = priceTile(asCard(s), "total"), rt = priceTile(asCard(r), "month");
          return (
            <details key={g} style={{ borderBottom: "1px solid var(--k-border-1A2B42)" }}>
              <summary style={{ cursor: "pointer", minHeight: "52px", display: "grid", gridTemplateColumns: "64px 1fr", alignItems: "center", gap: "4px 12px", padding: "6px 0" }}>
                <b className="b-h" style={{ fontSize: "16px" }}>{g} BHK</b>
                <span style={{ display: "flex", flexWrap: "wrap", gap: "2px 14px", fontSize: "14px" }}>
                  <span style={{ color: "var(--k-text-5EDCCB)" }}>Buy {bt ? bt.typical : "–"}{s?.limited ? "*" : ""}</span>
                  <span style={{ color: "var(--k-text-F6A183)" }}>Rent {rt ? `${rt.typical}/mo` : "–"}{r?.limited ? "*" : ""}</span>
                </span>
              </summary>
              <div style={{ display: "grid", gap: "14px", gridTemplateColumns: "repeat(auto-fit,minmax(min(100%,230px),1fr))", padding: "8px 0 14px" }}>
                <Measure kind="buy" t={bt} limited={s?.limited ?? false} asOf={s?.price_as_of ?? null} missing="No sale listings" />
                <Measure kind="rent" t={rt} limited={r?.limited ?? false} asOf={r?.price_as_of ?? null} missing="No rent evidence" />
              </div>
            </details>
          );
        })}
      </div>
    </details>
  );
}

export default function BhkTiles({ data, where }: { data: BhkBands | null; where: string }) {
  if (!data || TYPES.every(([p]) => !(data.sale[p]?.length || data.rent[p]?.length))) return null;
  return (
    <div className="b-c" style={{ gridColumn: "1/-1" }} id="bhk">
      <div className="b-h" style={{ fontSize: "20px", fontWeight: 600 }}>Prices by bedrooms in {where}</div>
      {TYPES.map(([p, t], i) => <TypeSection key={p} data={data} ptype={p} title={t} open={i === 0} />)}
      <p className="b-src">Asking prices by bedrooms, as listed · typical (middle 80%) where 20+ listings, else the observed range; * = limited evidence (2 to 4 listings). Open a row for counts and dates</p>
    </div>
  );
}
