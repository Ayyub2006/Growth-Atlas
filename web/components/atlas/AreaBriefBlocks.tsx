/* Bopal pilot, "area decision brief" blocks (Nash 2026-11-27). Every figure is written next to its chart; every block says its scope and source.
   Sources are combined, never blended: listing sources (asking prices), GujRERA (registered supply), RBI / NHB (city indices), planning notices.
   Not investment advice: signals a buyer or investor can check, each with its number. */
import type React from "react";
import Link from "next/link";
import RangeChart from "@/components/report/RangeChart";
import IndexLine from "@/components/report/IndexLine";
import ReportBlock, { H } from "@/components/report/ReportBlock";
import type { IndexNumber, LocalityPage, MarketCard, PlanningNotice } from "@/lib/api";
import { developmentWindows, indexChange, rangeRows, rentToPrice, type RangeRow } from "@/lib/boards/area-brief";
import { noticeTitle, type UnitSupplyView } from "@/lib/boards/supply";
import { dmy, inr, pct, rupeeShort } from "@/lib/format";

const rs = (v: number) => `₹${inr(v)}`;
const when = (cards: MarketCard[]) => cards.map((c) => c.price_as_of).filter((x): x is string => !!x).sort().pop() ?? null;
const sumN = (rows: RangeRow[]) => rows.reduce((a, r) => a + r.n, 0);

/** Left column of the price row: SEPARATE charts for residential buy, residential rent, commercial rent and price per sq ft, numbers on each. */
function priceData(cards: MarketCard[]) {
  const asOf = when(cards);
  const buy = rangeRows(cards, "sale", "residential", ["flat", "house", "plot"], "total");
  const rent = rangeRows(cards, "rent", "residential", ["flat", "house"], "per_month");
  const office = rangeRows(cards, "rent", "commercial", ["office", "shop"], "per_month");
  const officeBuy = rangeRows(cards, "sale", "commercial", ["office", "shop"], "total");
  const carpet = rangeRows(cards, "sale", "residential", ["flat"], "per_sqft", "carpet").map((r) => ({ ...r, label: "Flat · carpet area" }));
  const sbua = rangeRows(cards, "sale", "residential", ["flat"], "per_sqft", "super_built_up").map((r) => ({ ...r, label: "Flat · super built-up area" }));
  const psf = [...carpet, ...sbua];
  const b = (rows: RangeRow[], measure: string) => ({ kind: "listings" as const, n: sumN(rows), measure, asOf });
  return { buy, rent, office, officeBuy, carpet, sbua, psf, b };
}

/** Left column of the price row: SEPARATE charts for residential buy and residential rent, numbers on each. */
export function PriceCharts({ cards, name }: { cards: MarketCard[]; name: string }) {
  const { buy, rent, b } = priceData(cards);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "20px", minWidth: 0 }}>
      <RangeChart id="p-buy" title={`Residential · buy in ${name}`} takeaway={buy[0] ? `Flats: typical ${rupeeShort(buy[0].tl ?? buy[0].low)} – ${rupeeShort(buy[0].th ?? buy[0].high)} from ${buy[0].n} asking listings.` : undefined}
        rows={buy} fmt={rupeeShort} unitNote="Asking price of the whole home, in rupees. Each row is on its own scale: compare the written figures, not the bar lengths. Thick bar = middle 80% of listings; thin line = full observed range." basis={b(buy, "asking prices, whole home")} />
      <RangeChart id="p-rent" title={`Residential · rent per month in ${name}`} takeaway={rent[0] ? `Flats: typical ${rs(rent[0].tl ?? rent[0].low)} – ${rs(rent[0].th ?? rent[0].high)} a month from ${rent[0].n} listings.` : undefined}
        rows={rent} fmt={rs} color="#F0825A" soft="#8A4A33" unitNote="Asking rent per month, in rupees. Each row is on its own scale." basis={b(rent, "asking rent per month")} />
    </div>
  );
}

