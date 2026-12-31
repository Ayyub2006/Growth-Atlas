/* Government and market context for a Template 2 city page: public programmes (metro, Smart Cities Mission, PMAY-Urban), the market as Knight
   Frank reports it, and the state's stamp-duty revenue and housing-loan stock. Every panel states its source; a panel without data is not drawn;
   a regional figure (NCR) says so; a state figure says it is the state's. Context, not a price for any property. */
import { C, Cols, HBars, Panel, WideCols } from "@/components/atlas/dash/charts";
import { Group } from "@/components/atlas/dash/group";
import type { CityContext } from "@/lib/api";
import { contextBlocks } from "@/lib/city-context";
import { inr } from "@/lib/format";

const cr = (v: number) => `₹${inr(Math.round(v))} crore`;
const sgn = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(1)}%`;
const fy = (p: string) => p.replace(/^(\d{4})-(\d{2})(\d{2})$/, "$1-$3");

function Stats({ rows, label }: { rows: [string, string][]; label: string }) {
  return (
    <dl className="ctx-k" aria-label={label}>
      {rows.map(([k, v]) => (<div key={k}><dt>{k}</dt><dd>{v}</dd></div>))}
    </dl>
  );
}

export default function CityContextGroup({ name, stateName, context }: { name: string; stateName: string; context: CityContext }) {
  const b = contextBlocks(context);
  const delivery = [
    b.metro?.progressPct != null ? { label: "Metro lines under construction", v: b.metro.progressPct / 100, text: `${Math.round(b.metro.progressPct)}%`, sub: `${b.metro.km.toFixed(1)} km, ${b.metro.projects ?? "?"} projects, physical progress` } : null,
    b.smart?.completionPct != null ? { label: "Smart Cities Mission projects", v: b.smart.completionPct / 100, text: `${Math.round(b.smart.completionPct)}%`, sub: `${b.smart.completed} of ${b.smart.projects} completed` } : null,
    b.pmay?.completionPct != null ? { label: "PMAY-Urban homes", v: b.pmay.completionPct / 100, text: `${Math.round(b.pmay.completionPct)}%`, sub: `${inr(b.pmay.completed ?? 0)} of ${inr(b.pmay.sanctioned)} sanctioned homes completed` } : null,
  ].filter((x): x is NonNullable<typeof x> => x != null);
  const m = b.market;
  const e = b.economy;
  if (!delivery.length && !m && !b.stamp && !b.loans && !e && !b.reg && !b.housing && !b.gift.length && !b.sro && !b.metroApproved && !b.population && !b.audit && !b.metroNetwork) return null;
  return (
    <Group id="city-context" label="cx-h" eyebrow="Government and market context" title={`What public data says about ${name}`}>
      {delivery.length ? (
        <Panel id="d-programmes" title="Public programmes, how far along" source={[b.metro?.source, b.smart?.source, b.pmay?.source].filter(Boolean).join("; ") + ". Share of what was sanctioned that is built, as the ministry reported it."}
          takeaway={<>{delivery.map((d, i) => (<span key={d.label}>{i ? "; " : ""}{d.label} <b>{d.text}</b></span>))}.</>}>
          <HBars label="Delivery of public programmes in the city" color={C.deep} rows={delivery} />
          {b.pmay ? <p className="dp-s">PMAY-Urban counts {b.pmay.bodies}{b.pmay.releasedCr != null ? `; central assistance released ${cr(b.pmay.releasedCr)}` : ""}.</p> : null}
        </Panel>
      ) : null}
      {m ? (
        <Panel id="d-market-kf" title="The market, as Knight Frank reports it (H1 2026)" source={`${m.source}. Half-year to June 2026. ${m.region ? `These figures cover the ${m.region}, not ${name} alone.` : ""}`}
          takeaway={<>{m.sales != null ? <><b>{inr(m.sales)}</b> homes sold{m.salesYoy != null ? <> ({sgn(m.salesYoy)} on a year earlier)</> : null}</> : null}{m.quartersToSell != null ? <>; unsold stock takes <b>{m.quartersToSell.toFixed(1)}</b> quarters to clear at this pace</> : null}.</>}>
          <Stats label="Knight Frank market figures" rows={([
            m.pricePsf != null ? ["Average price per sq ft", `₹${inr(m.pricePsf)}${m.priceYoy != null ? ` (${sgn(m.priceYoy)} yearly)` : ""}`] : null,
            m.sales != null ? ["Homes sold, half year", inr(m.sales)] : null,
            m.launches != null ? ["Homes launched, half year", inr(m.launches)] : null,
            m.quartersToSell != null ? ["Quarters to sell unsold stock", m.quartersToSell.toFixed(1)] : null,
          ].filter(Boolean)) as [string, string][]} />
        </Panel>
      ) : null}
      {b.population ? (
        <Panel id="d-population" title={`People in ${name}`} source={`${b.population.source}. The source does not state the census year, so none is shown; treat it as a rounded order of magnitude.`}
          takeaway={<>{name} is listed with about <b>{inr(Math.round(b.population.value))}</b> people{b.population.kind ? ` (${b.population.kind})` : ""}.</>}>
          <Stats label="Population" rows={[["Population as listed", inr(Math.round(b.population.value))]]} />
        </Panel>
      ) : null}
      {b.metroNetwork ? (
        <Panel id="d-metro-network" title={`The ${name} metro today`} source={`${b.metroNetwork.source}. As the article states it; it can lag the operator.`}
          takeaway={<>The network is <b>{b.metroNetwork.km} km</b> long{b.metroNetwork.stations != null ? <> with <b>{b.metroNetwork.stations}</b> operating stations</> : null}.</>}>
          <Stats label="Metro network" rows={([["Network length", `${b.metroNetwork.km} km`], b.metroNetwork.stations != null ? ["Operating stations", String(b.metroNetwork.stations)] : null].filter(Boolean)) as [string, string][]} />
        </Panel>
      ) : null}
      {b.audit ? (
        <Panel id="d-audit" title={`${stateName}: what the state audit found on stamp duty, 2015-16`} span={2} source={`${b.audit.source}. Cases test-checked in registration and valuation offices; amounts in rupees crore. A 2015-16 finding, not current collection.`}
          takeaway={<>Audit found <b>{b.audit.totalCrore != null ? cr(b.audit.totalCrore) : "short realisation"}</b> of short realised stamp duty and fees{b.audit.totalCases != null ? <> in <b>{inr(b.audit.totalCases)}</b> cases</> : null}; the largest category was <b>{b.audit.rows[0].category.toLowerCase()}</b>.</>}>
          <HBars label="Short realisation found by audit, by category" color={C.coral} rows={b.audit.rows.map((r) => ({ label: r.category, v: r.crore, text: cr(r.crore), sub: r.cases != null ? `${inr(r.cases)} ${r.cases === 1 ? "case" : "cases"}` : undefined }))} />
        </Panel>
      ) : null}
      {b.metroApproved ? (
        <Panel id="d-metro-approved" title="Metro projects approved since 2024" source={`${b.metroApproved.source}. Length and sanctioned cost of the projects the Union government approved for ${name}.`}
          takeaway={<><b>{b.metroApproved.km.toFixed(1)} km</b> of new metro approved{b.metroApproved.costCr != null ? <>, sanctioned at <b>{cr(b.metroApproved.costCr)}</b></> : null}{b.metroApproved.projects ? <> across {b.metroApproved.projects} {b.metroApproved.projects === 1 ? "project" : "projects"}</> : null}.</>}>
          <Stats label="Approved metro projects" rows={([["Length", `${b.metroApproved.km.toFixed(1)} km`], b.metroApproved.costCr != null ? ["Sanctioned cost", cr(b.metroApproved.costCr)] : null, b.metroApproved.projects ? ["Projects", String(b.metroApproved.projects)] : null].filter(Boolean)) as [string, string][]} />
        </Panel>
      ) : null}
      {b.gift.length ? (
        <Panel id="d-gift" title="GIFT City, official headline figures" source={`${b.gift[0].source}. Lower bounds as the operator states them; "undated" means the source gives no date.`}
          takeaway={<>{b.gift.slice(0, 2).map((g, i) => (<span key={g.metric}>{i ? "; " : ""}{g.metric.replace(/_lower_bound$/, "").replace(/_/g, " ")} <b>{inr(g.value)} {g.unit}</b></span>))}.</>}>
          <Stats label="GIFT City headline figures" rows={b.gift.map((g) => [`${g.metric.replace(/_lower_bound$/, "").replace(/_/g, " ")}${g.asOf !== "undated" ? `, ${g.asOf}` : ""}`, `${inr(g.value)} ${g.unit}${g.verification && g.verification !== "verified" ? ` (${g.verification})` : ""}`] as [string, string])} />
        </Panel>
      ) : null}
      {b.housing ? (
        <Panel id="d-housing-condition" title="Condition of homes, Census 2011" span={2} source={`${b.housing.source}. Households by the condition of the census house they live in; total, rural and urban.`}
          takeaway={(() => { const d = b.housing.district.total!; const pctOf = (x: number | null) => (x != null && d.total ? ((x / d.total) * 100).toFixed(0) : "?"); return <><b>{pctOf(d.good)}%</b> of {inr(d.total)} households in the district lived in good houses in 2011; <b>{pctOf(d.dilapidated)}%</b> in dilapidated ones.</>; })()}>
          <WideCols label="Households by condition of house, district" color={C.teal} cols={(["good", "livable", "dilapidated"] as const).map((k) => ({ label: k, v: b.housing!.district.total![k] ?? 0, hi: k === "dilapidated" }))} />
          <Stats label="Households by area type" rows={([["Total households", inr(b.housing.district.total!.total)], b.housing.district.rural ? ["Rural households", inr(b.housing.district.rural.total)] : null, b.housing.district.urban ? ["Urban households", inr(b.housing.district.urban.total)] : null, b.housing.state.total ? [`${stateName}, all households`, inr(b.housing.state.total.total)] : null].filter(Boolean)) as [string, string][]} />
        </Panel>
      ) : null}
      {b.sro ? (
        <Panel id="d-sro" title="Sub-registrar offices in this district" span={2} source={`${b.sro.source}. Each office registers documents for the listed villages and wards.`}
          takeaway={<><b>{b.sro.count}</b> sub-registrar {b.sro.count === 1 ? "office" : "offices"} register property documents here; the largest covers <b>{inr(b.sro.offices[0].villages)}</b> villages and wards.</>}>
          <HBars label="Villages and wards registered by each sub-registrar office" color={C.slate} rows={b.sro.offices.slice(0, 12).map((o) => ({ label: o.office.length > 42 ? `${o.office.slice(0, 40).trim()}…` : o.office, v: o.villages, text: `${inr(o.villages)}` }))} />
        </Panel>
      ) : null}
      {b.reg ? (
        <Panel id="d-registration" title={`${stateName}: property registration since April 2024`} span={2} source={`${b.reg.source}. Cumulative to date, all of ${stateName}.`}
          takeaway={<>The e-registration system received <b>{inr(b.reg.types[0].received ?? 0)}</b> {b.reg.types[0].type.toLowerCase()} applications{b.reg.types[0].avgHours != null ? <>, approved in <b>{b.reg.types[0].avgHours < 48 ? `${b.reg.types[0].avgHours.toFixed(1)} hours` : `${(b.reg.types[0].avgHours / 24).toFixed(0)} days`}</b> on average</> : null}.</>}>
          <HBars label="Applications received by type" color={C.deep} rows={b.reg.types.filter((t) => t.received).slice(0, 10).map((t) => ({ label: t.type, v: t.received!, text: inr(t.received!), sub: [t.processed != null ? `${inr(t.processed)} processed` : "", t.avgHours != null ? `average ${t.avgHours < 48 ? `${t.avgHours.toFixed(1)} h` : `${(t.avgHours / 24).toFixed(0)} days`}` : "", t.feeInr ? `average fee ₹${inr(Math.round(t.feeInr))}` : ""].filter(Boolean).join(", ") }))} />
        </Panel>
      ) : null}
      {b.stamp ? (
        <Panel id="d-stamp" title={`${stateName}: stamp duty and registration revenue`} source={`${b.stamp.source}, ${stateName} as a whole, rupees crore. Each year is marked accounts, revised estimate or budget estimate as the state reported it; growth compares like with like.`}
          takeaway={<>{stateName} collected <b>{cr(b.stamp.latest.value)}</b> in {fy(b.stamp.latest.period)} ({b.stamp.latest.label}){b.stamp.growth ? <>; {b.stamp.growth.basis} {b.stamp.growth.pct >= 0 ? "rose" : "fell"} <b>{Math.abs(b.stamp.growth.pct).toFixed(1)}%</b> from {fy(b.stamp.growth.from)} to {fy(b.stamp.growth.to)}</> : null}.</>}>
          <Cols label="State stamp duty and registration revenue by year, rupees crore" color={C.slate} cols={b.stamp.series.map((p) => ({ label: fy(p.period), v: p.value, hi: p.label !== "accounts" }))} />
          <p className="dp-s">Lighter or highlighted bars are estimates, not final accounts.</p>
        </Panel>
      ) : null}
      {b.loans ? (
        <Panel id="d-loans" title={`${stateName}: housing loans outstanding`} source={`${b.loans.source}, ${stateName} as a whole, rupees crore, all lender types.`}
          takeaway={<>{stateName} had <b>{cr(b.loans.latest.value)}</b> of individual housing loans outstanding in {b.loans.latest.period}{b.loans.growthPct != null ? <> ({sgn(b.loans.growthPct)} since {b.loans.series[0].period})</> : null}.</>}>
          <Stats label="Housing loans outstanding" rows={b.loans.series.map((p) => [p.period, cr(p.value)] as [string, string])} />
        </Panel>
      ) : null}
      {e ? (
        <Panel id="d-economy" title={`${stateName}: people and economy`} source={[e.urban?.source, e.nsdp?.source, e.gsva?.source].filter(Boolean).join("; ") + `. ${stateName} as a whole, not ${name} alone; per-capita income in constant 2011-12 rupees, construction output at its 2011-12 base.`}
          takeaway={<>{e.nsdp ? <>Per-capita income in {stateName} was <b>₹{inr(Math.round(e.nsdp.latest.value))}</b> in {e.nsdp.latest.period}{e.nsdp.growthPct != null ? <> ({sgn(e.nsdp.growthPct)} on {e.nsdp.prev!.period})</> : null}</> : null}{e.urban ? <>{e.nsdp ? "; " : ""}<b>{(e.urban.latest.value / 1000).toFixed(1)} million</b> people lived in its towns at the {e.urban.latest.period} Census</> : null}.</>}>
          <Stats label="State economy figures" rows={([
            e.urban ? [`Urban population, Census ${e.urban.latest.period}`, `${inr(Math.round(e.urban.latest.value))} thousand${e.urban.growthPct != null ? ` (${sgn(e.urban.growthPct)} since ${e.urban.prev!.period})` : ""}`] : null,
            e.nsdp ? [`Per-capita income, ${e.nsdp.latest.period}`, `₹${inr(Math.round(e.nsdp.latest.value))}`] : null,
            e.gsva ? [`Construction output, ${e.gsva.latest.period}`, `${cr(e.gsva.latest.value)}${e.gsva.growthPct != null ? ` (${sgn(e.gsva.growthPct)} on ${e.gsva.prev!.period})` : ""}`] : null,
          ].filter(Boolean)) as [string, string][]} />
        </Panel>
      ) : null}
    </Group>
  );
}
