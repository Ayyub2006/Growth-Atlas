"use client";
import Link from "next/link";
import { useMemo, useState, type ReactNode } from "react";
import { pct } from "@/lib/format";
import MapView, { type MapPoint } from "./MapView";
import RankList from "./RankList";
import ScrollRegion from "./ScrollRegion";
import Seg from "./Seg";
import { nhbRowNote, nhbSubtitle, nhbTip } from "@/lib/index-labels";

export type CityRow = { name: string; lng: number | null; lat: number | null; yoy: number | null; period: string };
type Layer = "growth" | "price" | "projects";
const BINS: [number, number, string][] = [[-99, 0, "Below 0%"], [0, 5, "0 to 5%"], [5, 10, "5 to 10%"], [10, 20, "10 to 20%"], [20, 999, "20% and above"]];
const binOf = (v: number) => BINS.findIndex((b) => v >= b[0] && v < b[1]);
// What the map and legend say for each layer. Only "growth" plots points; the other two must say plainly why the map is empty.
const MAP_LABEL: Record<Layer, string> = {
  growth: "Map of India with observed city points. The ranking list is the text alternative.",
  price: "Map of India. No city has a published asking-price range yet, so no price points are plotted.",
  projects: "Map of India with Gujarat highlighted. Project counts exist for Gujarat only, so no city points are plotted.",
};
const CENTER: [number, number] = [80.5, 22.5];

export default function IndiaExplorer({ rbi, nhb, rbiPeriod, previewNode, initialSide }: { initialSide: ReactNode; previewNode?: ReactNode; rbi: CityRow[]; nhb: CityRow[]; rbiPeriod: string }) {
  const [layer, setLayerRaw] = useState<Layer>("growth");
  const [src, setSrcRaw] = useState<"rbi" | "nhb">("rbi");
  // The first view of the side card is server-rendered HTML (no client JS for 18 rows); the client list takes over only
  // once the visitor changes the layer or the source.
  const [touched, setTouched] = useState(false);
  const setLayer = (l: Layer) => { setTouched(true); setLayerRaw(l); };
  const setSrc = (s: "rbi" | "nhb") => { setTouched(true); setSrcRaw(s); };
  const [focus, setFocus] = useState<{ lng: number; lat: number; zoom: number; tip: string; n: number } | null>(null);
  const rows = (src === "rbi" ? rbi : nhb).filter((c) => c.yoy !== null);
  const ranked = useMemo(() => [...rows].sort((a, b) => (b.yoy ?? 0) - (a.yoy ?? 0)), [rows]);
  const tipOf = (c: CityRow) => src === "rbi" ? `${c.name}: ${pct(c.yoy ?? 0)} over the year (RBI, ${rbiPeriod}, derived from index values)` : nhbTip(c);
  const points = useMemo<MapPoint[]>(() => (layer !== "growth" ? [] : ranked.flatMap((c) => (c.lng === null || c.lat === null ? [] : [{ name: c.name, lng: c.lng, lat: c.lat, bin: binOf(c.yoy ?? 0), tip: tipOf(c) }]))),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [layer, ranked, src]);
  const polygons = useMemo(() => ({ url: "/geo/states.json", kind: "states" as const, highlight: "Gujarat" }), []);
  const unplaced = ranked.filter((c) => c.lng === null).length;

  const pick = (name: string) => {
    const c = ranked.find((r) => r.name === name);
    if (c && c.lng !== null && c.lat !== null) setFocus({ lng: c.lng, lat: c.lat, zoom: 5, tip: tipOf(c), n: Date.now() });
  };

  return (
    <div>
      <div className="toolbar">
        <Seg label="Map layer" value={layer} onChange={setLayer} items={[["growth", "Index growth (%)"], ["price", "Price level (₹/sqft)"], ["projects", "Projects (GujRERA count)"]]} />
        {layer === "growth" && <Seg label="Index source" value={src} onChange={setSrc} items={[["rbi", `RBI, ${rbi.length} cities`], ["nhb", `NHB, ${nhb.length} cities`]]} />}
      </div>
      <div className="split wide">
        <div>
          <MapView label={MAP_LABEL[layer]} center={CENTER} zoom={3.55} previewNode={previewNode} polygons={polygons} points={points} focus={focus} attribution="Outlines indicative" />
          <div className="legend" role="group" aria-label="Map legend" data-layer={layer}>
            {layer === "growth" && (
              <>
                <div className="row"><strong>Index growth</strong><span>% change over the year</span></div>
                <div className="row" style={{ marginTop: 6 }}>{BINS.map((b, i) => <span key={b[2]}><i className={`sw s${i + 1}`} />{b[2]}</span>)}</div>
                <div className="row" style={{ marginTop: 6 }}><span><i className="sw hatch" />Not yet measured</span><span><i className="sw" style={{ background: "var(--surface2)" }} />Deep data available (coverage, not a value)</span></div>
              </>
            )}
            {layer === "price" && (
              <>
                <div className="row" role="status" data-testid="map-nodata"><strong>Price level: no data yet</strong><span>No city has a published asking-price range, so the map shows no price points.</span></div>
                <div className="row" style={{ marginTop: 6 }}><span><i className="sw" style={{ background: "var(--surface2)" }} />Gujarat shading is Atlas deep-data coverage, not a price</span></div>
              </>
            )}
            {layer === "projects" && (
              <>
                <div className="row"><strong>Registered projects (GujRERA)</strong><span>Counts exist for Gujarat only</span></div>
                <div className="row" style={{ marginTop: 6 }}><span><i className="sw" style={{ background: "var(--surface2)" }} />Gujarat (highlighted): deep data available</span><span><i className="sw hatch" />Other states: not yet measured</span></div>
              </>
            )}
          </div>
        </div>
        {!touched ? (
          <ScrollRegion label="Ranking and details for the selected layer. Scroll to see all rows." onClick={(e) => { const b = (e.target as HTMLElement).closest<HTMLElement>("[data-pick]"); if (b?.dataset.pick) pick(b.dataset.pick); }}>{initialSide}</ScrollRegion>
        ) : (
        <ScrollRegion label="Ranking and details for the selected layer. Scroll to see all rows.">
          {layer === "growth" && (
            <>
              <h2>City ranking</h2>
              <p className="sub">
                {src === "rbi"
                  ? `RBI house price index (registered transactions), ${rbiPeriod} against a year earlier. City changes are derived from index values. The latest quarter is provisional.`
                  : nhbSubtitle(ranked)}
              </p>
              <RankList items={ranked.map((c) => ({ name: c.name, v: c.yoy ?? 0, note: src === "nhb" ? nhbRowNote(ranked, c) : undefined }))} unit="% change" fmt={pct} onPick={pick} />
              {unplaced > 0 && <p className="sub">{unplaced} cities have no map position yet and appear in the list only.</p>}
            </>
          )}
          {layer === "price" && (
            <>
              <h2>Asking price, ₹ per sqft</h2>
              <div className="empty"><strong>Tracking.</strong> No city price range yet. Ranges appear city by city as data arrives.</div>
            </>
          )}
          {layer === "projects" && (
            <>
              <h2>Registered projects, Gujarat only</h2>
              <p className="sub">GujRERA counts exist for Gujarat only. Other states are not yet measured. Counts are projects, not units.</p>
              <Link className="btn" href="/gujarat">Open Gujarat</Link>
            </>
          )}
        </ScrollRegion>
        )}
      </div>
    </div>
  );
}
