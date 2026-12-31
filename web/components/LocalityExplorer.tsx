import type { ReactNode } from "react";
import type { LocalityCard } from "@/lib/api";
import { count } from "@/lib/format";
import { localityCoords } from "@/lib/geo";
import { ISLAND_JS, listHtml, toolbarHtml } from "@/lib/locality-html";
import { formatPriceTyped } from "@/lib/price";
import type { MapPin } from "./MapView";
import LocalityMap from "./LocalityMap";

const BINS = [0, 40, 80, 120, 200];
const bin = (n: number) => BINS.reduce((r, t, i) => (n >= t ? i : r), 0);
const LEGEND = ["Under 40", "40 to 79", "80 to 119", "120 to 199", "200 and above"];

/**
 * Server component. The search box, the 80-row table and the compare tray are plain HTML plus a small script (see
 * lib/locality-html.ts), so React hydrates only the map island. Phones start on the list; the map loads when asked for.
 */
export default function LocalityExplorer({ cards, city, previewNode }: { cards: LocalityCard[]; city: string; previewNode?: ReactNode }) {
  const pins = cards.flatMap<MapPin>((c) => {
    const at = localityCoords(city, c.name), n = c.supply.projects.value;
    if (!at || n === null) return [];
    return [{ name: c.name, lng: at[0], lat: at[1], count: n, bin: bin(n), tip: `${c.name}: ${n} projects whose GujRERA address names it, ${count(c.supply.projects_future_completion.value)} list a future declared completion date. ${formatPriceTyped(c.price)}` }];
  });
  const unplaced = cards.length - pins.length;
  return (
    <div data-explorer data-view="list">
      <div className="toolbar" dangerouslySetInnerHTML={{ __html: toolbarHtml() }} />
      <div className="split equal">
        <div className="pane-map">
          <LocalityMap label={`${city} locality map. Each locality is a button; the list is an equal alternative.`} pins={pins} previewNode={previewNode} />
          <div className="legend" role="group" aria-label="Map legend">
            <div className="row"><strong>Registered projects whose GujRERA address names the locality</strong><span>count of projects, not a price</span></div>
            <div className="row" style={{ marginTop: 6 }}>
              {LEGEND.map((l, i) => <span key={l}><i className={`sw s${i + 1}`} />{l}</span>)}
            </div>
            {unplaced > 0 && <p className="sub" style={{ margin: "6px 0 0" }}>{unplaced} of {cards.length} localities have no map position or no matched count yet; they are in the list.</p>}
          </div>
        </div>
        <div className="pane-list" dangerouslySetInnerHTML={{ __html: listHtml(cards, city) }} />
      </div>
      {/* dangerouslySetInnerHTML so hydration never touches what the page script draws here from ?compare= (React error 418 emptied it) */}
      <section className="cmp" aria-label="Compare tray" data-tray hidden dangerouslySetInnerHTML={{ __html: "" }} />
      <script dangerouslySetInnerHTML={{ __html: ISLAND_JS }} />
    </div>
  );
}
