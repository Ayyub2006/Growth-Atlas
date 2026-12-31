/* India choropleth: Survey of India state polygons (/geo/states.json), ONE stated metric = published price-index markets
   (named geographies in RBI HPI or NHB RESIDEX) per state. Index coverage, not prices. */
import PolygonChoropleth from "@/components/atlas/PolygonChoropleth";
import { INDEX_BINS } from "@/lib/boards/india-map";

type Row = { name: string; href: string; n: number; cities: string[]; bin: number | null };

export default function IndiaChoropleth({ rows, rbiPeriod, nhbPeriod }: { rows: Row[]; rbiPeriod: string | null; nhbPeriod: string | null }) {
  const when = [rbiPeriod && `RBI HPI ${rbiPeriod}`, nhbPeriod && `NHB RESIDEX ${nhbPeriod}`].filter(Boolean).join("; ");
  const withData = rows.filter((r) => r.n > 0).length;
  const sorted = [...rows].sort((a, b) => b.n - a.n || a.name.localeCompare(b.name)).map((r) => ({
    name: r.name, href: r.href, bin: r.bin, value: r.n ? String(r.n) : "none",
    tip: r.n ? `${r.name}: ${r.n} published price-index ${r.n === 1 ? "market" : "markets"} (${r.cities.join(", ")}). Sources: ${when}. Index coverage, not a price.` : `${r.name}: no published price-index market yet. Index coverage, not a price.`,
  }));
  return (
    <PolygonChoropleth anchorId="india-state-map" dataAttr="india-map" frameClass="mapframe-india" title="Published price-index markets"
      sub={`By state: named markets in the RBI house price index or NHB RESIDEX (the sources’ own units, which can overlap). ${withData} of ${rows.length} states and union territories have at least one. Tap a state to open it.`}
      label="India: published price-index markets by state" url="/geo/states.json" kind="states"
      bbox={[[68.1, 6.7], [97.5, 37.1]]} center={[82.8, 22.5]} zoom={3.4} bins={INDEX_BINS} rows={sorted}
      columns={["State or UT", "Index markets"]} credit="Boundaries: Survey of India, via NWDP (2025)"
      note={`Sources: ${when || "not available"} (different dates). Index coverage only: it says where a published index exists, not what housing costs or how prices compare between states. Boundaries: Survey of India, via National Water Data Portal (2025).`} />
  );
}
