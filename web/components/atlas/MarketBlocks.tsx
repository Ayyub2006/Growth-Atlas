import BandChart from "@/components/atlas/BandChart";
import BlockCard from "@/components/atlas/BlockCard";
import { dmy, inr } from "@/lib/format";
import type { MarketPage } from "@/lib/api";
import { marketGroups } from "@/lib/market-view";

/** The buy, rent and commercial price blocks for one city or area: typical bar, full-range whisker, n and date on every block, a table alternative. */
export default function MarketBlocks({ market, where }: { market: MarketPage | null; where: string }) {
  const groups = marketGroups(market?.cards ?? [], where);
  if (groups.length === 0) return null;
  return (
    <div className="grid2 market-blocks">
      {groups.map((g) => (
        <BlockCard
          key={g.id}
          id={g.id}
          tone={g.tone}
          title={g.title}
          takeaway={g.takeaway}
          basis={`Based on ${inr(g.n)} asking listings, observed ${dmy(g.asOf)}. Indicative ranges, not transaction prices.`}
          table={
            <table className="plain-table">
              <thead><tr><th scope="col">Type</th><th scope="col">Typical low</th><th scope="col">Typical high</th><th scope="col">Full low</th><th scope="col">Full high</th><th scope="col">Listings</th></tr></thead>
              <tbody>{g.rows.map((r) => <tr key={r.label}><th scope="row">{r.label}</th><td>{r.tLow != null ? inr(r.tLow) : ""}</td><td>{r.tHigh != null ? inr(r.tHigh) : ""}</td><td>{inr(r.low)}</td><td>{inr(r.high)}</td><td>{r.n ?? ""}</td></tr>)}</tbody>
            </table>
          }
        >
          <BandChart rows={g.rows} unit={g.unit} tone={g.tone === "coral" || g.tone === "amber" ? "coral" : "teal"} ariaLabel={g.title} />
        </BlockCard>
      ))}
    </div>
  );
}
