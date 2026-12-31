/* Template 2 (2026-11-30): the page of a city that has source listing summaries but no areas, register or statutory data yet (Delhi, Kolkata,
   Hyderabad, Ghaziabad, Jaipur and similar). Built from the same dashboard kit as the Gujarat city template: every panel states its source line,
   its takeaway is computed from the numbers it draws, a panel without data is not rendered, and a "what this city does not have yet" list closes
   the page. City-level only: nothing here is an area price. */
import type { ReactNode } from "react";
import { C, Cols, HBars, Lines, Panel, RangeBars, Ring, Scatter } from "@/components/atlas/dash/charts";
import { Group } from "@/components/atlas/dash/group";
import DataCoverage, { type MissingBlock } from "@/components/atlas/DataCoverage";
import CityContextGroup from "@/components/atlas/CityContextGroup";
import MarketRatesGroup from "@/components/atlas/MarketRatesGroup";
import type { AskingCoverage, AskingRow, CityContext, CityDetail, CityMarketRates, IndexNumber } from "@/lib/api";
import { tidyLocality, detailPortal, furnishingRent, localityPriceVsSupply, localitySpread, mixShares, psfByBhk, psfByType, sizeByBhk, topLocalities } from "@/lib/city-detail";
import { bedroomLadder, bhkMix, commercialBands, compareCities, compareYield, indexPeak, latestRows, listingBalance, otherStock, portalGap, portalGapByType, portalsBySize, quality, spreadBySize, supplyMixByPortal, tiles, typeEconomics, yieldByBhk } from "@/lib/city-level";
import { dmy, inr, pct, rupeeShort } from "@/lib/format";
import { portalLabel } from "@/lib/portal-label";

const lakh = (v: number) => (v >= 1e7 ? `${(v / 1e7).toFixed(1)} Cr` : `${Math.round(v / 1e5)} L`);
const rentK = (v: number) => (v >= 1e5 ? `${(v / 1e5).toFixed(1)} L` : `${Math.round(v / 1000)}k`);
const nice = (max: number, steps: number) => { const raw = max / steps, p = 10 ** Math.floor(Math.log10(raw)), f = raw / p; return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p; };
const ticksFor = (max: number, fmt: (v: number) => string, steps = 4) => {
  if (!Number.isFinite(max) || max <= 0) return { max: 1, list: [] as { v: number; text: string }[] };
  const s = nice(max, steps), out: { v: number; text: string }[] = [];
  for (let v = s; ; v += s) { out.push({ v, text: fmt(v) }); if (v >= max) break; }
  return { max: out[out.length - 1].v, list: out };
};

