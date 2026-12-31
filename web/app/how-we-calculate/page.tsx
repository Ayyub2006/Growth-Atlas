import type { Metadata } from "next";
import Breadcrumbs from "@/components/Breadcrumbs";
import { RULES as DEV } from "@/lib/developer-profile";

export const metadata: Metadata = { title: "How we calculate", description: "The rules behind each Growth Atlas figure: asking-price ranges, evidence tiers, counts and the Budget lens.", alternates: { canonical: "/how-we-calculate" } };

const RULES: [string, string, string?][] = [
  ["Prices are always ranges", "Atlas shows a possible range, never one exact price, and no range is a promise of accuracy. The range runs from the lowest to the highest usable price we hold, widened by 15% each way, so even one price gives a range. Where we hold only a little data the range is marked indicative; where prices vary widely it is wide. Every usable price counts, including the highest and lowest; a price that is plainly a data error (a unit slip) is left out. Where prices vary widely the range is wide and says so."],
  ["What Tracking this area means", "We do not have price data for this area yet, so we show no price: not a guess, not a zero. As soon as we do, a range appears on the page and in the Budget lens. Nothing is emailed to you about it today.", "tracking"],
  ["One measure, one chart", "Registered-transaction indices, lender valuations, asking prices and declared unit-price bounds are different measures. They are never blended or drawn on one scale."],
  ["Counts are projects, not units", "A project is counted in exactly one locality, matching the longest locality name in its GujRERA address first. Addresses naming two localities wait for review. A count we cannot establish is shown as not known, never as zero."],
  ["Changes over time", "A change is shown only when two dated imports can be compared; none is claimed from a single file. Asking prices are not sale prices."],
  ["Declared dates", "A declared completion date is what the promoter filed. It is not proof that a project is under construction or will finish on time."],
  ["Year-on-year", "The all-India RBI change is the figure the RBI publishes. City changes are computed by us from index values and labelled as derived from index values."],
  ["Area measures", "Listings measure area in different ways (carpet, built-up, super built-up). Where the measure is not clear we keep those prices apart and show an indicative range."],
  ["Developer profiles", `A builder's page reads the GujRERA register and nothing else unless a source is named. Booked share comes from block inventory (booked and unbooked units, the newest observation per block), never from the units table, whose booked column is incomplete. Typical sizes use residential lines that state a per-unit carpet size. Strengths and weaknesses are rules, not opinions, and appear only when the figures exist: declared build time at least ${DEV.buildMonths} months shorter or longer than the Gujarat median for the same start years (three or more projects with both dates); booked share ${Math.round(DEV.bookedPts * 100)} points above or below the district average (three or more projects with inventory); a registered extension on ${Math.round(DEV.extShare * 100)}% or more of three or more projects; building across ${DEV.areas} or more areas; a registered track of ${DEV.tenureYears} or more years; and more than ${Math.round(DEV.concentration * 100)}% of units in a single project. A declared completion date is what the promoter filed, not a record of delivery. What people say is shown only for a builder with at least 5 public mentions from at least 2 sources, as short, dated, linked quotes labelled as opinions.`, "developer-profiles"],
  ["Budget lens", "Budget divided by the two ends of an asking-price range, rounded outward to 10 sqft, so the answer is a size range, never one number. Where the area measure is not clear the range is marked indicative. No stamp duty, GST, loan or forecast is included."],
];

export default function HowWeCalculate() {
  return (
    <>
      <Breadcrumbs crumbs={[{ name: "India", path: "/" }, { name: "How we calculate", path: "/how-we-calculate" }]} />
      <h1>How we calculate</h1>
      <p className="headline">Plain rules, applied the same way on every page</p>
      <div className="stack">
        {RULES.map(([k, v, id]) => (<section key={k} id={id} className="card"><h2>{k}</h2><p>{v}</p></section>))}
      </div>
    </>
  );
}