/** All four price charts as direct children (a city page lays them in its own grid): residential buy, residential rent, commercial, price per sq ft. */
export function PriceChartsAll({ cards, name }: { cards: MarketCard[]; name: string }) {
  const { buy, rent, b } = priceData(cards);
  return (
    <>
      <RangeChart id="p-buy" title={`Residential · buy in ${name}`} takeaway={buy[0] ? `Flats: typical ${rupeeShort(buy[0].tl ?? buy[0].low)} – ${rupeeShort(buy[0].th ?? buy[0].high)} from ${inr(buy[0].n)} asking listings.` : undefined}
        rows={buy} fmt={rupeeShort} unitNote="Asking price of the whole home, in rupees. Each row is on its own scale: compare the written figures, not the bar lengths. Thick bar = middle 80% of listings; thin line = full observed range." basis={b(buy, "asking prices, whole home")} />
      <RangeChart id="p-rent" title={`Residential · rent per month in ${name}`} takeaway={rent[0] ? `Flats: typical ${rs(rent[0].tl ?? rent[0].low)} – ${rs(rent[0].th ?? rent[0].high)} a month from ${inr(rent[0].n)} listings.` : undefined}
        rows={rent} fmt={rs} color="#F0825A" soft="#8A4A33" unitNote="Asking rent per month, in rupees. Each row is on its own scale." basis={b(rent, "asking rent per month")} />
      <PriceChartsMore cards={cards} name={name} />
    </>
  );
}

/** Two columns that end at about the same height: the charts are dealt, tallest first, each to the shorter column (weight = rows drawn plus a
 *  fixed head and footer), so no block leaves an empty corner. Weight is the only thing that moves a chart between the sides. */
export function PriceChartsColumns({ cards, name }: { cards: MarketCard[]; name: string }) {
  const { buy, rent, office, officeBuy, carpet, sbua, psf, b } = priceData(cards);
  const col = { display: "flex", flexDirection: "column", gap: "8px", minWidth: 0 } as const;
  const charts: { w: number; node: React.ReactNode }[] = [
    { w: buy.length, node: <RangeChart key="p-buy" id="p-buy" title={`Residential · buy in ${name}`} takeaway={buy[0] ? `Flats: typical ${rupeeShort(buy[0].tl ?? buy[0].low)} – ${rupeeShort(buy[0].th ?? buy[0].high)} from ${inr(buy[0].n)} asking listings.` : undefined} rows={buy} fmt={rupeeShort} unitNote="Asking price of the whole home, in rupees. Each row is on its own scale: compare the written figures, not the bar lengths. Thick bar = middle 80% of listings; thin line = full observed range." basis={b(buy, "asking prices, whole home")} /> },
    { w: office.length, node: <RangeChart key="p-commercial" id="p-commercial" title={`Commercial · rent per month in ${name}`} takeaway={office[0] ? `Offices: typical ${rs(office[0].tl ?? office[0].low)} – ${rs(office[0].th ?? office[0].high)} a month from ${inr(office[0].n)} listings.` : undefined} rows={office} fmt={rs} color="#9A9DFF" soft="#5B5FB8" unitNote="Commercial asking rents per month in rupees. Residential and commercial are never mixed." basis={b(office, "asking rent per month, commercial")} /> },
    { w: officeBuy.length, node: <RangeChart key="p-commercial-sale" id="p-commercial-sale" title={`Commercial · for sale in ${name}`} takeaway={officeBuy[0] ? `${officeBuy[0].label}: typical ${rupeeShort(officeBuy[0].tl ?? officeBuy[0].low)} – ${rupeeShort(officeBuy[0].th ?? officeBuy[0].high)} from ${inr(officeBuy[0].n)} listings.` : undefined} rows={officeBuy} fmt={rupeeShort} color="#9A9DFF" soft="#5B5FB8" unitNote="Asking price of the whole unit, in rupees." basis={b(officeBuy, "asking prices, commercial for sale")} /> },
    { w: rent.length, node: <RangeChart key="p-rent" id="p-rent" title={`Residential · rent per month in ${name}`} takeaway={rent[0] ? `Flats: typical ${rs(rent[0].tl ?? rent[0].low)} – ${rs(rent[0].th ?? rent[0].high)} a month from ${inr(rent[0].n)} listings.` : undefined} rows={rent} fmt={rs} color="#F0825A" soft="#8A4A33" unitNote="Asking rent per month, in rupees. Each row is on its own scale." basis={b(rent, "asking rent per month")} /> },
    { w: psf.length + 1, node: <RangeChart key="p-psf" id="p-psf" title="Price per sq ft · buy (flats)" takeaway={carpet[0] && sbua[0] ? `Carpet and super built-up are different measures: typical ${rs(carpet[0].tl ?? carpet[0].low)}–${rs(carpet[0].th ?? carpet[0].high)} on carpet, ${rs(sbua[0].tl ?? sbua[0].low)}–${rs(sbua[0].th ?? sbua[0].high)} on super built-up.` : undefined} rows={psf} fmt={rs} scale="shared" color="#FFC857" soft="#8A6A1F" unitNote="Rupees per square foot. Carpet and super built-up are kept apart and never converted; both share one axis so you can read the gap." basis={b(psf, "asking price per sq ft")} /> },
  ].map((c) => ({ ...c, w: c.w + 4 }));
  const sides: React.ReactNode[][] = [[], []];
  const load = [0, 0];
  for (const c of [...charts].sort((x, y) => y.w - x.w)) {
    const k = load[0] <= load[1] ? 0 : 1;
    sides[k].push(c.node);
    load[k] += c.w;
  }
  return (
    <>
      <div style={col}>{sides[0]}</div>
      <div style={col}>{sides[1]}</div>
    </>
  );
}

