/* A city with official price indices and government context but no listing, locality or register data yet (the "index-only" template).
   It shows what the data really supports: the RBI / NHB direction line(s), the shared context group, and a plain list of what is not here yet.
   Nothing is drawn without a source line; no price is invented for a city that has none. */
import { C, Lines, Panel } from "@/components/atlas/dash/charts";
import { Group } from "@/components/atlas/dash/group";
import CityContextGroup from "@/components/atlas/CityContextGroup";
import DataCoverage, { type MissingBlock } from "@/components/atlas/DataCoverage";
import type { CityContext, IndexNumber } from "@/lib/api";
import { pct } from "@/lib/format";

const label = (x: string) => x.replace(/^Q(\d)\.(\d{4})-(\d{2})$/, "Q$1 FY$2-$3").replace(/^(\d{4})-(\d{2})$/, "$1-$2");

export default function CityIndexOnly({ name, stateName, rbi, nhb, context }: { name: string; stateName: string; rbi: IndexNumber[]; nhb: IndexNumber[]; context?: CityContext | null }) {
  const hasR = rbi.length >= 3, hasN = nhb.length >= 3;
  const rl = rbi[rbi.length - 1], nl = nhb[nhb.length - 1];
  const hasCtx = !!context && (context.city.length > 0 || context.state.length > 0);
  const missing: MissingBlock[] = [
    { block: "Asking prices, listings and price per sq ft", why: "No listing delivery covers this city yet." },
    { block: "Localities, areas and area prices", why: "No localities have been reviewed for this city yet." },
    { block: "Registered projects, supply and developers", why: "No state RERA register has been loaded for this state yet." },
    { block: "Statutory (circle) rates", why: "No government rate table has been loaded for this city yet." },
    ...(hasR || hasN ? [] : [{ block: "Price direction", why: "No RBI house price index or NHB RESIDEX series is published for this city." }]),
    ...(hasCtx ? [] : [{ block: "Government and market context", why: "No metro, Smart Cities, PMAY or market-report facts are published for this city yet." }]),
  ];
  return (
    <>
      {hasR || hasN ? (
        <Group id="city-price-direction" label="cpd-h" eyebrow="Price direction" title={`Which way prices are moving in ${name}`}>
          <Panel id="d-index-city" span={hasR && hasN ? 2 : 1} title="Official price indices" source={`${hasR ? "RBI house price index (registered deals, quarterly)" : ""}${hasR && hasN ? " and " : ""}${hasN ? "NHB RESIDEX (lender valuations)" : ""}. Different bases: read direction, not level. An index is not a price per square foot.`}
            takeaway={<>{hasR && rl ? <>RBI index <b>{rl.value.toFixed(1)}</b> ({rl.yoy_pct != null ? pct(rl.yoy_pct) : "no yearly change"}, {label(rl.period)})</> : null}{hasR && hasN ? "; " : null}{hasN && nl ? <>NHB RESIDEX <b>{nl.value.toFixed(1)}</b> ({nl.yoy_pct != null ? pct(nl.yoy_pct) : "no yearly change"}, {label(nl.period)})</> : null}.</>}>
            <div className="rg-pair">
              {hasR ? <Lines label={`${name}: RBI house price index`} series={[{ name: "RBI HPI", color: C.indigo, pts: rbi.map((x) => ({ x: label(x.period), v: x.value })) }]} /> : null}
              {hasN ? <Lines label={`${name}: NHB RESIDEX`} series={[{ name: "NHB RESIDEX", color: C.deep, pts: nhb.map((x) => ({ x: label(x.period), v: x.value })) }]} /> : null}
            </div>
          </Panel>
        </Group>
      ) : null}
      {hasCtx ? <CityContextGroup name={name} stateName={stateName} context={context!} /> : null}
      <DataCoverage name={name} missing={missing} />
    </>
  );
}
