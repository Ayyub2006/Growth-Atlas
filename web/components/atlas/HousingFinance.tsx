/* India housing finance and the economy: what housing loans, interest rates, bank credit, inflation and output look like nationally and by state, from
   public statistical releases. Every panel states its source and period; a panel without data is not drawn. National and state context, never a price. */
import Link from "next/link";
import { C, Cols, HBars, Lines, Panel } from "@/components/atlas/dash/charts";
import { Group } from "@/components/atlas/dash/group";
import type { MacroPoint } from "@/lib/api";
import { inr, slugify } from "@/lib/format";
import { ALL_STATES } from "@/lib/states";
import { axis, changes, growthPct, latest, line, pick, ranked, yearly } from "@/lib/macro";
import { dmy } from "@/lib/format";

const cr = (v: number) => (v >= 100000 ? `₹${(v / 100000).toFixed(2)} lakh crore` : `₹${inr(Math.round(v))} crore`);
const crS = (v: number) => (v >= 100000 ? `₹${(v / 100000).toFixed(1)}L cr` : `₹${inr(Math.round(v))} cr`);
const pc = (v: number) => `${v.toFixed(2).replace(/\.?0+$/, "")}%`;
const sgn = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(1)}%`;
const src = (rows: MacroPoint[], ds: string) => pick(rows, ds)[0]?.source ?? "";
const stateHref = (name: string) => (ALL_STATES.includes(name) ? `/${slugify(name)}` : undefined);
const palette = [C.teal, C.coral, C.indigo, C.amber];

export default function HousingFinance({ rows, fiscal }: { rows: MacroPoint[]; fiscal: MacroPoint[] }) {
  // the RBI current-rates page (year-ago and latest week) continues the policy-rate history past its last change
  const polLine = (name: string) => [...line(rows, "policy_rates", name), ...line(rows, "current_rates", name)].sort((a, b) => (a.period < b.period ? -1 : 1));
  const repoAll = polLine("Repo rate"), crrAll = polLine("Cash reserve ratio"), bankAll = polLine("Bank rate");
  const repo = changes(repoAll), crr = changes(crrAll), bank = changes(bankAll);
  const yEnd = Math.max(...[repoAll, crrAll, bankAll].filter((a) => a.length).map((a) => Number(a[a.length - 1].period.slice(0, 4))));
  const lend = line(rows, "rate_structure", "Lending rate"), mclr = line(rows, "rate_structure", "One-year MCLR"), td = line(rows, "rate_structure", "Term deposit, 1 to 3 years");
  const cpiKinds = ["Retail inflation (CPI)", "Food inflation (CFPI)", "Housing inflation"].map((s) => ({ s, pts: line(rows, "cpi", s) })).filter((k) => k.pts.length);
  const cpiMonth = latest(pick(rows, "cpi", undefined, "division")), div = cpiMonth ? ranked(pick(rows, "cpi", undefined, "division"), cpiMonth) : [];
  const gdpQ = latest(pick(rows, "gdp_gva", undefined, "constant")), gdp = gdpQ ? ranked(pick(rows, "gdp_gva", undefined, "constant").filter((r) => /^[A-Z]/.test(r.series) && r.value2 != null), gdpQ, "value2") : [];
  const sibcD = latest(pick(rows, "credit_sibc")), sibc = sibcD ? ranked(pick(rows, "credit_sibc").filter((r) => r.grp === "Statement 1" && !/^(I|II|III)\./.test(r.series) && !/Credit|Total/i.test(r.series.split(" ")[0])), sibcD).slice(0, 12) : [];
  const lenders = ["Public sector banks", "Private banks", "Housing finance companies", "Regional rural banks"].map((s) => ({ s, pts: line(rows, "ihl_monthly", s) })).filter((k) => k.pts.length > 1);
  const total = line(rows, "ihl_monthly", "Total");
  const bt = ["Mar 2021", "Mar 2025"].map((per) => pick(rows, "ihl_bank_type").filter((r) => r.period === per));
  const hfc = pick(rows, "hfc_indicators"), hfcNames = [...new Set(hfc.map((r) => r.series))];
  const regOut = ranked(pick(rows, "region_outstanding", undefined, "Total"), "Sep 2025"), regDis = ranked(pick(rows, "region_disbursement", undefined, "Total"), "H1 FY 2025-26");
  const stDis = ranked(pick(rows, "state_disbursement", "Total", "Total"), "FY 2024-25"), stOut = ranked(pick(rows, "state_outstanding", "Total", "Total"), "30 Sep 2024");
  const ur = pick(rows, "state_hfc_urban_rural", "Total").filter((r) => r.grp !== "Total"), urTot = ranked(pick(rows, "state_hfc_urban_rural", "Total", "Total"), "FY 2024-25").slice(0, 12);
  const stamps = line(fiscal.filter((r) => r.state === ""), "state_fiscal", "Stamps and registration fees"), stampBy = (() => { const per = latest(fiscal.filter((r) => r.series === "Stamps and registration fees" && r.state)); return per ? ranked(fiscal.filter((r) => r.series === "Stamps and registration fees" && r.state), per).slice(0, 15) : []; })();
  const spend = ["Revenue spending on housing", "Revenue spending on urban development"].map((s) => ({ s, pts: line(fiscal.filter((r) => r.state === ""), "state_fiscal", s) })).filter((k) => k.pts.length > 1);
  const last = <T,>(a: T[]) => a[a.length - 1];
  const bisY = line(rows, "bis_prices", "Real price, year-on-year change"), bisN = line(rows, "bis_prices", "Nominal price, year-on-year change"), bisIdx = line(rows, "bis_detailed", "Big cities");
  const sold = line(rows, "anarock", "Homes sold"), launched = line(rows, "anarock", "Homes launched"), unsold = line(rows, "anarock", "Unsold homes");
  const resPer = latest(pick(rows, "residex_headline")), res = resPer ? ranked(pick(rows, "residex_headline"), resPer) : [];
  const afford = ranked(pick(rows, "affordability"), "H1 2026").sort((a, b) => a.value - b.value);
  const rate = pick(rows, "city_rates").sort((a, b) => b.value - a.value), lvl = pick(rows, "asking_levels").filter((r) => r.grp === "Sale Residential").sort((a, b) => b.value - a.value);
  const rent = pick(rows, "office_market", "Office rent").sort((a, b) => b.value - a.value), net = pick(rows, "office_leasing", "Gross leasing").sort((a, b) => b.value - a.value);
  const logi = pick(rows, "logistics_leasing").filter((r) => r.period === "H1 2026").sort((a, b) => b.value - a.value);
  const metroNet = pick(rows, "metro_network")[0];
  const hpiR = pick(rows, "hpi_release", "All-India house price index")[0], hpiY = pick(rows, "hpi_release", "All-India house price index, annual growth")[0];
  const surveyQs = [...new Set(pick(rows, "developer_survey").map((r) => r.series))].map((q) => ({ q, opts: pick(rows, "developer_survey", q).sort((a, b) => b.value - a.value) }));
  surveyQs.sort((a, b) => (a.opts[0].value2 ?? 99) - (b.opts[0].value2 ?? 99));
  const lakh = (v: number) => `${(v / 1e5).toFixed(2)} lakh`;
  return (
    <>
      <Group id="hf-market" label="hf-market-h" eyebrow="The housing market" title="Prices, sales and affordability">
        {hpiR ? (
          <Panel id="hf-hpi" title={`RBI house price index, ${hpiR.period}`} source={`${hpiR.source}. All India, 18 cities, base 2022-23 = 100, registered transactions.`}
            takeaway={<>The index stood at <b>{hpiR.value.toFixed(1)}</b>, <b>{sgn(hpiR.value2 ?? 0)}</b> on the quarter{hpiY ? <> and <b>{sgn(hpiY.value)}</b> on a year earlier</> : null}.</>}>
            <dl className="ctx-k" aria-label="RBI house price index"><div><dt>Index level</dt><dd>{hpiR.value.toFixed(1)}</dd></div>{hpiR.value2 != null ? <div><dt>Change on the quarter</dt><dd>{sgn(hpiR.value2)}</dd></div> : null}{hpiY ? <div><dt>Change on a year earlier</dt><dd>{sgn(hpiY.value)}</dd></div> : null}</dl>
          </Panel>
        ) : null}
        {bisY.length > 1 ? (
          <Panel id="hf-bis" title="House prices across India, year on year" span={2} source={`${src(rows, "bis_prices")}. Real prices adjust for inflation; nominal prices do not.`}
            takeaway={<>Real house prices were <b>{sgn(last(bisY).value)}</b> on a year earlier in {last(bisY).period}{bisN.length ? <>; nominal <b>{sgn(last(bisN).value)}</b></> : null}.</>}>
            <Lines label="Year-on-year change in residential property prices" xs={axis(bisY.map((r) => r.period), bisN.map((r) => r.period))} series={[{ name: "Real", color: C.teal, pts: bisY.map((r) => ({ x: r.period, v: r.value })), fmt: sgn }, ...(bisN.length > 1 ? [{ name: "Nominal", color: C.coral, pts: bisN.map((r) => ({ x: r.period, v: r.value })), fmt: sgn }] : [])]} />
          </Panel>
        ) : null}
        {bisIdx.length > 1 ? (
          <Panel id="hf-bis-big" title="House price index, big cities" source={`${src(rows, "bis_detailed")}. Index as the BIS publishes it for the "big cities" group.`}
            takeaway={<>The index stood at <b>{last(bisIdx).value.toFixed(1)}</b> in {last(bisIdx).period}{growthPct(bisIdx) != null ? <> ({sgn(growthPct(bisIdx)!)} since {bisIdx[0].period})</> : null}.</>}>
            <Lines label="Residential property price index, big cities" series={[{ name: "Big cities", color: C.indigo, pts: bisIdx.map((r) => ({ x: r.period, v: r.value })), fmt: (v: number) => v.toFixed(0) }]} />
          </Panel>
        ) : null}
        {sold.length > 1 ? (
          <Panel id="hf-sales" title="Homes sold and launched, top cities, by quarter" span={2} source={`${src(rows, "anarock")}. Figures marked as read from a search result rather than the report are drawn lighter.`}
            takeaway={<><b>{inr(last(sold).value)}</b> homes sold in {last(sold).period}{launched.length ? <>; <b>{inr(last(launched).value)}</b> launched in {last(launched).period}</> : null}{unsold.length ? <>; unsold stock <b>{inr(last(unsold).value)}</b> in {last(unsold).period}</> : null}.</>}>
            <Lines label="Homes sold, launched and unsold by quarter" xs={axis(sold.map((r) => r.period), launched.map((r) => r.period), unsold.map((r) => r.period))} series={[{ name: "Sold", color: C.teal, pts: sold.map((r) => ({ x: r.period, v: r.value })), fmt: lakh }, ...(launched.length > 1 ? [{ name: "Launched", color: C.coral, pts: launched.map((r) => ({ x: r.period, v: r.value })), fmt: lakh }] : []), ...(unsold.length > 1 ? [{ name: "Unsold", color: C.amber, pts: unsold.map((r) => ({ x: r.period, v: r.value })), fmt: lakh }] : [])]} />
          </Panel>
        ) : null}
        {res.length ? (
          <Panel id="hf-residex" title={`Price change by city, ${resPer}`} source={`${src(rows, "residex_headline")}. Annual change in the price index on assessment prices, primary markets.`}
            takeaway={<><b>{res[0].series}</b> rose most (<b>{sgn(res[0].value)}</b>); <b>{last(res).series}</b> least (<b>{sgn(last(res).value)}</b>).</>}>
            <HBars label="Annual price change by city" color={C.teal} rows={res.map((r) => ({ label: r.series, v: Math.max(r.value, 0), text: sgn(r.value) }))} />
          </Panel>
        ) : null}
        {afford.length ? (
          <Panel id="hf-afford" title="Affordability by city, H1 2026" source={`${src(rows, "affordability")}. Share of household income that goes to the home-loan instalment; lower is more affordable.`}
            takeaway={<><b>{afford[0].series}</b> is the most affordable at <b>{afford[0].value.toFixed(0)}%</b> of income; <b>{last(afford).series}</b> the least at <b>{last(afford).value.toFixed(0)}%</b>.</>}>
            <HBars label="Share of income going to the home-loan instalment" color={C.indigo} rows={afford.map((r) => ({ label: r.series, v: r.value, text: `${r.value.toFixed(0)}%` }))} />
          </Panel>
        ) : null}
        {rate.length || lvl.length ? (
          <Panel id="hf-city-rate" title="Average asking rate by city" source={`${rate.length ? src(rows, "city_rates") : src(rows, "asking_levels")}. Rupees per sq ft; asking rates, not prices paid.`}
            takeaway={<>{(() => { const t = (rate.length ? rate : lvl)[0]; return <><b>{t.series}</b> asks the most at <b>₹{inr(Math.round(t.value))}</b> per sq ft.</>; })()}</>}>
            <HBars label="Average asking rate per sq ft by city" color={C.deep} rows={(rate.length ? rate : lvl).map((r) => ({ label: r.series, v: r.value, text: `₹${inr(Math.round(r.value))}`, sub: r.note || undefined }))} />
          </Panel>
        ) : null}
        {rent.length ? (
          <Panel id="hf-office" title="Office rents by city, H1 2026" source={`${src(rows, "office_market")}. Rupees per sq ft per month.`}
            takeaway={<><b>{rent[0].grp}</b> has the highest office rent at <b>₹{inr(Math.round(rent[0].value))}</b> a month.</>}>
            <HBars label="Office rent per sq ft per month" color={C.amber} rows={rent.map((r) => ({ label: r.grp, v: r.value, text: `₹${inr(Math.round(r.value))}`, sub: r.value2 != null ? `${sgn(r.value2)} on a year earlier` : undefined }))} />
          </Panel>
        ) : null}
        {net.length ? (
          <Panel id="hf-office-leasing" title="Office leasing by city, Q3 2026" source={`${src(rows, "office_leasing")}. Million sq ft, gross leasing; net absorption in the note.`}
            takeaway={<><b>{net[0].grp}</b> leased the most at <b>{net[0].value.toFixed(1)}</b> million sq ft.</>}>
            <HBars label="Gross office leasing by city" color={C.slate} rows={net.map((r) => { const a = pick(rows, "office_leasing", "Net absorption").find((x) => x.grp === r.grp); return { label: r.grp, v: r.value, text: `${r.value.toFixed(1)} msf`, sub: a ? `net absorption ${a.value.toFixed(1)} msf` : undefined }; })} />
          </Panel>
        ) : null}
        {logi.length ? (
          <Panel id="hf-logistics" title="Logistics and industrial leasing by city, H1 2026" source={`${src(rows, "logistics_leasing")}. Million sq ft; change is on H1 2025.`}
            takeaway={<><b>{logi[0].grp}</b> leads at <b>{logi[0].value.toFixed(1)}</b> million sq ft{logi[0].value2 != null ? <> ({sgn(logi[0].value2)})</> : null}.</>}>
            <HBars label="Logistics and industrial leasing by city" color={C.coral} rows={logi.map((r) => ({ label: r.grp, v: r.value, text: `${r.value.toFixed(1)} msf`, sub: r.value2 != null ? `${sgn(r.value2)} on H1 2025` : undefined }))} />
          </Panel>
        ) : null}
      </Group>
      {surveyQs.length ? (
        <Group id="hf-survey" label="hf-survey-h" eyebrow="Developers" title="What developers say (CREDAI survey, December 2025)">
          {surveyQs.map(({ q, opts }, i) => (
            <Panel key={q} id={`hf-survey-${i}`} title={q} source={`${src(rows, "developer_survey")}. Share of developers choosing each answer${(() => { const t = opts.reduce((a, o) => a + o.value, 0); return t > 105 ? `; the shares add to ${t.toFixed(0)}%, so several answers could be chosen or the printed shares do not sum to 100` : ""; })()}${opts.some((o) => o.note.startsWith("medium")) ? "; read with medium confidence from the report's chart" : ""}.`}
              takeaway={<><b>{opts[0].grp}</b> was the most common answer at <b>{opts[0].value.toFixed(0)}%</b>.</>}>
              <HBars label={q} color={C.teal} rows={opts.map((o) => ({ label: o.grp, v: o.value, text: `${o.value.toFixed(0)}%` }))} />
            </Panel>
          ))}
        </Group>
      ) : null}
      <Group id="hf-rates" label="hf-rates-h" eyebrow="Interest rates" title="What borrowing costs">
        {repo.length > 1 ? (
          <Panel id="hf-policy" title="Policy rates, as the RBI set them" source={`${src(rows, "policy_rates")}, continued with ${src(rows, "current_rates")}. Each point is a year end; the last year is the latest week.`}
            takeaway={<>The repo rate is <b>{pc(last(repoAll).value)}</b> in {last(repoAll).period === "2026-11-13" ? "the week to 13 Nov 2026 (RBI current-rates page)" : `the latest change, ${dmy(last(repoAll).period)}`}; the cash reserve ratio is <b>{crrAll.length ? pc(last(crrAll).value) : "not stated"}</b>.</>}>
            <Lines label="RBI policy rates, value at each year end" series={[{ name: "Repo rate", color: C.teal, pts: yearly(repoAll, yEnd), fmt: pc }, ...(crr.length > 1 ? [{ name: "Cash reserve ratio", color: C.coral, pts: yearly(crrAll, yEnd), fmt: pc }] : []), ...(bank.length > 1 ? [{ name: "Bank rate", color: C.indigo, pts: yearly(bankAll, yEnd), fmt: pc }] : [])]} xs={axis(...[repoAll, crrAll, bankAll].map((a) => yearly(a, yEnd).map((q) => q.x)))} />
          </Panel>
        ) : null}
        {lend.length > 1 || mclr.length > 1 ? (
          <Panel id="hf-structure" title="Lending and deposit rates by year" source={`${src(rows, "rate_structure")}. Year ending March; where the RBI gives a range the lower end is drawn.`}
            takeaway={<>{lend.length ? <>Lending rates start at <b>{pc(last(lend).value)}</b> in {last(lend).period}</> : null}{mclr.length ? <>; the one-year MCLR is <b>{pc(last(mclr).value)}</b></> : null}.</>}>
            <Lines label="Interest-rate structure" xs={axis(...[lend, mclr, td].map((a) => a.map((r) => r.period.slice(0, 4))))} series={[lend, mclr, td].map((pts, i) => ({ name: ["Lending rate", "One-year MCLR", "Term deposit, 1 to 3 years"][i], color: palette[i], pts: pts.map((r) => ({ x: r.period.slice(0, 4), v: r.value })), fmt: pc })).filter((s) => s.pts.length > 1)} />
          </Panel>
        ) : null}
      </Group>
      <Group id="hf-prices" label="hf-prices-h" eyebrow="Prices and output" title="Inflation and the economy">
        {cpiKinds.length ? (
          <Panel id="hf-cpi" title="Consumer price inflation" source={`${src(rows, "cpi")}. Year on year, all India.`}
            takeaway={<>{cpiKinds.map((k, i) => (<span key={k.s}>{i ? "; " : ""}{k.s.toLowerCase()} <b>{pc(last(k.pts).value)}</b> in {last(k.pts).period}</span>))}.</>}>
            <Cols label="Inflation by month" color={C.coral} cols={cpiKinds[0].pts.map((p) => ({ label: p.period, v: p.value }))} />
            <dl className="ctx-k" aria-label="Inflation figures">{cpiKinds.flatMap((k) => k.pts.map((p) => (<div key={k.s + p.period}><dt>{k.s}, {p.period}</dt><dd>{pc(p.value)}</dd></div>)))}</dl>
          </Panel>
        ) : null}
        {div.length ? (
          <Panel id="hf-division" title={`Inflation by spending group, ${cpiMonth}`} span={2} source={`${src(rows, "cpi")}. Combined rural and urban.`}
            takeaway={<><b>{div[0].series}</b> is rising fastest at <b>{pc(div[0].value)}</b>; housing, water and fuel <b>{pc(div.find((d) => /^Housing/.test(d.series))?.value ?? 0)}</b>.</>}>
            <HBars label="Inflation by spending group" color={C.coral} rows={div.map((d) => ({ label: d.series, v: Math.max(d.value, 0), text: pc(d.value), color: /^Housing/.test(d.series) ? C.teal : C.coral }))} />
          </Panel>
        ) : null}
        {metroNet ? (
          <Panel id="hf-metro" title="India's operational metro network" source={`${metroNet.source}. As of ${dmy(metroNet.period)}.`}
            takeaway={<><b>{inr(metroNet.value)} {metroNet.unit}</b> of metro and regional rapid transit is operating{metroNet.note ? <>, {metroNet.note}</> : null}.</>}>
            <dl className="ctx-k" aria-label="Metro network"><div><dt>Operational network</dt><dd>{inr(metroNet.value)} {metroNet.unit}</dd></div></dl>
          </Panel>
        ) : null}
        {gdp.length ? (
          <Panel id="hf-gdp" title={`Output growth by sector, ${gdpQ}`} span={2} source={`${src(rows, "gdp_gva")}. Gross value added at constant prices, change on the same quarter a year earlier.`}
            takeaway={<>{(() => { const r = gdp.find((g) => /Real Estate|Construction/i.test(g.series)); return r ? <><b>{r.series}</b> grew <b>{sgn(r.value2!)}</b> in {gdpQ}.</> : <>The fastest sector grew <b>{sgn(gdp[0].value2!)}</b>.</>; })()}</>}>
            <HBars label="Year-on-year growth by sector" color={C.indigo} rows={gdp.slice(0, 14).map((g) => ({ label: g.series, v: Math.max(g.value2!, 0), text: sgn(g.value2!), color: /Real Estate|Construction/i.test(g.series) ? C.teal : C.indigo }))} />
          </Panel>
        ) : null}
      </Group>
      <Group id="hf-credit" label="hf-credit-h" eyebrow="Housing credit" title="Who lends for homes">
        {lenders.length ? (
          <Panel id="hf-lenders" title="Housing loans outstanding, by type of lender" span={2} source={`${src(rows, "ihl_monthly")}. Individual housing loans, month end.`}
            takeaway={<>Lenders hold <b>{cr(last(total).value)}</b> of individual housing loans as of {last(total).period}{growthPct(total) != null ? <> ({sgn(growthPct(total)!)} since {total[0].period})</> : null}.</>}>
            <Lines label="Housing loans outstanding by lender" xs={axis(...lenders.map((k) => k.pts.map((r) => r.period.slice(0, 7))))} series={lenders.map((k, i) => ({ name: k.s, color: palette[i], pts: k.pts.map((r) => ({ x: r.period.slice(0, 7), v: r.value })), fmt: crS }))} />
          </Panel>
        ) : null}
        {bt[0].length && bt[1].length ? (
          <Panel id="hf-banktype" title="Bank housing loans, March 2021 and March 2025" source={`${src(rows, "ihl_bank_type")}. Scheduled commercial banks, rupees crore outstanding.`}
            takeaway={<>{(() => { const t = bt[1].find((r) => /Total|All/i.test(r.series)) ?? bt[1][0]; return <><b>{t.series}</b>: {cr(t.value)} outstanding in March 2025.</>; })()}</>}>
            <HBars label="Housing loans outstanding by bank type" color={C.deep} rows={bt[1].map((r) => { const o = bt[0].find((x) => x.series === r.series); return { label: r.series, v: r.value, text: crS(r.value), sub: o ? `${sgn(((r.value - o.value) / o.value) * 100)} since March 2021, ${r.value2 ? `${inr(r.value2)} accounts` : ""}` : undefined }; })} />
          </Panel>
        ) : null}
        {hfcNames.length ? (
          <Panel id="hf-hfc" title="Housing finance companies, key figures" source={`${src(rows, "hfc_indicators")}. Rupees crore, March of each year.`}
            takeaway={<>{(() => { const n = hfcNames.find((x) => /Net Owned/i.test(x)) ?? hfcNames[0]; const pts = line(rows, "hfc_indicators", n); return <>{n} reached <b>{cr(last(pts).value)}</b> in {last(pts).period}{growthPct(pts) != null ? <> ({sgn(growthPct(pts)!)} since {pts[0].period})</> : null}.</>; })()}</>}>
            <dl className="ctx-k" aria-label="Housing finance company figures">{hfcNames.map((n) => { const pts = line(rows, "hfc_indicators", n); return (<div key={n}><dt>{n}</dt><dd>{cr(last(pts).value)}</dd></div>); })}</dl>
          </Panel>
        ) : null}
        {sibc.length ? (
          <Panel id="hf-sectors" title="Bank credit by sector" span={2} source={`${src(rows, "credit_sibc")}. Outstanding at ${sibcD}, rupees crore; sectors and sub-sectors as the RBI lists them.`}
            takeaway={<><b>{sibc[0].series}</b> is the largest at <b>{cr(sibc[0].value)}</b>{(() => { const h = sibc.find((r) => /housing|real estate/i.test(r.series)); return h ? <>; <b>{h.series}</b> <b>{cr(h.value)}</b></> : null; })()}.</>}>
            <HBars label="Bank credit outstanding by sector" color={C.slate} rows={sibc.map((r) => ({ label: r.series, v: r.value, text: crS(r.value), color: /housing|real estate/i.test(r.series) ? C.teal : C.slate }))} />
          </Panel>
        ) : null}
      </Group>
      <Group id="hf-places" label="hf-places-h" eyebrow="By region and state" title="Where the money goes">
        {regOut.length ? (
          <Panel id="hf-region" title="Housing loans outstanding by region, September 2025" source={`${src(rows, "region_outstanding")}. Rupees crore, all lenders.`}
            takeaway={<><b>{regOut[0].state || regOut[0].series}</b> holds the most at <b>{cr(regOut[0].value)}</b>.</>}>
            <HBars label="Housing loans outstanding by region" color={C.deep} rows={regOut.map((r) => ({ label: r.series, v: r.value, text: crS(r.value) }))} />
          </Panel>
        ) : null}
        {regDis.length ? (
          <Panel id="hf-region-dis" title="Housing loans disbursed by region, first half of FY 2025-26" source={`${src(rows, "region_disbursement")}. Rupees crore, all lenders.`}
            takeaway={<><b>{regDis[0].series}</b> leads at <b>{cr(regDis[0].value)}</b>.</>}>
            <HBars label="Housing loans disbursed by region" color={C.indigo} rows={regDis.map((r) => ({ label: r.series, v: r.value, text: crS(r.value) }))} />
          </Panel>
        ) : null}
        {stDis.length ? (
          <Panel id="hf-state-dis" title="Housing loans disbursed, by state, FY 2024-25" span={2} source={`${src(rows, "state_disbursement")}. Rupees crore, all lenders, every state and union territory reported.`}
            takeaway={<><b>{stDis[0].state}</b> leads at <b>{cr(stDis[0].value)}</b>; {stDis.length} states and territories reported.</>}>
            <HBars label="Housing loans disbursed by state" color={C.teal} rows={stDis.map((r) => ({ label: r.state, v: r.value, text: crS(r.value), href: stateHref(r.state) }))} />
          </Panel>
        ) : null}
        {stOut.length ? (
          <Panel id="hf-state-out" title="Housing loans outstanding, by state, September 2024" span={2} source={`${src(rows, "state_outstanding")}. Rupees crore, all lenders.`}
            takeaway={<><b>{stOut[0].state}</b> has the most outstanding at <b>{cr(stOut[0].value)}</b>.</>}>
            <HBars label="Housing loans outstanding by state" color={C.deep} rows={stOut.map((r) => ({ label: r.state, v: r.value, text: crS(r.value), href: stateHref(r.state) }))} />
          </Panel>
        ) : null}
        {urTot.length ? (
          <Panel id="hf-urban-rural" title="Housing finance company lending, urban and rural, FY 2024-25" source={`${src(rows, "state_hfc_urban_rural")}. Rupees crore; the 12 states with the most.`}
            takeaway={<>{(() => { const u = ur.filter((r) => r.grp === "Urban").reduce((a, r) => a + r.value, 0), l = ur.filter((r) => r.grp === "Rural").reduce((a, r) => a + r.value, 0); return <>Across states, <b>{((u / (u + l)) * 100).toFixed(0)}%</b> of these loans were urban.</>; })()}</>}>
            <HBars label="Urban lending by state" color={C.teal} rows={urTot.map((r) => { const u = ur.find((x) => x.state === r.state && x.grp === "Urban"), l = ur.find((x) => x.state === r.state && x.grp === "Rural"); return { label: r.state, v: r.value, text: crS(r.value), sub: `urban ${u ? crS(u.value) : "n/a"}, rural ${l ? crS(l.value) : "n/a"}`, href: stateHref(r.state) }; })} />
          </Panel>
        ) : null}
      </Group>
      <Group id="hf-fiscal" label="hf-fiscal-h" eyebrow="State finances" title="What property brings in, and what states spend">
        {stamps.length > 1 ? (
          <Panel id="hf-stamps" title="Stamp duty and registration fees, all states" source={`${src(fiscal, "state_fiscal")}. Rupees crore; later years are revised or budget estimates.`}
            takeaway={<>All states together raised <b>{cr(last(stamps).value)}</b> in {last(stamps).period} ({last(stamps).note}).</>}>
            <Cols label="Stamp duty and registration fees by year, all states" wide color={C.slate} cols={stamps.slice(-14).map((p) => ({ label: p.period.replace(/^(\d{4})-\d{2}(\d{2})$/, "$1-$2"), v: p.value, hi: p.note !== "accounts" }))} />
          </Panel>
        ) : null}
        {stampBy.length ? (
          <Panel id="hf-stamps-state" title="Stamp duty and registration fees by state, latest year" span={2} source={`${src(fiscal, "state_fiscal")}. Rupees crore, the 15 largest states.`}
            takeaway={<><b>{stampBy[0].state}</b> raised the most: <b>{cr(stampBy[0].value)}</b>.</>}>
            <HBars label="Stamp duty and registration fees by state" color={C.slate} rows={stampBy.map((r) => ({ label: r.state, v: r.value, text: crS(r.value), href: stateHref(r.state), sub: r.note }))} />
          </Panel>
        ) : null}
        {spend.length ? (
          <Panel id="hf-spend" title="What states spend on housing and urban development" span={2} source={`${src(fiscal, "state_fiscal")}. Rupees crore, all states together, revenue account.`}
            takeaway={<>{spend.map((k, i) => (<span key={k.s}>{i ? "; " : ""}{k.s.replace("Revenue spending on ", "")} <b>{cr(last(k.pts).value)}</b> in {last(k.pts).period}</span>))}.</>}>
            <Lines label="State spending on housing and urban development" xs={axis(...spend.map((k) => k.pts.slice(-14).map((r) => r.period.slice(0, 4))))} series={spend.map((k, i) => ({ name: k.s.replace("Revenue spending on ", ""), color: palette[i], pts: k.pts.slice(-14).map((r) => ({ x: r.period.slice(0, 4), v: r.value })), fmt: crS }))} />
          </Panel>
        ) : null}
      </Group>
    </>
  );
}
