import { permanentRedirect } from "next/navigation";
import { GEO_SHIPPED } from "@/lib/geo-shipped";
import type { Metadata } from "next";
import Link from "next/link";
import Breadcrumbs from "@/components/Breadcrumbs";
import IndiaExplorer from "@/components/IndiaExplorer";
import MapPreview from "@/components/MapPreview";
import RankList from "@/components/RankList";
import Hero from "@/components/Hero";
import WhyStatus from "@/components/WhyStatus";
import BandChart, { type Band } from "@/components/atlas/BandChart";
import BlockCard from "@/components/atlas/BlockCard";
import Kpi from "@/components/atlas/Kpi";
import SearchBox from "@/components/SearchBox";
import { getCities, getCoverage, getMarketCities, getSummary, type MarketCities } from "@/lib/api";
import { ALL_STATES } from "@/lib/states";
import { count, dmy, fmtPeriod, inr, MISSING, pct, slugify, yoyLabel } from "@/lib/format";
import { cityCoords } from "@/lib/geo";
import { indiaClaim } from "@/lib/hero";
import { boundaryPreview } from "@/lib/preview";
import { breadcrumbLd, datasetLd, ldScript, placeLd, placeRobots, robotsMeta } from "@/lib/seo";

export async function generateMetadata(): Promise<Metadata> {
  const rbi = await getCities("rbi_hpi");
  return {
    title: { absolute: "India housing market by city | Growth Atlas" },
    description: "Registered-transaction price indices for 18 Indian cities and lender-valuation indices for 50, with GujRERA project counts for Gujarat. Source and date beside every number.",
    alternates: { canonical: "/india" },
    robots: robotsMeta(placeRobots((rbi?.cities.length ?? 0) > 0)),
  };
}