export default function CityLevelReport({ name, rows: allCityRows, coverage, all, rbi, nhb, reference, detail, context, rates, stateName }: {
  name: string; rows: AskingRow[]; coverage: AskingCoverage[]; all: AskingRow[]; rbi: IndexNumber[]; nhb: IndexNumber[]; detail?: CityDetail | null; context?: CityContext | null; rates?: CityMarketRates | null; stateName?: string; reference?: ReactNode; // the per-portal asking tables (every bedroom band) close the page as reference
}) {
  const rows = latestRows(allCityRows);
  const portals = portalsBySize(rows, coverage), primary = portals[0], second = portals[1];
  if (!primary) return null;
  const day = rows.map((r) => r.as_of).sort().pop() as string;
  const when = `captured ${dmy(day)}`;
  const strip = tiles(rows, coverage, rupeeShort);

  const yl = yieldByBhk(rows);
  const gap = second ? portalGap(rows, primary, second) : [];
  const comm = commercialBands(rows, primary);
  const sizes = bhkMix(rows, primary);
  const q = quality(coverage);
  const buy = compareCities(all, name, "Sale"), rent = compareCities(all, name, "Rent");
  const rbiLast = rbi[rbi.length - 1], nhbLast = nhb[nhb.length - 1];
  const label = (x: string) => x.replace(/^Q(\d)\.(\d{4})-(\d{2})$/, "Q$1 FY$2-$3").replace(/^(\d{4})-(\d{2})$/, "$1-$2");

  const mixes = supplyMixByPortal(rows), balance = listingBalance(rows), ladderSrc = [...portals].sort((x, y) => bedroomLadder(rows, y).reduce((a, r) => a + r.n, 0) - bedroomLadder(rows, x).reduce((a, r) => a + r.n, 0))[0], ladder = bedroomLadder(rows, ladderSrc), spread = spreadBySize(rows);
  const econ = typeEconomics(rows), econYield = econ.filter((t) => t.yld != null), other = otherStock(rows);
  const gapType = second ? portalGapByType(rows, primary, second) : [], yieldPeers = compareYield(all, name), peak = indexPeak(rbi);
  const pc = (src: string) => (src === primary ? C.teal : C.indigo);
  const typeColor = (t: string) => ({ Apartment: C.teal, "Builder Floor": C.amber, "Independent House": C.coral, Villa: C.indigo, Penthouse: C.slate } as Record<string, string>)[t] ?? C.slate;
  const share = (src: string, t: string) => { const m = mixes.find((x) => x.source === src); const it = m?.items.find((i) => i.label === t); return m && it ? it.v / m.total : 0; };
  const mixGap = (() => { if (mixes.length < 2) return null; const [a, b] = [mixes.find((m) => m.source === primary), mixes.find((m) => m.source === second)]; if (!a || !b) return null;
    const labels = [...new Set([...a.items, ...b.items].map((i) => i.label))]; return labels.map((l) => ({ l, a: share(primary, l), b: share(second, l) })).sort((x, y) => Math.abs(y.a - y.b) - Math.abs(x.a - x.b))[0]; })();
  const shortSub = (t: string) => ({ "Builder Floor": "Floor", "Independent House": "House" } as Record<string, string>)[t] ?? t;
  const signed = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(0)}%`;
  const dsrc = detail ? detailPortal(detail.size) : null;
  const dd = detail && dsrc ? detail : null;
  const dday = dd ? dmy([...dd.size, ...dd.localities].filter((r) => r.source_platform === dsrc).map((r) => r.as_of).sort().pop() as string) : "";
  const dwhen = `${portalLabel(dsrc ?? "")}, captured ${dday}`;
  const rs = (v: number) => `₹${Math.round(v).toLocaleString("en-IN")}`;
  const pType = dd ? psfByType(dd.size, dsrc as string) : [], pBhk = dd ? psfByBhk(dd.size, dsrc as string) : [], sBhk = dd ? sizeByBhk(dd.size, dsrc as string) : [];
  const locN = dd ? topLocalities(dd.localities, dsrc as string, "n", 12) : [], locP = dd ? topLocalities(dd.localities, dsrc as string, "psf", 10) : [];
  const locSpread = dd ? localitySpread(dd.localities, dsrc as string) : null, locDots = (dd ? localityPriceVsSupply(dd.localities, dsrc as string) : []).map((d) => ({ ...d, label: tidyLocality(d.label) }));
  const locTotal = dd ? dd.localities.find((l) => l.source_platform === dsrc && l.transaction_type === "Sale")?.total_localities ?? 0 : 0;
  const dports = dd ? [...new Set(dd.facets.map((f) => f.source_platform))].sort() : [];
  const per = (tx: "Sale" | "Rent", facet: string) => dports.flatMap((src) => mixShares(dd?.facets ?? [], src, tx, facet).map((m) => ({ ...m, src })));
  const sellerSale = per("Sale", "seller"), sellerRent = per("Rent", "seller"), natureMix = per("Sale", "nature"), possMix = per("Sale", "possession");
  const furn = dd ? furnishingRent(dd.facets, dsrc as string) : [];
  const sizeAx = ticksFor(Math.max(1, ...sBhk.map((b) => b.hi)), (v) => `${Math.round(v).toLocaleString("en-IN")}`, 4);
  const pc10 = (v: number) => (v >= 1000 ? `${(v / 1000).toFixed(v >= 10000 ? 0 : 1)}k` : `${Math.round(v)}`);
  const yBest = [...yl].sort((a, b) => b.yld - a.yld)[0], yLow = [...yl].sort((a, b) => a.yld - b.yld)[0];
  const commTop = [...comm].sort((a, b) => b.n - a.n)[0];
  const commSale = comm.filter((b) => b.tx === "Sale"), commRent = comm.filter((b) => b.tx === "Rent"); // total prices and monthly rents never share an axis
  const saleAx = ticksFor(Math.max(1, ...commSale.map((b) => b.high)), lakh, 4), rentAx = ticksFor(Math.max(1, ...commRent.map((b) => b.high)), rentK, 4);
  const missing: MissingBlock[] = [
    { block: "Areas, localities and area prices", why: "Only city-level source listings are published for this city so far." },
    { block: "Registered projects, supply and developers", why: "No state RERA register has been loaded for this state yet." },
    { block: "Statutory (circle) rates", why: "No government rate table has been loaded for this city yet." },
    ...(rbi.length < 3 && nhb.length < 3 ? [{ block: "Price direction", why: "No RBI house price index or NHB RESIDEX series is published for this city." }] : []),
    ...(second ? [] : [{ block: "Source comparison", why: "Only one source has listings for this city." }]),
  ];

  return (
    <>
      {strip.length >= 2 ? (
        <section id="dashboard" className="dash" aria-label={`${name} headline numbers`}>
          <div className="b-w">
            <ul className="dk-row" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))" }} aria-label={`${name} headline numbers`}>
              {strip.map((t) => (<li key={t.key} className="dk"><b>{t.value}</b><span>{t.label}</span></li>))}
            </ul>
          </div>
        </section>
      ) : null}

      <Group id="city-listing-mix" label="clm-h" eyebrow="What is listed" title={`What is for sale in ${name}`}>
        {mixes.length >= 1 ? (
          <Panel id="d-supplymix" span={2} title="What each source's for-sale stock is made of" source={`Residential for-sale listings by property type, ${when}; types with 5+ listings. Listing records, not unique homes; each source lists a different mix of stock.`}
            takeaway={mixGap ? <><b>{mixGap.l}</b> is <b>{Math.round(mixGap.a * 100)}%</b> of {portalLabel(primary)}&apos;s listings but <b>{Math.round(mixGap.b * 100)}%</b> of {portalLabel(second)}&apos;s.</> : <><b>{mixes[0].items[0].label}</b> is <b>{Math.round((mixes[0].items[0].v / mixes[0].total) * 100)}%</b> of {inr(mixes[0].total)} listings.</>}>
            <div className="rg-pair">
              {mixes.map((m) => <Ring key={m.source} label={`${portalLabel(m.source)} for-sale listings by type`} centre={inr(m.total)} caption={portalLabel(m.source)} segs={m.items.map((i) => ({ label: i.label, v: i.v, color: typeColor(i.label) }))} />)}
            </div>
          </Panel>
        ) : null}
        {sizes.length >= 3 ? (
          <Panel id="d-sizemix" title="Homes for sale by bedrooms" source={`${portalLabel(primary)} residential for-sale listings with a stated bedroom count, ${when}.`}
            takeaway={<>{(() => { const t = sizes.reduce((a, s) => a + s.v, 0), top = [...sizes].sort((a, b) => b.v - a.v)[0]; return <><b>{top.label}</b> is {Math.round((top.v / t) * 100)}% of {inr(t)} listings.</>; })()}</>}>
            <Cols label="For-sale listings by bedroom count" color={C.teal} cols={sizes} />
          </Panel>
        ) : null}
        {balance.length >= 1 ? (
          <Panel id="d-balance" title="Rent listings per for-sale listing" source={`Residential listings on each source, ${when}; listing records, not unique homes. A ratio above 1 means more rentals than sales are advertised.`}
            takeaway={<>{portalLabel(balance[0].source)} carries <b>{balance[0].ratio.toFixed(1)}</b> rent listings for each for-sale listing ({inr(balance[0].rent)} rent, {inr(balance[0].sale)} sale).</>}>
            <HBars label="Rent listings per for-sale listing, by source" color={C.coral} rows={balance.map((x) => ({ label: portalLabel(x.source), v: x.ratio, text: `${x.ratio.toFixed(1)} to 1`, color: pc(x.source), sub: `${inr(x.rent)} rent · ${inr(x.sale)} sale` }))} />
          </Panel>
        ) : null}
      </Group>

      <Group id="city-price-ladder" label="cpl-h" eyebrow="Asking prices, city level" title={`What a home costs in ${name}`}>
        {ladder.length >= 3 ? (
          <Panel id="d-ladder" title="What each extra bedroom costs" source={`${portalLabel(ladderSrc)} median asking price of apartments for sale, ${when}; sizes with 20+ listings. Asking prices, not sale prices; the multiple is each size's median over the one before.`}
            takeaway={<>From {ladder[0].bhk} BHK to {ladder[ladder.length - 1].bhk} BHK the median asking price rises from <b>{lakh(ladder[0].median)}</b> to <b>{lakh(ladder[ladder.length - 1].median)}</b>, {(ladder[ladder.length - 1].median / ladder[0].median).toFixed(1)}x.</>}>
            <HBars label="Median asking price of an apartment by bedroom count" color={C.teal} rows={ladder.map((r) => ({ label: `${r.bhk} BHK`, v: r.median, text: `${lakh(r.median)}${r.step ? ` · ${r.step.toFixed(1)}x` : ""}`, sub: `${inr(r.n)} listings` }))} />
          </Panel>
        ) : null}
        {econ.length >= 2 ? (
          <Panel id="d-type-premium" title="The same 2 BHK, by type of home" source={`Median asking price of a 2 BHK for sale by property type, each source, ${when}; types with 20+ listings. Different types sit on different land and floors; this compares asking levels only.`}
            takeaway={(() => { const apt = econ.find((t) => t.sub === "Apartment" && t.source === primary), fl = econ.find((t) => t.sub === "Builder Floor" && t.source === primary);
              return apt && fl ? <>On {portalLabel(primary)} a 2 BHK apartment asks <b>{(apt.sale / fl.sale).toFixed(1)}x</b> a 2 BHK builder floor ({lakh(apt.sale)} against {lakh(fl.sale)}).</> : <>Median asking prices of a 2 BHK range from <b>{lakh(Math.min(...econ.map((t) => t.sale)))}</b> to <b>{lakh(Math.max(...econ.map((t) => t.sale)))}</b> by type.</>; })()}>
            <HBars label="Median asking price of a 2 BHK by property type and source" color={C.teal} rows={[...econ].sort((a, b) => b.sale - a.sale).map((t) => ({ label: `${shortSub(t.sub)} · ${portalLabel(t.source)}`, v: t.sale, text: lakh(t.sale), color: pc(t.source), sub: `${inr(t.nSale)} listings` }))} />
          </Panel>
        ) : null}
        {spread.length >= 2 ? (
          <Panel id="d-spread" title="How long the expensive tail is" source={`90th over 10th percentile of apartment asking prices, each size and source, ${when}; sizes with 20+ listings. A wide spread means one median hides very different homes.`}
            takeaway={(() => { const top = [...spread].sort((a, b) => b.ratio - a.ratio)[0]; return <>The widest spread is <b>{top.ratio.toFixed(0)}x</b>: {top.bhk} BHK on {portalLabel(top.source)} runs from {lakh(top.lo)} to {lakh(top.hi)}.</>; })()}>
            <HBars label="Ratio of the 90th to the 10th percentile asking price, by size and source" color={C.indigo} rows={spread.map((x) => ({ label: `${x.bhk} BHK · ${portalLabel(x.source)}`, v: x.ratio, text: `${x.ratio.toFixed(1)}x`, color: pc(x.source), sub: `${lakh(x.lo)} to ${lakh(x.hi)} · ${inr(x.n)} listings` }))} />
          </Panel>
        ) : null}
      </Group>

      <Group id="city-psf" label="cpf-h" eyebrow="Price per sq ft" title={`What ${name}'s homes cost per sq ft`}>
        {pType.length >= 2 ? (
          <Panel id="d-psf-type" title="Price per sq ft, by type of home" source={`${dwhen}. Asking price over the listed area of for-sale homes; types with 20+ listings; listings without a plausible area (50 to 1,00,000 sq ft) are left out. A house or villa area can be its plot, so read those two as upper levels. Asking prices, not sale prices.`}
            takeaway={<><b>{pType[0].label}</b> asks <b>{rs(pType[0].median)}</b> per sq ft at the median, <b>{pType[pType.length - 1].label}</b> <b>{rs(pType[pType.length - 1].median)}</b>.</>}>
            <HBars label="Median asking price per sq ft by property type" color={C.teal} rows={pType.map((b) => ({ label: b.label, v: b.median, text: rs(b.median), sub: `${rs(b.lo)} to ${rs(b.hi)} · ${inr(b.n)} listings` }))} />
          </Panel>
        ) : null}
        {pBhk.length >= 2 ? (
          <Panel id="d-psf-bhk" title="Price per sq ft, by bedrooms" source={`${dwhen}. Median asking price per listed sq ft of apartments for sale; sizes with 20+ listings.`}
            takeaway={<>A <b>{pBhk[0].label}</b> asks <b>{rs(pBhk[0].median)}</b> per sq ft against <b>{rs(pBhk[pBhk.length - 1].median)}</b> for a {pBhk[pBhk.length - 1].label}.</>}>
            <HBars label="Median asking price per sq ft of an apartment by bedroom count" color={C.indigo} rows={pBhk.map((b) => ({ label: b.label, v: b.median, text: rs(b.median), sub: `${rs(b.lo)} to ${rs(b.hi)} · ${inr(b.n)} listings` }))} />
          </Panel>
        ) : null}
        {sBhk.length >= 2 ? (
          <Panel id="d-size" title="How big the homes are" source={`${dwhen}. Middle 80% of listed built-up area of apartments for sale, in sq ft, by bedroom count; sizes with 20+ listings. The area is as the source lists it.`}
            takeaway={<>A typical <b>{sBhk[0].label}</b> is listed at <b>{Math.round(sBhk[0].median).toLocaleString("en-IN")}</b> sq ft, a <b>{sBhk[sBhk.length - 1].label}</b> at <b>{Math.round(sBhk[sBhk.length - 1].median).toLocaleString("en-IN")}</b>.</>}>
            <RangeBars color={C.slate} label="Typical listed area of an apartment by bedroom count" axis={{ max: sizeAx.max, ticks: sizeAx.list }} rows={sBhk.map((b) => ({ label: b.label, lo: b.lo, hi: b.hi, lowText: `${Math.round(b.lo).toLocaleString("en-IN")} sq ft`, highText: `${Math.round(b.hi).toLocaleString("en-IN")} sq ft`, n: b.n }))} />
          </Panel>
        ) : null}
      </Group>

      <Group id="city-localities" label="cloc-h" eyebrow="Localities" title={`Where ${name}'s listings are`}>
        {locN.length >= 3 ? (
          <Panel id="d-loc-listings" title="Most listed localities" source={`${dwhen}. For-sale residential listings by locality as the source names it (spellings folded; entries that are not a locality are left out); ${inr(locTotal)} localities have 5+ listings. Listing records, not unique homes.`}
            takeaway={<><b>{tidyLocality(locN[0].locality)}</b> has the most for-sale listings: <b>{inr(locN[0].n)}</b>, median <b>{rs(locN[0].psf_median)}</b> per sq ft.</>}>
            <HBars label="For-sale listings by locality" color={C.teal} rows={locN.map((l) => ({ label: tidyLocality(l.locality), v: l.n, text: inr(l.n), sub: `median ${rs(l.psf_median)} per sq ft` }))} />
          </Panel>
        ) : null}
        {locP.length >= 3 && locSpread ? (
          <Panel id="d-loc-psf" title="Dearest localities per sq ft" source={`${dwhen}. Median asking price per listed sq ft of for-sale homes; localities with 15+ listings. Asking prices; a locality's listings may be a different mix of homes from another's.`}
            takeaway={<><b>{tidyLocality(locSpread.hi.locality)}</b> asks <b>{rs(locSpread.hi.psf_median)}</b> per sq ft, <b>{(locSpread.hi.psf_median / locSpread.lo.psf_median).toFixed(1)}x</b> the <b>{rs(locSpread.lo.psf_median)}</b> of {tidyLocality(locSpread.lo.locality)}.</>}>
            <HBars label="Median asking price per sq ft by locality, dearest first" color={C.amber} rows={locP.map((l) => ({ label: tidyLocality(l.locality), v: l.psf_median, text: rs(l.psf_median), sub: `${inr(l.n)} listings` }))} />
          </Panel>
        ) : null}
        {locDots.length >= 6 ? (() => {
          const xa = ticksFor(Math.max(...locDots.map((d) => d.x)), (v) => `${Math.round(v)}`, 4), ya = ticksFor(Math.max(...locDots.map((d) => d.y)), pc10, 4);
          const names = new Set([...[...locDots].sort((a, b) => b.y - a.y).slice(0, 3), ...[...locDots].sort((a, b) => b.x - a.x).slice(0, 2)].map((d) => d.label));
          return (
            <Panel id="d-loc-scatter" title="Price against supply, by locality" source={`${dwhen}. Each dot is a locality with 15+ for-sale listings: listings along the bottom, median asking price per sq ft up. Asking prices; listing records, not unique homes.`}
              takeaway={<>{locDots.length} localities: the dearest are not the most listed. Names are shown for the three dearest and the two most listed.</>}>
              <Scatter label="Median asking price per sq ft against listings, by locality" xTitle="for-sale listings" yTitle="₹ per sq ft" xTicks={xa.list} yTicks={ya.list}
                dots={locDots.map((d) => ({ label: d.label, x: d.x, y: d.y, r: d.n, tip: `${d.label}: ${rs(d.y)} per sq ft, ${inr(d.n)} listings`, show: names.has(d.label) }))} />
            </Panel>
          );
        })() : null}
      </Group>

      <Group id="city-returns" label="cr-h" eyebrow="Rent against price" title={`What ${name}'s rents return`}>
        {yl.length >= 2 ? (
          <Panel id="d-yield-bhk" span={2} title="What rent returns on price, by home size" source={`Median asking rent x 12 over median asking price, apartments, same source and same day (${when}); both sides need 20+ listings. Asking figures, not sale prices or achieved rents.`}
            takeaway={<>Gross asking yield runs from <b>{yLow.yld.toFixed(1)}%</b> ({yLow.bhk} BHK, {portalLabel(yLow.source)}) to <b>{yBest.yld.toFixed(1)}%</b> ({yBest.bhk} BHK, {portalLabel(yBest.source)}).</>}>
            <HBars label="Gross asking yield by home size and source" color={C.teal} rows={[...yl].sort((a, b) => a.bhk.localeCompare(b.bhk) || a.source.localeCompare(b.source)).map((r) => ({ label: `${r.bhk} BHK · ${portalLabel(r.source)}`, v: r.yld, text: `${r.yld.toFixed(1)}%`, color: r.source === primary ? C.teal : C.indigo, sub: `${rupeeShort(r.rent)}/mo ÷ ${rupeeShort(r.price)} · ${inr(r.nRent)} rent, ${inr(r.nSale)} sale listings` }))} />
          </Panel>
        ) : null}
        {econYield.length >= 2 ? (
          <Panel id="d-yield-type" title="Gross yield, 2 BHK, by type of home" source={`Median asking rent x 12 over median asking price of a 2 BHK, same source and day (${when}); both sides need 20+ listings. Asking figures, not achieved rents or prices.`}
            takeaway={(() => { const o = [...econYield].sort((a, b) => (b.yld as number) - (a.yld as number)); return <>From <b>{(o[o.length - 1].yld as number).toFixed(1)}%</b> ({o[o.length - 1].sub}, {portalLabel(o[o.length - 1].source)}) to <b>{(o[0].yld as number).toFixed(1)}%</b> ({o[0].sub}, {portalLabel(o[0].source)}).</>; })()}>
            <HBars label="Gross asking yield of a 2 BHK by property type and source" color={C.teal} rows={[...econYield].sort((a, b) => (b.yld as number) - (a.yld as number)).map((t) => ({ label: `${shortSub(t.sub)} · ${portalLabel(t.source)}`, v: t.yld as number, text: `${(t.yld as number).toFixed(1)}%`, color: pc(t.source), sub: `rent ${rentK(t.rent as number)}/mo · ${inr(t.nRent as number)} rent listings` }))} />
          </Panel>
        ) : null}
        {econYield.length >= 2 ? (
          <Panel id="d-years" title="Years of rent to equal the asking price" source={`Median asking price of a 2 BHK over a year of median asking rent, same source and day (${when}); both sides need 20+ listings. A yardstick of asking levels, not a payback forecast.`}
            takeaway={(() => { const o = [...econYield].sort((a, b) => (a.years as number) - (b.years as number)); return <>From <b>{(o[0].years as number).toFixed(0)}</b> years ({o[0].sub}, {portalLabel(o[0].source)}) to <b>{(o[o.length - 1].years as number).toFixed(0)}</b> years ({o[o.length - 1].sub}, {portalLabel(o[o.length - 1].source)}).</>; })()}>
            <HBars label="Years of asking rent in the asking price of a 2 BHK, by type and source" color={C.amber} rows={[...econYield].sort((a, b) => (a.years as number) - (b.years as number)).map((t) => ({ label: `${shortSub(t.sub)} · ${portalLabel(t.source)}`, v: t.years as number, text: `${(t.years as number).toFixed(0)} years`, color: pc(t.source) }))} />
          </Panel>
        ) : null}
      </Group>

      <Group id="city-buyers" label="cby-h" eyebrow="Sellers and stock" title={`Who is selling in ${name}`}>
        {sellerSale.length >= 2 || sellerRent.length >= 2 ? (
          <Panel id="d-seller" title="Owners and brokers" source={`${dports.map((x) => portalLabel(x)).join(" and ")}, captured ${dday}. Share of residential listings advertised by an owner or a broker, for sale and to rent, per source (sources differ a lot); counts are listing records. Seller identity is not stored, only this type.`}
            takeaway={(() => { const o = [...sellerSale, ...sellerRent].filter((x) => x.label === "Owner").sort((a, b) => b.share - a.share)[0]; return o ? <>Owners are up to <b>{Math.round(o.share * 100)}%</b> of {portalLabel(o.src)}&apos;s {sellerSale.includes(o) ? "for-sale" : "rental"} listings; the rest come from brokers.</> : <>Brokers advertise most listings.</>; })()}>
            <HBars label="Share of listings by seller type, source and transaction" color={C.teal} rows={[...sellerSale.map((x) => ({ label: `${x.label} · sale · ${portalLabel(x.src).replace("Source ", "")}`, v: x.share, text: `${Math.round(x.share * 100)}%`, color: pc(x.src), sub: `${portalLabel(x.src)}, ${inr(x.n)} listings` })), ...sellerRent.map((x) => ({ label: `${x.label} · rent · ${portalLabel(x.src).replace("Source ", "")}`, v: x.share, text: `${Math.round(x.share * 100)}%`, color: pc(x.src), sub: `${portalLabel(x.src)}, ${inr(x.n)} listings` }))]} />
          </Panel>
        ) : null}
        {natureMix.length >= 2 || possMix.length >= 2 ? (
          <Panel id="d-nature" title="Resale or new, ready or under construction" source={`${dports.map((x) => portalLabel(x)).join(" and ")}, captured ${dday}. For-sale residential listings by what each source states: resale or new property, and ready to move or under construction (possession wording normalised; unstated values left out). One source lists almost only resale.`}
            takeaway={(() => { const n = natureMix.filter((x) => x.label === "New Property").sort((a, b) => b.share - a.share)[0], u = possMix.filter((x) => x.label === "Under construction").sort((a, b) => b.share - a.share)[0]; return n || u ? <>{n ? <>New property is up to <b>{Math.round(n.share * 100)}%</b> of {portalLabel(n.src)}&apos;s listings</> : null}{n && u ? ", " : null}{u ? <>under construction up to <b>{Math.round(u.share * 100)}%</b> ({portalLabel(u.src)})</> : null}.</> : <>Almost all for-sale listings are resale and ready to move.</>; })()}>
            <HBars label="Share of for-sale listings by resale or new and by possession, per source" color={C.indigo} rows={[...natureMix.map((x) => ({ label: `${x.label} · ${portalLabel(x.src).replace("Source ", "")}`, v: x.share, text: `${Math.round(x.share * 100)}%`, color: pc(x.src), sub: `${portalLabel(x.src)}, ${inr(x.n)} listings` })), ...possMix.map((x) => ({ label: `${x.label} · ${portalLabel(x.src).replace("Source ", "")}`, v: x.share, text: `${Math.round(x.share * 100)}%`, color: pc(x.src), sub: `${portalLabel(x.src)}, ${inr(x.n)} listings` }))]} />
          </Panel>
        ) : null}
        {furn.length >= 2 ? (
          <Panel id="d-furnish" title="What furnishing adds to the rent" source={`${dwhen}. Median asking rent per month of a 2 BHK apartment by furnishing, 10+ listings each; the premium is against unfurnished where that row exists. Asking rents, not achieved.`}
            takeaway={(() => { const t = [...furn].filter((x) => x.premium != null).sort((a, b) => (b.premium as number) - (a.premium as number))[0]; return t ? <>A <b>{t.label.toLowerCase()}</b> 2 BHK asks <b>{Math.round((t.premium as number) * 100)}%</b> more than an unfurnished one ({rs(t.median)} a month).</> : <>Median asking rents by furnishing.</>; })()}>
            <HBars label="Median asking rent of a 2 BHK apartment by furnishing" color={C.coral} rows={furn.map((x) => ({ label: x.label, v: x.median, text: `${rs(x.median)}/mo`, sub: `${inr(x.n)} listings${x.premium != null ? ` · ${x.premium >= 0 ? "+" : "−"}${Math.abs(Math.round(x.premium * 100))}% vs unfurnished` : ""}` }))} />
          </Panel>
        ) : null}
      </Group>

      <Group id="city-price-insights" label="cpi-h" eyebrow="Sources and other stock" title={`How ${name}'s sources and other stock differ`}>
        {gap.length >= 2 ? (
          <Panel id="d-portal-gap" title="Where the two sources differ" source={`Second source's median asking against the first's, apartments, same size, ${when}; both need 30+ listings. The sources list different stock, so a gap is not an error in either.`}
            takeaway={<>{portalLabel(second)} asks <b>{Math.abs(Math.round(gap[0].pct))}% {gap[0].pct >= 0 ? "above" : "below"}</b> {portalLabel(primary)} for a {gap[0].bhk} BHK {gap[0].tx === "Sale" ? "to buy" : "to rent"}; the gaps run from <b>{Math.round(Math.min(...gap.map((g) => g.pct)))}%</b> to <b>{Math.round(Math.max(...gap.map((g) => g.pct)))}%</b> across {gap.length} comparisons.</>}>
            <HBars label={`${portalLabel(second)} median against ${portalLabel(primary)} median, by size`} color={C.slate} rows={gap.map((g) => ({ label: `${g.bhk} BHK ${g.tx === "Sale" ? "buy" : "rent"}`, v: Math.abs(g.pct) + 0.01, text: `${g.pct >= 0 ? "+" : "−"}${Math.abs(g.pct).toFixed(0)}%`, color: g.pct >= 0 ? C.coral : C.teal, sub: `${rupeeShort(g.a)} vs ${rupeeShort(g.b)}` }))} />
          </Panel>
        ) : null}
        {gapType.length >= 2 ? (
          <Panel id="d-gap-type" title="Where the sources differ, by type" source={`${portalLabel(second)}'s median asking price of a 2 BHK for sale against ${portalLabel(primary)}'s, by property type, ${when}; both need 30+ listings. The sources list different stock, so a gap is not a price difference.`}
            takeaway={(() => { const t = [...gapType].sort((a, b) => Math.abs(b.pct) - Math.abs(a.pct))[0]; return <>The largest gap is <b>{signed(t.pct)}</b> for a 2 BHK {t.sub.toLowerCase()} ({lakh(t.b)} against {lakh(t.a)}).</>; })()}>
            <HBars label="Second source's median 2 BHK asking price against the first's, by type" color={C.slate} rows={gapType.map((t) => ({ label: t.sub, v: Math.abs(t.pct) + 0.01, text: signed(t.pct), sub: `${inr(t.nA)} and ${inr(t.nB)} listings` }))} />
          </Panel>
        ) : null}
        {comm.length >= 1 ? (
          <Panel id="d-commercial-city" title="Commercial asking, by type" source={`${portalLabel(primary)} commercial listings, ${when}; middle 80% of asking prices (sale, total) or rents (per month); types with 10+ listings.`}
            takeaway={<>{commTop.label} ({commTop.tx === "Sale" ? "for sale" : "to rent"}) has the most listings here: <b>{inr(commTop.n)}</b>, median <b>{rupeeShort(commTop.median)}</b>{commTop.tx === "Rent" ? " a month" : ""}.</>}>
            {commSale.length ? <RangeBars color={C.teal} label="Typical commercial asking price to buy, by type" axis={{ max: saleAx.max, ticks: saleAx.list }} rows={commSale.map((b) => ({ label: `${b.label} · buy`, lo: b.low, hi: b.high, lowText: rupeeShort(b.low), highText: rupeeShort(b.high), n: b.n }))} /> : null}
            {commRent.length ? <RangeBars color={C.coral} label="Typical commercial asking rent per month, by type" axis={{ max: rentAx.max, ticks: rentAx.list }} rows={commRent.map((b) => ({ label: `${b.label} · rent`, lo: b.low, hi: b.high, lowText: `${rupeeShort(b.low)}/mo`, highText: `${rupeeShort(b.high)}/mo`, n: b.n }))} /> : null}
          </Panel>
        ) : null}
        {other.length >= 1 ? (
          <Panel id="d-otherstock" title="PG, plots and penthouses" source={`Median asking figure with 10+ listings per source, ${when}. PG and hostel are rents per month; plots and penthouses are for-sale asking prices. Plot size and location vary widely, so read these as levels, not a price per area.`}
            takeaway={(() => { const t = [...other].sort((a, b) => b.n - a.n)[0]; return <>{t.label} on {portalLabel(t.source)} has the most listings here: <b>{inr(t.n)}</b>, median <b>{t.tx === "Rent" ? `${rentK(t.median)} a month` : lakh(t.median)}</b>.</>; })()}>
            {other.filter((o) => o.tx === "Rent").length ? <HBars label="Median asking rent per month, PG and hostel" color={C.coral} rows={other.filter((o) => o.tx === "Rent").map((o) => ({ label: `${o.label} · ${portalLabel(o.source)}`, v: o.median, text: `${rentK(o.median)}/mo`, color: pc(o.source), sub: `${inr(o.n)} listings · ${rentK(o.lo)} to ${rentK(o.hi)}` }))} /> : null}
            {other.filter((o) => o.tx === "Sale").length ? <HBars label="Median asking price, plots and penthouses" color={C.teal} rows={other.filter((o) => o.tx === "Sale").map((o) => ({ label: `${o.label} · ${portalLabel(o.source)}`, v: o.median, text: lakh(o.median), color: pc(o.source), sub: `${inr(o.n)} listings · ${lakh(o.lo)} to ${lakh(o.hi)}` }))} /> : null}
          </Panel>
        ) : null}
      </Group>

      <Group id="city-compare" label="cc-h" eyebrow="Across cities" title={`How ${name} compares`}>
        {buy ? (
          <Panel id="d-compare-buy" title="2 BHK apartment, asking price to buy" source={`${portalLabel(buy.source)}, median asking price, apartments with 2 bedrooms, newest capture of each city (${[...new Set(buy.rows.map((r) => r.asOf))].sort().map(dmy).join(" and ")}); cities with 30+ such listings. Same source in every row.`}
            takeaway={<>{name} ranks <b>{buy.rows.findIndex((r) => r.self) + 1} of {buy.rows.length}</b> cities at <b>{rupeeShort(buy.rows.find((r) => r.self)!.value)}</b>; the highest is <b>{buy.rows[0].city}</b> at {rupeeShort(buy.rows[0].value)}.</>}>
            <HBars label="Median asking price of a 2 BHK apartment by city" color={C.slate} rows={buy.rows.map((r) => ({ label: r.city, v: r.value, text: rupeeShort(r.value), color: r.self ? C.amber : C.slate, sub: `${inr(r.n)} listings` }))} />
          </Panel>
        ) : null}
        {rent ? (
          <Panel id="d-compare-rent" title="2 BHK apartment, asking rent per month" source={`${portalLabel(rent.source)}, median asking rent, apartments with 2 bedrooms, newest capture of each city; cities with 30+ such listings. Same source in every row.`}
            takeaway={<>{name} ranks <b>{rent.rows.findIndex((r) => r.self) + 1} of {rent.rows.length}</b> cities at <b>{rupeeShort(rent.rows.find((r) => r.self)!.value)}</b> a month; the highest is <b>{rent.rows[0].city}</b> at {rupeeShort(rent.rows[0].value)}.</>}>
            <HBars label="Median asking rent of a 2 BHK apartment by city" color={C.coral} rows={rent.rows.map((r) => ({ label: r.city, v: r.value, text: `${rupeeShort(r.value)}/mo`, color: r.self ? C.amber : C.coral, sub: `${inr(r.n)} listings` }))} />
          </Panel>
        ) : null}
        {yieldPeers ? (
          <Panel id="d-compare-yield" title="2 BHK apartment, gross asking yield" source={`${portalLabel(yieldPeers.source)}, median asking rent x 12 over median asking price, apartments with 2 bedrooms, newest capture of each city; cities with 30+ such sale and rent listings. Asking figures, not achieved.`}
            takeaway={<>{name} ranks <b>{yieldPeers.rows.findIndex((r) => r.self) + 1} of {yieldPeers.rows.length}</b> cities at <b>{yieldPeers.rows.find((r) => r.self)!.value.toFixed(1)}%</b>; the highest is <b>{yieldPeers.rows[0].city}</b> at {yieldPeers.rows[0].value.toFixed(1)}%.</>}>
            <HBars label="Gross asking yield of a 2 BHK apartment by city" color={C.teal} rows={yieldPeers.rows.map((r) => ({ label: r.city, v: r.value, text: `${r.value.toFixed(1)}%`, color: r.self ? C.amber : C.teal, sub: `${inr(r.n)} listings` }))} />
          </Panel>
        ) : null}
        {rbi.length >= 3 ? (
          <Panel id="d-index-city" title="Price direction: official indices" source="RBI house price index (registered deals, quarterly) and NHB RESIDEX (lender valuations). Different bases: read direction, not level."
            takeaway={<>RBI index <b>{rbiLast.value.toFixed(1)}</b>{peak && peak.fromPeakPct < -1 ? <>, {Math.abs(peak.fromPeakPct).toFixed(0)}% below its {label(peak.period)} high of {peak.peak.toFixed(1)}</> : null} ({rbiLast.yoy_pct != null ? pct(rbiLast.yoy_pct) : "no yearly change"}){nhbLast ? <>; NHB RESIDEX <b>{nhbLast.value.toFixed(1)}</b> ({nhbLast.yoy_pct != null ? pct(nhbLast.yoy_pct) : "no yearly change"})</> : null}.</>}>
            <div className="rg-pair">
            <Lines label="RBI house price index" series={[{ name: "RBI HPI", color: C.indigo, pts: rbi.map((x) => ({ x: label(x.period), v: x.value })) }]} />
            {nhb.length >= 3 ? <Lines label="NHB RESIDEX" series={[{ name: "NHB RESIDEX", color: C.deep, pts: nhb.map((x) => ({ x: label(x.period), v: x.value })) }]} /> : null}
            </div>
          </Panel>
        ) : null}
      </Group>

      {rates ? <MarketRatesGroup name={name} data={rates} /> : null}

      {context ? <CityContextGroup name={name} stateName={stateName ?? ""} context={context} /> : null}

      <Group id="city-data-quality" label="cdq-h" eyebrow="About this data" title="How much of each delivery was usable">
        {q.length >= 1 ? (
          <Panel id="d-quality" span={3} title="Usable share of delivered rows" source={`Rows delivered by each source on its latest capture against rows that passed the checks (sale prices under ₹1 lakh, rents under ₹1,000 and anything over ₹500 crore are excluded as data errors). Excluded rows are counted, never deleted.`}
            takeaway={<><b>{Math.round((q.reduce((a, x) => a + x.used, 0) / q.reduce((a, x) => a + x.total, 0)) * 100)}%</b> of {inr(q.reduce((a, x) => a + x.total, 0))} delivered rows were usable.</>}>
            <HBars label="Share of delivered rows that were usable, by source and transaction" color={C.teal} rows={q.map((x) => ({ label: `${portalLabel(x.source)} · ${x.tx === "Sale" ? "buy" : "rent"}`, v: x.used / x.total, text: `${Math.round((x.used / x.total) * 100)}%`, sub: `${inr(x.used)} of ${inr(x.total)} · ${inr(x.oob)} out of bounds, ${inr(x.invalid)} unreadable` }))} />
          </Panel>
        ) : null}
      </Group>

      {reference ? (
        <section id="city-reference" className="dash" aria-labelledby="cref-h">
          <div className="b-w">
            <header className="dash-hd"><span className="b-e" style={{ color: "var(--k-text-5EDCCB)" }}>Reference</span><h2 id="cref-h" className="b-h">{name}: every asking range by home size</h2></header>
            {reference}
          </div>
        </section>
      ) : null}

      <DataCoverage name={name} missing={missing} />
    </>
  );
}
