import type { Metadata } from "next";
import Link from "next/link";
import Breadcrumbs from "@/components/Breadcrumbs";
import { getGujaratDataset, getStateCities, getStateStats } from "@/lib/api";
import { freshnessLine, pctOf } from "@/lib/city-dataset";
import { FIELD_HELP } from "@/lib/city-dataset";
import { GUJ_API, GUJ_PATH, cityHref, cityLines, gujJsonLd, gujView, knownCitySlugs, listNames } from "@/lib/gujarat-dataset";
import { dmy, inr, rupeeShort, slugify } from "@/lib/format";
import { INDEX, NOINDEX, ldScript, robotsMeta, siteUrl } from "@/lib/seo";

export async function generateMetadata(): Promise<Metadata> {
  const d = await getGujaratDataset().catch(() => null);
  return {
    title: "Gujarat asking-price dataset: source listings by city",
    description: "Asking-price summaries from source property listings in Gujarat cities: sources, capture dates, how repeated adverts were counted once, what was excluded and why, and a JSON link.",
    alternates: { canonical: GUJ_PATH },
    robots: robotsMeta(d && d.total > 0 ? INDEX : NOINDEX),
  };
}

const FIELDS_HELP: Record<string, string> = { ...FIELD_HELP, segment: "Residential or commercial, as the source files the listing.", property_type: "flat, house, plot, office, shop and so on as the source labels it; \"all\" is a labelled mix of every type in that segment." };