/** The rest of the price evidence, as separate cards in the next row: commercial, and price per sq ft (carpet and super built-up kept apart). */
export function PriceChartsMore({ cards, name }: { cards: MarketCard[]; name: string }) {
  const { office, officeBuy, carpet, sbua, psf, b } = priceData(cards);
  return (
    <>
      <div style={{ order: 0, display: "flex", flexDirection: "column" }}><RangeChart id="p-commercial" title={`Commercial · rent per month in ${name}`} takeaway={office[0] ? `Offices: typical ${rs(office[0].tl ?? office[0].low)} – ${rs(office[0].th ?? office[0].high)} a month from ${inr(office[0].n)} listings.` : undefined}
        rows={office} fmt={rs} color="#9A9DFF" soft="#5B5FB8" unitNote="Commercial asking rents per month in rupees. Residential and commercial are never mixed." basis={b(office, "asking rent per month, commercial")} /></div>
      {officeBuy.length > 0 && <div style={{ order: 1, display: "flex", flexDirection: "column" }}><RangeChart id="p-commercial-sale" title={`Commercial · for sale in ${name}`} takeaway={`${officeBuy[0].label}: typical ${rupeeShort(officeBuy[0].tl ?? officeBuy[0].low)} – ${rupeeShort(officeBuy[0].th ?? officeBuy[0].high)} from ${inr(officeBuy[0].n)} listings.`}
        rows={officeBuy} fmt={rupeeShort} color="#9A9DFF" soft="#5B5FB8" unitNote="Asking price of the whole unit, in rupees." basis={b(officeBuy, "asking prices, commercial for sale")} /></div>}
      <div style={{ order: 2, display: "flex", flexDirection: "column" }}><RangeChart id="p-psf" title="Price per sq ft · buy (flats)" takeaway={carpet[0] && sbua[0] ? `Carpet and super built-up are different measures: typical ${rs(carpet[0].tl ?? carpet[0].low)}–${rs(carpet[0].th ?? carpet[0].high)} on carpet, ${rs(sbua[0].tl ?? sbua[0].low)}–${rs(sbua[0].th ?? sbua[0].high)} on super built-up.` : undefined}
        rows={psf} fmt={rs} scale="shared" color="#FFC857" soft="#8A6A1F" unitNote="Rupees per square foot. Carpet and super built-up are kept apart and never converted; both share one axis so you can read the gap." basis={b(psf, "asking price per sq ft")} /></div>
    </>
  );
}