export default async function IndiaExplorerPage() {
  // the India board at "/" is the data-first India page; this geometry page is withheld with its polygons (lib/geo-shipped.ts)
  if (!GEO_SHIPPED) permanentRedirect("/");
  const [summary, rbi, nhb, sale, rent, coverage] = await Promise.all([getSummary(), getCities("rbi_hpi"), getCities("nhb_residex"), getMarketCities("sale"), getMarketCities("rent"), getCoverage()]);
  const rbiCities = rbi?.cities ?? [], nhbCities = nhb?.cities ?? [];
  const national = summary?.all_india_index.find((i) => i.measure === "rbi_hpi");
  const pos = rbiCities.filter((c) => (c.yoy_pct ?? 0) > 0).length;
  const rows = (cs: typeof rbiCities) => cs.map((c) => { const at = cityCoords(c.city); return { name: c.city, lng: at?.[0] ?? null, lat: at?.[1] ?? null, yoy: c.yoy_pct, period: fmtPeriod(c.period, c.provisional) }; });
  const crumbs = [{ name: "India", path: "/india" }];
  const lds = [placeLd("India", "/india", "Country"), breadcrumbLd(crumbs), datasetLd("RBI house price index, 18 cities", "/india", rbiCities)].filter((x): x is Record<string, unknown> => x !== null);
  const ranked = rows(rbiCities).filter((c) => c.yoy !== null).sort((a, b) => (b.yoy ?? 0) - (a.yoy ?? 0));
  const rbiLabel = rbiCities[0] ? fmtPeriod(rbiCities[0].period, rbiCities[0].provisional) : "";
  const initialSide = (
    <>
      <h2>City ranking</h2>
      <p className="sub">RBI house price index (registered transactions), {rbiLabel} against a year earlier. City changes are derived from index values. The latest quarter is provisional.</p>
      <RankList delegated items={ranked.map((c) => ({ name: c.name, v: c.yoy ?? 0 }))} unit="% change" fmt={pct} />
    </>
  );
  const ahd = rbiCities.find((c) => c.city === "Ahmedabad");

  const bandRows = (m: MarketCities | null): Band[] =>
    (m?.cities ?? []).filter((c) => c.low !== null && c.high !== null).slice(0, 6)
      .map((c) => ({ label: c.city, low: c.low as number, high: c.high as number, n: c.n_listings, tLow: c.typical_low, tHigh: c.typical_high, wide: c.wide_spread, href: c.state === "Gujarat" ? `/gujarat/${slugify(c.city)}` : undefined }));
  const saleBands = bandRows(sale), rentBands = bandRows(rent);
  const allSale = (sale?.cities ?? []).filter((c) => c.low !== null && c.high !== null), allRent = (rent?.cities ?? []).filter((c) => c.low !== null && c.high !== null);
  const latest = (xs: { price_as_of: string | null }[]) => xs.map((x) => x.price_as_of).filter((d): d is string => !!d).sort().pop() ?? null;
  const asOfSale = latest(allSale), asOfRent = latest(allRent);
  const coveredStates = Array.from(new Set([...allSale, ...allRent].map((c) => c.state).filter((x): x is string => !!x)));
  const scope = coveredStates.length === 0 ? "" : coveredStates.length === 1 ? `${coveredStates[0]} listings · first covered state` : `Listings in ${coveredStates.join(", ")}`;
  const coveredCities = new Set([...allSale, ...allRent].map((c) => c.city));
  const nSale = (sale?.cities ?? []).reduce((a, c) => a + (c.n_listings ?? 0), 0), nRent = (rent?.cities ?? []).reduce((a, c) => a + (c.n_listings ?? 0), 0);
  const basisLine = (n: number, d: string | null) => `Based on ${inr(n)} flat asking listings, observed ${dmy(d)}. Indicative ranges, not transaction prices.`;
  const tableOf = (rows: Band[], unit: string) => (
    <table className="plain-table"><thead><tr><th scope="col">City</th><th scope="col">Low ({unit})</th><th scope="col">High ({unit})</th><th scope="col">Listings</th></tr></thead>
      <tbody>{rows.map((r) => <tr key={r.label}><th scope="row">{r.label}</th><td>{inr(r.low)}</td><td>{inr(r.high)}</td><td>{r.n ?? ""}</td></tr>)}</tbody></table>
  );
  const byState = new Map<string, Set<string>>();
  for (const c of [...rbiCities, ...nhbCities]) if (c.state) (byState.get(c.state) ?? byState.set(c.state, new Set()).get(c.state)!).add(c.city);
  const otherStates = Array.from(byState.entries()).filter(([st]) => st !== "Gujarat").sort(([a], [b]) => a.localeCompare(b)).map(([st, cs]) => [st, Array.from(cs).sort()] as [string, string[]]);
  const gujaratCities = Array.from(new Set((sale?.cities ?? []).filter((c) => c.state === "Gujarat").map((c) => c.city)));

  return (
    <>
      {lds.map((ld, i) => <script key={i} type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(ld) }} />)}
      <section className="hero2" aria-label="Growth Atlas">
        <div className="hero2-copy">
          <p className="eyebrow">Growth Atlas · India housing market</p>
          <h1>Read the Indian housing market, city by city</h1>
          <p className="lead">Asking-price ranges for buying and renting, registered-transaction trends and project pipelines. Every figure shows how many listings stand behind it and when it was observed.</p>
          <div className="hero-search"><SearchBox /></div>
          <div className="chipsrow"><span>Popular:</span>
            <Link href="/gujarat/ahmedabad">Ahmedabad</Link><Link href="/gujarat/surat">Surat</Link><Link href="/gujarat/vadodara">Vadodara</Link><Link href="/gujarat/gandhinagar">Gandhinagar</Link><Link href="/gujarat/gift-city">GIFT City</Link><Link href="/gujarat">All of Gujarat</Link>
          </div>
          <div className="kpis">
        <Kpi tone="teal" value={rbiCities.length > 0 ? `${pos} of ${rbiCities.length}` : MISSING} label="measured cities rose over the year" sub={rbiCities[0] ? `Registered deals, ${fmtPeriod(rbiCities[0].period, rbiCities[0].provisional)}` : undefined} />
        <Kpi tone="indigo" value={national?.yoy_pct != null ? pct(national.yoy_pct) : MISSING} label="All India, over the year" sub={national ? `Registered deals, ${fmtPeriod(national.period, national.provisional)}` : undefined} />
        <Kpi tone="amber" value={inr(nSale + nRent)} label="flat asking listings behind the bands" sub={asOfSale ? `Observed ${dmy(asOfSale)}` : undefined} />
        <Kpi tone="coral" value={String(coveredCities.size)} label={coveredCities.size === 1 ? "city with price bands" : "cities with price bands"} sub={coveredStates.length === 1 ? `${coveredStates[0]} first, more states next` : `${coveredStates.length} states`} />
          </div>
        </div>
        <aside className="herocard" aria-label="Price bands by city">
          <h2>Typical flat prices by city</h2>
          <p className="scope">{scope}{asOfSale ? ` · observed ${dmy(asOfSale)}` : ""}</p>
          <p className="sub">Thick bar: the typical asking price (middle 80 percent). Thin line: the full range seen, widened 15 percent each side. Indicative.</p>
          {saleBands.length > 0 ? (<><h3>Buy, total price</h3><BandChart compact rows={saleBands.slice(0, 3)} ariaLabel="Flat purchase price bands by city" /></>) : null}
          {rentBands.length > 0 ? (<><h3>Rent, per month</h3><BandChart compact rows={rentBands.slice(0, 2)} unit="inr_month" tone="coral" ariaLabel="Flat monthly rent bands by city" /></>) : null}
          {saleBands.length === 0 && rentBands.length === 0 ? <p className="sub">Price bands open here as listings are verified.</p> : null}
        </aside>
      </section>
      <div className="grid2">
        <BlockCard id="buy" tone="teal" title="Buy: flat prices by city" takeaway="Where a flat costs more or less. The thick bar is the typical price, the thin line the full range seen. Click a city for its areas, types and rent." table={tableOf(saleBands, "Rs")} basis={basisLine(nSale, asOfSale)}>
          <BandChart rows={saleBands} ariaLabel="Flat purchase price bands by city" />
        </BlockCard>
        <BlockCard id="rent" tone="coral" title="Rent: flat rents by city" takeaway="Monthly rent ranges for flats, beside the purchase ranges." table={tableOf(rentBands, "Rs per month")} basis={basisLine(nRent, asOfRent)}>
          <BandChart rows={rentBands} unit="inr_month" tone="coral" ariaLabel="Flat monthly rent bands by city" />
        </BlockCard>
      </div>
      <BlockCard id="browse" tone="indigo" title="Browse by state, city and area" takeaway="Gujarat is the first state with area-level detail. Pick a city to see every area, buy and rent ranges, supply and registered projects.">
        <ul className="plain browse">
          <li className="brow"><Link href="/gujarat" className="brow-st"><strong>Gujarat</strong></Link>{gujaratCities.map((c) => <Link key={c} className="pill" href={`/gujarat/${slugify(c)}`}>{c}</Link>)}{gujaratCities.includes("GIFT City") ? null : <Link className="pill" href="/gujarat/gift-city">GIFT City</Link>}</li>
          {otherStates.map(([st, cs]) => (
            <li key={st} className="brow"><Link href={`/${slugify(st)}`} className="brow-st"><strong>{st}</strong></Link>{cs.map((c) => <Link key={c} className="pill" href={`/${slugify(st)}/${slugify(c)}`}>{c}</Link>)}</li>
          ))}
          <li className="sub">Cities outside Gujarat show their RBI and NHB price indices; area detail opens as local data arrives.</li>
        </ul>
      </BlockCard>
      <BlockCard id="strength" tone="amber" title="Where listing coverage is strongest" takeaway="More listings behind a range means a firmer range. Click a city to open it." basis={`Flat asking listings per city, observed ${dmy(asOfSale)}.`}
        table={<table className="plain-table"><thead><tr><th scope="col">City</th><th scope="col">Listings</th></tr></thead><tbody>{saleBands.map((r) => <tr key={r.label}><th scope="row">{r.label}</th><td>{r.n ?? ""}</td></tr>)}</tbody></table>}>
        <RankList items={saleBands.map((r) => ({ name: r.label, v: r.n ?? 0 }))} unit="listings" fmt={(v) => inr(v)} />
      </BlockCard>
      <BlockCard id="directory" tone="slate" title="Every state and union territory" takeaway="Area detail where we have it, city indices where RBI and NHB measure it, and a plain note where there is no data yet.">
        <ul className="statedir">
          {ALL_STATES.map((st) => {
            const cov = coverage?.states.find((x) => x.state === st);
            const kind = cov?.deep_data ? "deep" : cov?.measured ? "index" : "none";
            const label = kind === "deep" ? "Area detail" : kind === "index" ? "City index" : "No data yet";
            return <li key={st} className={`st st-${kind}`}><Link href={`/${slugify(st)}`}>{st}</Link><em>{label}</em></li>;
          })}
        </ul>
      </BlockCard>
      <BlockCard id="how" tone="slate" title="How to read these estimates">
        <ul className="plain">
          <li>A price band is the lowest to the highest asking price seen in that group, widened by 15 percent each side. It is a range, never one price.</li>
          <li>Asking prices are what sellers and landlords ask, not what deals close at. Registered-transaction indices (RBI) and lender-valuation indices (NHB) are different measures and are never mixed with them.</li>
          <li>A band needs at least 5 listings. A single-source band is labelled indicative; bands backed by two or more independent sources are labelled corroborated.</li>
          <li>Every block shows how many listings stand behind it and when they were observed.</li>
        </ul>
        <p className="sub"><Link href="/how-we-calculate">Full method</Link></p>
      </BlockCard>
      <div id="explore"><IndiaExplorer initialSide={initialSide} previewNode={<MapPreview preview={await boundaryPreview({ file: "states.json", key: "name", bbox: [68, 6.5, 97.5, 37.2], highlight: "Gujarat" })} dots={ranked.flatMap((c) => (c.lng === null || c.lat === null ? [] : [{ key: c.name, lng: c.lng, lat: c.lat, bin: c.yoy! < 0 ? 0 : c.yoy! < 5 ? 1 : c.yoy! < 10 ? 2 : c.yoy! < 20 ? 3 : 4 }]))} />} rbi={rows(rbiCities)} nhb={rows(nhbCities)} rbiPeriod={rbiCities[0] ? fmtPeriod(rbiCities[0].period, rbiCities[0].provisional) : ""} /></div>
      <p className="sub" style={{ marginTop: 16 }}>Rule: a state is coloured only when a published state-level metric exists. None does yet. Growth is shown as observed city points, never as a state rate.</p>
    </>
  );
}