export default async function GujaratListings() {
  const d = await getGujaratDataset();
  const v = d ? gujView(d.coverage, d.rows) : null;
  if (!d || !v || v.listings === 0) return (<><Breadcrumbs crumbs={[{ name: "India", path: "/" }, { name: "Gujarat asking-price dataset", path: GUJ_PATH }]} /><h1>Gujarat asking-price dataset</h1><p>This dataset is not published yet.</p></>);
  // the city pages that exist, by the city route's own rule (index cities + cities with usable listings in the state stats); never a guessed URL
  const [stateCities, stateStats] = await Promise.all([getStateCities("gujarat").catch(() => null), getStateStats("gujarat").catch(() => null)]);
  const known = knownCitySlugs((stateCities?.cities ?? []).map((c) => c.city), stateStats?.city_totals ?? [], slugify);
  const f = freshnessLine(v.dates, new Date());
  const mb = (tx: "Sale" | "Rent") => cityLines(d.rows, "MagicBricks", tx);
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(gujJsonLd(d, v, siteUrl())) }} />
      <Breadcrumbs crumbs={[{ name: "India", path: "/" }, { name: "Gujarat asking-price dataset", path: GUJ_PATH }]} />
      <h1>Gujarat asking-price dataset</h1>
      <p className="headline">Asking prices and rents from source listings in {v.cities.length} Gujarat cities, by source and capture date</p>
      <ul className="chips" style={{ gridTemplateColumns: "repeat(3, 1fr)", listStyle: "none", padding: 0 }} data-metric-strip="" aria-label="Dataset at a glance">
        <li className="chip"><div className="cv">{inr(v.used)}</div><div className="ck">usable listing records</div><div className="cs">of {inr(v.listings)} after dedupe</div></li>
        <li className="chip"><div className="cv">{v.cities.length}</div><div className="ck">Gujarat cities</div><div className="cs">{v.sources.length} sources with prices</div></li>
        <li className="chip"><div className="cv">{dmy(v.dates[v.dates.length - 1]).replace(/ \d{4}$/, "")}</div><div className="ck">newest capture</div><div className="cs">{v.dates.length > 1 ? `from ${dmy(v.dates[0]).replace(/ \d{4}$/, "")}` : dmy(v.dates[0]).slice(-4)}</div></li>
      </ul>
      <p className="b-src" data-price-sources="" style={{ marginBottom: 0 }}>Prices from {listNames(v.sources)}.</p>
      <p className="b-src" data-freshness="" data-stale={f.stale ? "true" : "false"}>{f.text}</p>
      <p className="b-src" data-record-note="">Asking prices from source listings, not sale prices, for each city as a whole. Counts are listing records, not unique properties: the same home can be advertised on more than one source, and sources are not matched to each other.</p>
      {d.complete ? null : <p className="b-src" data-preview="">This page shows a preview of the first {inr(d.rows.length)} of {inr(d.total)} summary rows; the coverage totals are complete, and every row is in the JSON.</p>}
      <details className="b-src" style={{ marginTop: "8px" }} data-method-details="">
        <summary style={{ cursor: "pointer", minHeight: "44px", display: "inline-flex", alignItems: "center", textDecoration: "underline", textUnderlineOffset: "3px" }}>How these records were counted</summary>
        <p className="sub" data-dataset-summary="">
          {inr(v.rows)} rows delivered are {inr(v.listings)} source-deduplicated listings (the same advert repeats across search pages and capture days and is counted once per source); {inr(v.used)} ({pctOf(v.used, v.listings)}) passed the data checks. Sources delivered: {v.delivered.join(", ")}{v.delivered.filter((x) => !v.sources.includes(x)).length ? ` (${v.delivered.filter((x) => !v.sources.includes(x)).join(", ")} sent no usable price, so it has no summary)` : ""}; sources with usable prices: {v.sources.join(", ")}. The {pctOf(v.used, v.listings)} counts every delivered listing, usable or not. They sit beside, and do not replace, the locality price ranges elsewhere on Growth Atlas.
        </p>
      </details>

      <section aria-labelledby="gl-cov"><h2 id="gl-cov">What each source delivered, and what was used</h2>
        <p className="b-src only-narrow" data-swipe-note="">Swipe the table sideways to see every column →</p>
        <div style={{ overflowX: "auto", maxWidth: "100%" }} tabIndex={0} role="region" aria-label="Coverage table (scrolls sideways on a small screen)">
          <table className="plain-table" style={{ minWidth: "700px" }}>
            <thead><tr><th scope="col">Source</th><th scope="col">Segment</th><th scope="col">Type</th><th scope="col">Rows delivered</th><th scope="col">Repeats removed</th><th scope="col">Listings (per source)</th><th scope="col">Used</th><th scope="col">Price out of bounds</th><th scope="col">Unreadable or missing</th></tr></thead>
            <tbody>{v.groups.map((g) => (<tr key={`${g.source}${g.segment}${g.tx}`}><th scope="row">{g.source}</th><td>{g.segment}</td><td>{g.tx}</td><td>{inr(g.rows)}</td><td>{inr(g.repeats)}</td><td>{inr(g.listings)}</td><td>{inr(g.used)}</td><td>{inr(g.oob)}</td><td>{inr(g.invalid)}</td></tr>))}</tbody>
            <tfoot><tr><th scope="row" colSpan={3}>All rows</th><td>{inr(v.rows)}</td><td>{inr(v.repeats)}</td><td>{inr(v.listings)}</td><td>{inr(v.used)}</td><td>{inr(v.oob)}</td><td>{inr(v.invalid)}</td></tr></tfoot>
          </table>
        </div>
        <p className="b-src">Delivered rows = repeats removed + listings; listings = used + price out of bounds + unreadable or missing. A source that sent no price (for example Source C in this capture) shows as unreadable, never as a price. A used listing can still sit in a slice under 5 listings, which is not published.</p>
      </section>

      {(["Sale", "Rent"] as const).map((tx) => {
        const t = mb(tx);
        if (!t.asOf || t.lines.length === 0) return null;
        return (
          <section key={tx} aria-labelledby={`gl-${tx}`}><h2 id={`gl-${tx}`}>Flats {tx === "Sale" ? "for sale" : "for rent"}: largest cities, Source A</h2>
            <p className="b-src">Listings captured {dmy(t.asOf)}; asking {tx === "Sale" ? "price" : "rent per month"}, 10th percentile, median and 90th percentile. Cities with fewer than 5 listings are not shown. More sources, property types and dates are in the JSON. A city name opens its Growth Atlas city page, which keeps its own price ranges, labelled separately from these listing summaries.</p>
            <p className="b-src only-narrow">Swipe the table sideways to see every column →</p>
            <div style={{ overflowX: "auto", maxWidth: "100%" }} tabIndex={0} role="region" aria-label={`Flats ${tx.toLowerCase()} by city`}>
              <table className="plain-table"><thead><tr><th scope="col">City</th><th scope="col">Listings</th><th scope="col">10th percentile</th><th scope="col">Median</th><th scope="col">90th percentile</th></tr></thead>
                <tbody>{t.lines.map((l) => (<tr key={l.city}><th scope="row">{(() => { const h = cityHref(l.city, known, slugify); return h ? <Link href={h}>{l.city}</Link> : l.city; })()}</th><td>{inr(l.n)}</td><td>{tx === "Rent" ? `₹${inr(l.p10)}` : rupeeShort(l.p10)}</td><td>{tx === "Rent" ? `₹${inr(l.median)}` : rupeeShort(l.median)}</td><td>{tx === "Rent" ? `₹${inr(l.p90)}` : rupeeShort(l.p90)}</td></tr>))}</tbody>
              </table>
            </div>
          </section>
        );
      })}

      <section aria-labelledby="gl-fields"><h2 id="gl-fields">Fields</h2>
        <dl className="credits">{d.fields.map((x) => (<div key={x.name} className="card"><dt><code>{x.name}</code> <span className="b-src">{x.type}{x.unit ? `, ${x.unit}` : ""}</span></dt><dd>{FIELDS_HELP[x.name] ?? ""}</dd></div>))}</dl>
      </section>

      <section aria-labelledby="gl-how"><h2 id="gl-how">Method and limits</h2>
        <ul>
          <li>{d.caveats}</li>
          <li>Percentiles are computed per source, city, transaction, segment, property type and capture date. A listing is counted on the date of its newest observation. The extremes are not published.</li>
          <li>Sources are never pooled. Listings are what the source showed on the capture day, including stale and duplicate adverts; they are not a census of homes for sale.</li>
          <li>No contact details, seller names or individual listings are published.</li>
        </ul>
      </section>

      <section aria-labelledby="gl-get"><h2 id="gl-get">Get the data</h2>
        {/* eslint-disable @next/next/no-html-link-for-pages -- JSON endpoints, not pages */}
        <p style={{ overflowWrap: "anywhere" }}>JSON, paged with <code>limit</code> and <code>offset</code>, optionally scoped by <code>state</code> and <code>city</code>: <a href={GUJ_API}>Open dataset JSON</a> (for example <a href={`${GUJ_API}?state=Gujarat&city=Ahmedabad`}>Ahmedabad only</a>). The coverage receipt travels with it. The catalog of all datasets is <a href="/api/v1/datasets">here</a> (<code>/api/v1/datasets</code>). See also <Link href="/datasets/city-listings">the five-city dataset</Link> and <Link href="/data-credits">data credits</Link>.</p>
        {/* eslint-enable @next/next/no-html-link-for-pages */}
        <p className="b-src">Newest capture {dmy(v.dates[v.dates.length - 1])}. Source: {v.delivered.join(", ")} listings, captured and delivered by MacPc.</p>
      </section>
    </>
  );
}