/** Older range next to today's asking, per sq ft, one axis, numbers on both. Containment is stated; no percentage is invented across unlike measures. */
export function OlderVsNow({ cards, older }: { cards: MarketCard[]; older: { low: number; high: number } | null }) {
  const carpet = rangeRows(cards, "sale", "residential", ["flat"], "per_sqft", "carpet").map((r) => ({ ...r, label: "Today · carpet area" }));
  const sbua = rangeRows(cards, "sale", "residential", ["flat"], "per_sqft", "super_built_up").map((r) => ({ ...r, label: "Today · super built-up" }));
  if (!older && carpet.length + sbua.length === 0) return null;
  const rows: RangeRow[] = [...(older ? [{ label: "Older range · date not stated", n: 0, low: older.low, high: older.high, tl: null, th: null, asOf: null }] : []), ...carpet, ...sbua];
  const now = carpet[0] ?? sbua[0];
  const take = older && now
    ? `Today's typical band ${rs(now.tl ?? now.low)}–${rs(now.th ?? now.high)} per sq ft; the older range was ${rs(older.low)}–${rs(older.high)}. ${now.high > older.high ? `The highest asking today (${rs(now.high)}) is above the older maximum.` : "Today's highest asking is within the older range."}`
    : undefined;
  return (
    <RangeChart id="p-older-new" title="Older vs today's flat asking, per sq ft" takeaway={take} rows={rows} fmt={rs} scale="shared" color="#2FC4B5" soft="#5B7389"
      unitNote="Collection date unavailable. Shown for context and never merged into today's range. The older range has no stated area measure either, so only ranges are compared, never a percentage change. Today's rows are listings collected in November 2026."
      basis={{ kind: "listings", n: sumN(rows), measure: "asking price per sq ft: older range (no date) vs current listings", asOf: when(cards) }} />
  );
}

/** The closest public trend for an area: the CITY index, said plainly, with 1 / 3 / 5 year changes and the numbers. */
export function CityIndexCard({ city, area, rbi, nhb }: { city: string; area: string; rbi: IndexNumber[]; nhb: IndexNumber[] }) {
  const series = ([["RBI house price index", rbi], ["NHB RESIDEX", nhb]] as const).filter(([, p]) => p.length > 0);
  if (series.length === 0) return null;
  const isCity = area === city; // on the city page the series IS the page's own scope
  return (
    <ReportBlock id="p-city-index" title={isCity ? `Which way are ${city} prices moving?` : `${city} city price index: the nearest public trend for ${area}`} takeaway={isCity ? "Two different city indices, kept apart: registered deals (RBI) and lender valuations (NHB). A direction, not rupees per sq ft." : `${area} has no published area-level index, so this is the whole-city series. It is a direction, not an ${area} price.`}
      basis={{ kind: "index", source: "RBI house price index (registered deals) and NHB RESIDEX (lender valuations), kept apart", period: `${series[0][1][series[0][1].length - 1].period}`, coverage: isCity ? `city level (${city})` : `city level (${city}), not ${area}` }}
      table={<div style={{ overflowX: "auto", maxWidth: "100%" }}><table style={{ width: "100%", minWidth: "320px", borderCollapse: "collapse", fontSize: "13px" }}><thead><tr><th style={{ textAlign: "left" }}>Series</th><th style={{ textAlign: "left" }}>1 year</th><th style={{ textAlign: "left" }}>3 years</th><th style={{ textAlign: "left" }}>5 years</th></tr></thead><tbody>{series.map(([t, p]) => <tr key={t}><td>{t}</td>{[1, 3, 5].map((y) => { const c = indexChange(p, y); return <td key={y}>{c.pct != null ? pct(c.pct) : c.note}</td>; })}</tr>)}</tbody></table></div>}>
      <div style={{ display: "grid", gap: "20px", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 300px), 1fr))" }}>
        {series.map(([t, p]) => (
          <div key={t} style={{ display: "grid", gap: "6px" }}>
            <b style={{ fontSize: "14px" }}>{t}</b>
            <IndexLine title={`${t}, ${city}`} pts={p} />
            <div style={{ display: "flex", flexWrap: "wrap", gap: "4px 14px", fontSize: "13px", fontVariantNumeric: "tabular-nums" }}>
              {[1, 3, 5, 10].map((y) => { const c = indexChange(p, y); return <span key={y}><span style={{ color: "var(--k-text-A9B8C8)" }}>{y} yr </span><b>{c.pct != null ? pct(c.pct) : "n/a"}</b>{c.pct == null && c.note ? <span style={{ color: "var(--k-text-A9B8C8)" }}> ({c.note})</span> : null}</span>; })}
            </div>
          </div>
        ))}
      </div>
    </ReportBlock>
  );
}

