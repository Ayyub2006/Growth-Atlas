import Link from "next/link";
import { getGujaratGlance, type GujaratGlance } from "@/lib/api";
import { GUJ_PATH } from "@/lib/gujarat-dataset";
import { dmy, inr } from "@/lib/format";

/** One compact, labelled entry to the Gujarat portal-listing dataset. Renders only when the dataset is published (and, for a city, has rows for it).
    It is navigation: the listing summaries are a separate measure from this page's own ranges and are never blended with them. */
export default async function GujaratListingsLink({ city, compact = false }: { city?: string; compact?: boolean }) {
  return <GujaratListingsLinkView g={await getGujaratGlance(city).catch(() => null)} city={city} compact={compact} />;
}

/** The same markup from data the page already awaited. A board hero must use THIS, never the async wrapper: an async server component
    suspending inside the hero made the streamed HTML and the hydrating tree disagree (React #418, about 40% of dev loads of the Ahmedabad
    page, 16% on production; gone when the data is fetched by the page and the element is synchronous). */
export function GujaratListingsLinkView({ g, city, compact = false }: { g: GujaratGlance | null; city?: string; compact?: boolean }) {
  if (!g) return null;
  if (compact) {
    // inside a board hero: one short line under the title, in the board's own link colour; same separate-measure wording
    return (
      <p className="b-src" data-guj-dataset-link="" style={{ margin: 0, fontSize: "14px", maxWidth: "62ch" }}>
        <Link href={GUJ_PATH} style={{ color: "var(--k-text-FFC857)", textDecoration: "underline", textUnderlineOffset: "3px", display: "inline-block", padding: "10px 0" }}>Source asking-price dataset{city ? ` for ${city}` : ""}</Link>
        {": "}{inr(g.used)} usable listing records{city ? "" : " in Gujarat cities"}, newest capture {dmy(g.asOf)}. Separate listing summaries from the sources, not the locality ranges on this page.
      </p>
    );
  }
  return (
    <section style={{ padding: "24px 0 0" }} aria-label="Source asking-price dataset" data-guj-dataset-link="">
      <div className="b-w">
        <p className="b-src" style={{ margin: 0, fontSize: "14px" }}>
          <Link href={GUJ_PATH}>Explore the source asking-price dataset{city ? ` for ${city}` : ""}</Link>: {inr(g.used)} usable listing records{city ? "" : " in Gujarat cities"} (sources are not matched to each other), newest capture {dmy(g.asOf)}, by source and date. These are separate listing summaries from the sources, not the locality price ranges on this page.
        </p>
      </div>
    </section>
  );
}
