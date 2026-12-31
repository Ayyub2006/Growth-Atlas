import type { Metadata } from "next";
import Link from "next/link";
import Breadcrumbs from "@/components/Breadcrumbs";
import { getCityListingDataset } from "@/lib/api";
import { API_PATH, DATASET_PATH, FIELD_HELP, datasetJsonLd, datasetView, freshnessLine, pctOf } from "@/lib/city-dataset";
import { dmy, inr } from "@/lib/format";
import { INDEX, NOINDEX, ldScript, robotsMeta, siteUrl } from "@/lib/seo";

// indexable only while the dataset is published (the same rule as its sitemap entry); an empty page is noindex
export async function generateMetadata(): Promise<Metadata> {
  const d = await getCityListingDataset().catch(() => null);
  return {
    title: "City asking-price dataset: source listings across Indian cities",
    description: "Open summaries of asking prices and rents from source property listings in Jaipur, Lucknow, Kanpur, Chandigarh and Thiruvananthapuram: sources, capture dates, field definitions, what was excluded and why.",
    alternates: { canonical: DATASET_PATH },
    robots: robotsMeta(d && d.total > 0 ? INDEX : NOINDEX),
  };
}

export default async function CityListingsDataset() {
  const d = await getCityListingDataset();
  const v = d ? datasetView(d.coverage) : null;
  if (!d || !v || v.rows.length === 0) return (<><Breadcrumbs crumbs={[{ name: "India", path: "/" }, { name: "Data", path: DATASET_PATH }]} /><h1>City asking-price dataset</h1><p>This dataset is not published yet.</p></>);
  const crumbs = [{ name: "India", path: "/" }, { name: "City asking-price dataset", path: DATASET_PATH }];
  const span = v.dates.length > 1 ? `${dmy(v.dates[0])} to ${dmy(v.dates[v.dates.length - 1])}` : dmy(v.dates[0]);
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(datasetJsonLd(d, v, siteUrl())) }} />
      <Breadcrumbs crumbs={crumbs} />
      <h1>City asking-price dataset</h1>
      <p className="headline">Asking prices and rents from source listings in {v.cities.length} cities, by source and capture date</p>
      <p className="sub" data-dataset-summary="">
        {inr(v.used)} of {inr(v.delivered)} delivered listings ({pctOf(v.used, v.delivered)}) passed the data checks and feed the summaries. Cities: {v.cities.join(", ")}. Sources: {v.sources.join(" and ")}. Listings captured {span}. These are <b>asking prices from listings, not sale prices</b>, and they describe each <b>city as a whole</b>, not any area inside it.
      </p>

      {(() => { const f = freshnessLine(v.dates, new Date()); return <p className="b-src" data-freshness="" data-stale={f.stale ? "true" : "false"}>{f.text}</p>; })()}

      <section aria-labelledby="ds-cov"><h2 id="ds-cov">What each source delivered, and what was used</h2>
        <p className="b-src only-narrow" data-swipe-note="">Swipe the table sideways to see the capture dates and exclusions →</p>
        <div style={{ overflowX: "auto", maxWidth: "100%" }} tabIndex={0} role="region" aria-label="Coverage table (scrolls sideways on a small screen)">
          <table className="plain-table" style={{ minWidth: "640px" }}>
            <thead><tr><th scope="col">City</th><th scope="col">Source</th><th scope="col">Type</th><th scope="col">Captured</th><th scope="col">Delivered</th><th scope="col">Used</th><th scope="col">Price out of bounds</th><th scope="col">Unreadable or missing</th></tr></thead>
            <tbody>{v.rows.map((r) => (<tr key={`${r.city}${r.source}${r.tx}${r.date}`}><th scope="row">{r.city}</th><td>{r.source}</td><td>{r.tx}</td><td>{dmy(r.date)}</td><td>{inr(r.delivered)}</td><td>{inr(r.used)}</td><td>{inr(r.outOfBounds)}</td><td>{inr(r.invalid)}</td></tr>))}</tbody>
            <tfoot><tr><th scope="row" colSpan={4}>All rows</th><td>{inr(v.delivered)}</td><td>{inr(v.used)}</td><td>{inr(v.outOfBounds)}</td><td>{inr(v.invalid)}</td></tr></tfoot>
          </table>
        </div>
        <p className="b-src">Each delivered listing is counted once: unreadable or missing values first, then price out of bounds, otherwise used. A used listing can still sit in a slice with fewer than 5 listings, which is not published.</p>
      </section>

      <section aria-labelledby="ds-fields"><h2 id="ds-fields">Fields</h2>
        <dl className="credits">{d.fields.map((f) => (<div key={f.name} className="card"><dt><code>{f.name}</code> <span className="b-src">{f.type}{f.unit ? `, ${f.unit}` : ""}</span></dt><dd>{FIELD_HELP[f.name] ?? ""}</dd></div>))}</dl>
        <p className="b-src">One row per source, capture date, city, transaction, property type, sub-type and bedroom count.</p>
      </section>

      <section aria-labelledby="ds-how"><h2 id="ds-how">Method and limits</h2>
        <ul>
          <li>{d.caveats}</li>
          <li>Percentiles are computed on the asking price of each listing captured on one day. The extremes are not published.</li>
          <li>A capture from one day is never labelled with another day&apos;s date, and two sources are never pooled.</li>
          <li>Listings are what the sources showed on the capture day: they include stale and duplicate adverts, and they are not a census of homes for sale.</li>
          <li>No contact details, seller names or individual listings are published.</li>
        </ul>
      </section>

      <section aria-labelledby="ds-get"><h2 id="ds-get">Get the data</h2>
        {/* eslint-disable @next/next/no-html-link-for-pages -- these are JSON endpoints, not pages */}
        <p style={{ overflowWrap: "anywhere" }}>JSON, one page at a time with <code>limit</code> and <code>offset</code>, optionally scoped by <code>state</code> and <code>city</code>: <a href={API_PATH}>Open dataset JSON</a> (for example <a href={`${API_PATH}?state=Rajasthan&city=Jaipur`}>Jaipur only</a>). The catalog of all datasets is <a href="/api/v1/datasets">here</a> (<code>/api/v1/datasets</code>). See also <Link href="/data-credits">data credits</Link>.</p>
        {/* eslint-enable @next/next/no-html-link-for-pages */}
        <p className="b-src">Catalog last updated for captures of {dmy(d.as_of)}. Source: {v.sources.join(" and ")} listings, captured and delivered by MacPc.</p>
      </section>
    </>
  );
}