/** How the area has developed over 1 / 3 / 5 / 10 years: from the register (declared starts and completions), plus the city index where the series is long enough. */
export function DevelopmentWindows({ loc, rbi, now = new Date().getFullYear(), scope }: { loc: LocalityPage; rbi: IndexNumber[]; now?: number; scope?: string }) {
  const where = scope ?? loc.name; // a city page passes "Ahmedabad district": the whole register, not one area
  const w = developmentWindows(loc.supply_by_start_year, loc.supply_by_completion_year, now);
  const maxStarted = Math.max(1, ...w.map((x) => x.started));
  const date = dmy(loc.rera_as_of ?? loc.supply.projects.as_of ?? null);
  return (
    <section id="development" style={{ padding: "48px 0 0" }} aria-labelledby="dev-h">
      <div className="b-w" style={{ display: "grid", gap: "16px" }}>
        <div>
          <span className="b-e" style={{ color: "var(--k-text-5EDCCB)" }}>Development · GujRERA register + city index</span>
          <h2 id="dev-h" className="b-h" style={{ fontSize: "34px", fontWeight: 700, marginTop: "6px" }}>How has {where} developed over 1, 3, 5 and 10 years?</h2>
          <p className="b-src" style={{ margin: "6px 0 0" }}>Registered supply in {where} by declared start year (calendar windows ending {now}), and the {loc.city} city price index. Declared dates are plans in the register, not delivery. Prices have no {where}-level history: asking-price collection began in November 2026.</p>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 230px), 1fr))", gap: "16px" }}>
          {w.map((x) => {
            const c = indexChange(rbi, x.years);
            return (
              <div key={x.years} className="b-c" data-window={x.years} style={{ display: "grid", gap: "10px", alignContent: "start" }}>
                <div className="b-h" style={{ fontSize: "20px", fontWeight: 700 }}>Last {x.years} {x.years === 1 ? "year" : "years"} <span style={{ fontSize: "13px", fontWeight: 600, color: "var(--k-text-A9B8C8)" }}>({x.from === x.to ? x.to : `${x.from}–${x.to}`})</span></div>
                <div>
                  <b className="b-h" style={{ fontSize: "30px", fontVariantNumeric: "tabular-nums" }}>{x.started}</b> <span style={{ fontSize: "13px" }}>projects declared a start</span>
                  <div aria-hidden="true" data-tip={`${x.started} of the ${x.stockNow} registered projects declared a start in ${x.from === x.to ? x.to : `${x.from}–${x.to}`}; the longest window is the full bar`} style={{ height: "8px", borderRadius: "4px", background: "var(--k-bg-1E5E5C)", marginTop: "6px" }}><div style={{ height: "8px", borderRadius: "4px", width: `${(x.started / maxStarted) * 100}%`, background: "var(--k-bg-2FC4B5)" }} /></div>
                </div>
                <div style={{ fontSize: "13px" }}>Registered projects: <b>{x.stockThen}</b> before this window → <b>{x.stockNow}</b> now{x.stockThen > 0 ? <> (<b>{(x.stockNow / x.stockThen).toFixed(1)}×</b>)</> : null}</div>
                <div style={{ fontSize: "13px" }}><b>{x.declaredDone}</b> projects declared a completion date in the window (a plan, not delivery)</div>
                <div style={{ fontSize: "13px", borderTop: "1px solid var(--k-border-1A2B42)", paddingTop: "8px" }}>{loc.city} price index (RBI): <b>{c.pct != null ? pct(c.pct) : "not available"}</b>{c.pct == null && c.note ? <span style={{ color: "var(--k-text-A9B8C8)" }}> ({c.note})</span> : null}</div>
              </div>
            );
          })}
        </div>
        <p className="b-src" data-basis="" style={{ margin: 0 }}>Matched projects: {inr(loc.supply.projects.value ?? 0)} · by declared start and completion year · {date}. City index: RBI house price index, {loc.city}, quarterly, city level.</p>
      </div>
    </section>
  );
}

