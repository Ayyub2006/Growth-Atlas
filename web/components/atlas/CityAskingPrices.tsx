import Link from "next/link";
import BandChart from "@/components/atlas/BandChart";
import BlockCard from "@/components/atlas/BlockCard";
import type { AskingBlock } from "@/lib/city-asking";
import { rupeeShort } from "@/lib/format";

/** City-level asking-price blocks (source listings, per source and capture date) with a numbers table; server markup only. */
export default function CityAskingPrices({ blocks, where }: { blocks: AskingBlock[]; where: string }) {
  if (blocks.length === 0) return null;
  const fmt = (b: AskingBlock, v: number) => (b.unit === "inr_month" ? `₹${Math.round(v).toLocaleString("en-IN")}` : rupeeShort(v));
  return (
    <div className="grid2 market-blocks" data-city-asking="">
      {blocks.map((b) => (
        <BlockCard
          key={b.id}
          id={b.id}
          tone={b.tone}
          title={b.title}
          takeaway={b.takeaway}
          basis={b.basis}
          table={
            <table className="plain-table">
              <thead><tr><th scope="col">Home</th><th scope="col">10th percentile</th><th scope="col">Median</th><th scope="col">90th percentile</th><th scope="col">Listings</th></tr></thead>
              <tbody>{b.rows.map((r) => <tr key={r.label}><th scope="row">{r.label}</th><td>{fmt(b, r.low)}</td><td>{r.note}</td><td>{fmt(b, r.high)}</td><td>{r.n}</td></tr>)}</tbody>
            </table>
          }
        >
          <BandChart rows={b.rows.map((r) => ({ ...r, label: `${r.label} · median ${r.note}` }))} unit={b.unit} tone={b.tone} ariaLabel={`${b.title} on ${where}`} scaleNote="Log scale: each step right is ten times the price. Each bar spans the 10th to 90th percentile of asking prices (the middle 80 percent); the extremes are not shown." />
        </BlockCard>
      ))}
      <p className="b-src" style={{ gridColumn: "1 / -1", margin: 0 }}>About these figures: <Link href="/datasets/city-listings">the dataset, its sources, capture dates and exclusions</Link>.</p>
    </div>
  );
}