export type SignalInput = { loc: LocalityPage; cards: MarketCard[]; cityCards: MarketCard[]; units: UnitSupplyView | null; now?: number };
const pick = (cards: MarketCard[], l: "sale" | "rent", seg: "residential" | "commercial", p: string) => cards.find((c) => c.listing_type === l && c.segment === seg && c.ptype === p && c.area_basis === "unknown" && (c.price_unit === "total" || c.price_unit === "per_month")) ?? null;

/** "Why buyers look at this area": signals each with a number, a scope and a source. Not advice. */
export function Signals({ loc, cards, cityCards, units, now = new Date().getFullYear(), scope }: SignalInput & { scope?: string }) {
  const where = scope ?? loc.name;
  const n = loc.supply.projects.value ?? 0;
  const future = loc.supply_by_completion_year.filter((y) => Number(y.key) >= now).reduce((a, y) => a + y.projects, 0);
  const dated = loc.supply_by_completion_year.reduce((a, y) => a + y.projects, 0);
  const buy = pick(cards, "sale", "residential", "flat"), rent = pick(cards, "rent", "residential", "flat"), cbuy = pick(cityCards, "sale", "residential", "flat");
  const ratio = rentToPrice(rent, buy);
  const tiles: { k: string; v: string; sub: string }[] = [];
  if (dated > 0) tiles.push({ k: "Supply pipeline", v: `${future} of ${dated}`, sub: `registered projects declare a completion in ${now} or later (a plan, not delivery) · GujRERA` });
  if (units?.booking?.value) tiles.push({ k: "Booked, as reported", v: units.booking.value, sub: `${units.booking.scope} · GujRERA unit filings` });
  if (buy && cbuy && buy.typical_low != null && cbuy.typical_low != null) tiles.push({ k: `Flat price vs ${loc.city}`, v: `${rupeeShort(buy.typical_low!)} – ${rupeeShort(buy.typical_high!)}`, sub: `typical ${loc.name} asking, against ${rupeeShort(cbuy.typical_low!)} – ${rupeeShort(cbuy.typical_high!)} for all ${loc.city} · listing sources` });
  if (ratio != null) tiles.push({ k: "Asking rent ÷ asking price", v: `${(ratio * 100).toFixed(1)}% a year`, sub: "typical flat rent × 12 over typical flat price: indicative only (different homes, asking not achieved) · listing sources" });
  if (buy && rent) tiles.push({ k: "Market depth", v: `${buy.n_listings ?? 0} buy · ${rent.n_listings ?? 0} rent`, sub: `flat listings seen in ${where}; more listings means a thicker asking market · listing sources` });
  if (tiles.length === 0) return null;
  return (
    <section id="signals" style={{ padding: "48px 0 0" }} aria-labelledby="sig-h">
      <div className="b-w" style={{ display: "grid", gap: "16px" }}>
        <div>
          <span className="b-e" style={{ color: "var(--k-text-FFC857)" }}>Signals · several sources, kept apart</span>
          <h2 id="sig-h" className="b-h" style={{ fontSize: "34px", fontWeight: 700, marginTop: "6px" }}>Why do buyers and investors look at {where}?</h2>
          <p className="b-src" style={{ margin: "6px 0 0" }}>Facts a buyer can check, each with its number and source. This is not advice and not a forecast. {inr(n)} registered projects are {scope ? "in" : "matched to"} {where}.</p>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 210px), 1fr))", gap: "16px" }}>
          {tiles.map((t) => (
            <div key={t.k} className="b-c" data-signal="" style={{ display: "grid", gap: "6px", alignContent: "start" }}>
              <span className="b-e" style={{ color: "var(--k-text-A9B8C8)" }}>{t.k}</span>
              <b className="b-h" style={{ fontSize: "26px", fontVariantNumeric: "tabular-nums" }}>{t.v}</b>
              <span className="b-src" style={{ margin: 0 }}>{t.sub}</span>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

/** Planning documents from the local authority, labelled with their real scope (city-level), and the plain statement that no area-level notice feed exists yet. */
export function AuthorityNotices({ area, city, notices }: { area: string; city: string; notices: PlanningNotice[] }) {
  return (
    <section id="notices" style={{ padding: "48px 0 0" }} aria-labelledby="not-h">
      <div className="b-w" style={{ display: "grid", gap: "12px" }}>
        <div>
          <span className="b-e" style={{ color: "var(--k-text-B9BBFF)" }}>Local authority · AUDA planning documents</span>
          <h2 id="not-h" className="b-h" style={{ fontSize: "34px", fontWeight: 700, marginTop: "6px" }}>What are the authorities publishing near {area}?</h2>
          <p className="b-src" style={{ margin: "6px 0 0" }}>These are {city}-wide town-planning documents; none is tagged to {area} yet, and no area-level news or notice feed is ingested. Read the filename and open the PDF to see whether it covers {area}.</p>
        </div>
        <ul className="plain" style={{ margin: 0, padding: 0, listStyle: "none", display: "grid", gap: "0" }}>
          {notices.slice(0, 7).map((x) => (
            <li key={x.url}>
              <a href={x.url} rel="noopener" style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: "2px 12px", minHeight: "44px", padding: "6px 0", borderBottom: "1px solid var(--k-border-1A2B42)", color: "inherit" }}>
                <span style={{ textDecoration: "underline", minWidth: 0, overflowWrap: "anywhere" }}>{noticeTitle(x.file_name)}{x.scheme ? ` · scheme ${x.scheme}` : ""}</span>
                <span className="b-src" style={{ margin: 0, whiteSpace: "nowrap" }}>{x.observed_at ? dmy(x.observed_at) : ""}</span>
              </a>
            </li>
          ))}
        </ul>
        {notices.length === 0 && <p className="b-src" style={{ margin: 0 }}>No planning document is available for {city} right now.</p>}
        <p className="b-src" style={{ margin: 0 }}>Source: Ahmedabad Urban Development Authority notices, collected by Growth Atlas. Next step for area-level news: ingest AMC/AUDA press releases and Gujarat government gazette items tagged by area. <Link href="/how-we-calculate" style={{ color: "inherit", textDecoration: "underline" }}>How we calculate</Link></p>
      </div>
    </section>
  );
}
