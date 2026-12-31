"use client";
import Link from "next/link";
import { useMemo, useState, type ReactNode } from "react";
import { inr, pct } from "@/lib/format";
import MapView, { type MapPoint } from "./MapView";
import GujaratPipeline, { NO_RECORDS } from "./GujaratPipeline";
import RankList from "./RankList";
import ScrollRegion from "./ScrollRegion";
import Seg from "./Seg";
import { GROWTH_BIN_LABELS, nhbRowNote, nhbSubtitle, nhbTip } from "@/lib/index-labels";

export type DistrictRowUi = { name: string; total: number | null; future: number | null };
export type GujCity = { name: string; lng: number | null; lat: number | null; yoy: number | null; period: string };
type Layer = "pipeline" | "growth" | "price";
const BIN = [0, 50, 200, 500, 1000];
const LABELS = ["Under 50", "50 to 199", "200 to 499", "500 to 999", "1,000 and above"];
const bi = (n: number) => BIN.reduce((r, t, i) => (n >= t ? i : r), 0);
const CENTER: [number, number] = [71.6, 22.3];

export default function GujaratExplorer({ initialSide, districts, absent, cities, hasDistrictData, previewNode }: { previewNode?: ReactNode; initialSide: ReactNode; districts: DistrictRowUi[]; absent: string[]; cities: GujCity[]; hasDistrictData: boolean }) {
  const [layer, setLayerRaw] = useState<Layer>("pipeline");
  // The first view of the side card is server-rendered HTML; the client takes over only once the layer changes.
  const [touched, setTouched] = useState(false);
  const setLayer = (l: Layer) => { setTouched(true); setLayerRaw(l); };
  const [focus, setFocus] = useState<{ lng: number; lat: number; zoom: number; tip: string; n: number } | null>(null);
  const polygons = useMemo(() => ({
    url: "/geo/districts.json", kind: "districts" as const,
    plain: layer !== "pipeline", // district fills/hatch are the Projects layer only; Growth and Price show neutral outlines
    fills: layer === "pipeline" ? Object.fromEntries(districts.filter((d) => d.future !== null).map((d) => [d.name, { bin: bi(d.future ?? 0), tip: `${d.name}: ${inr(d.future ?? 0)} projects list a future declared completion date, of ${d.total === null ? "an unknown total" : inr(d.total)} registered` }])) : undefined,
  }), [districts, layer]);
  const points = useMemo<MapPoint[]>(() => layer !== "growth" ? [] : cities.flatMap((c) => c.lng === null || c.lat === null || c.yoy === null ? [] : [{ name: c.name, lng: c.lng, lat: c.lat, bin: c.yoy < 0 ? 0 : c.yoy < 5 ? 1 : c.yoy < 10 ? 2 : c.yoy < 20 ? 3 : 4, r: 9, tip: nhbTip(c) }]), [cities, layer]);
  const pick = (name: string) => { const c = cities.find((x) => x.name === name); if (c && c.lng !== null && c.lat !== null) setFocus({ lng: c.lng, lat: c.lat, zoom: 7, tip: name, n: Date.now() }); };
  const MAP_LABEL: Record<Layer, string> = {
    pipeline: "Map of Gujarat districts. The ranking list is the text alternative.",
    growth: "Map of Gujarat with observed city points. The ranking list is the text alternative.",
    price: "Map of Gujarat. No Gujarat city has a published asking-price range yet, so no price points are plotted.",
  };
  const rankedCities = cities.filter((c) => c.yoy !== null).sort((a, b) => (b.yoy ?? 0) - (a.yoy ?? 0));
  const layers: [Layer, string][] = [["pipeline", "Projects (GujRERA count)"], ["growth", "Index growth (%)"], ["price", "Price level (₹/sqft)"]];

  return (
    <div>
      <div className="toolbar">
        <Seg label="Map layer" value={layer} onChange={setLayer} items={layers} />
      </div>
      <div className="split wide">
        <div>
          <MapView label={MAP_LABEL[layer]} center={CENTER} zoom={6.1} previewNode={previewNode} polygons={polygons} points={points} focus={focus} attribution="Outlines indicative" />
          <div className="legend" role="group" aria-label="Map legend" data-layer={layer}>
            {layer === "pipeline" && (
              <>
                <div className="row"><strong>Future declared completion, by district</strong><span>projects (GujRERA count, not units)</span></div>
                <div className="row" style={{ marginTop: 6 }}>{LABELS.map((l, i) => <span key={l}><i className={`sw s${i + 1}`} />{l}</span>)}</div>
                <div className="row" style={{ marginTop: 6 }}><span><i className="sw hatch" />{NO_RECORDS[0].toUpperCase() + NO_RECORDS.slice(1)}</span></div>
                <div className="row legend-hint">Outline preview: district colours appear when the interactive map loads.</div>
              </>
            )}
            {layer === "growth" && (
              <>
                <div className="row"><strong>Index growth</strong><span>% change over the year, by city (NHB RESIDEX)</span></div>
                <div className="row" style={{ marginTop: 6 }}>{GROWTH_BIN_LABELS.map((l, i) => <span key={l}><i className={`sw s${i + 1}`} />{l}</span>)}</div>
              </>
            )}
            {layer === "price" && (
              <div className="row" role="status" data-testid="map-nodata"><strong>Price level: no data yet</strong><span>No Gujarat city has a published asking-price range, so the map shows no price points.</span></div>
            )}
          </div>
        </div>
        {!touched ? <ScrollRegion label="Ranking and details for the selected layer. Scroll to see all rows.">{initialSide}</ScrollRegion> : (
        <ScrollRegion label="Ranking and details for the selected layer. Scroll to see all rows.">
          {layer === "pipeline" && <GujaratPipeline districts={districts} absent={absent} hasDistrictData={hasDistrictData} />}
          {layer === "growth" && (
            <>
              <h2>City ranking, index growth</h2>
              <p className="sub">{nhbSubtitle(rankedCities)}</p>
              <RankList items={rankedCities.map((c) => ({ name: c.name, v: c.yoy ?? 0, note: nhbRowNote(rankedCities, c) }))} unit="% change" fmt={pct} onPick={pick} />
            </>
          )}
          {layer === "price" && (
            <>
              <h2>Asking price, ₹ per sqft</h2>
              <div className="empty"><strong>Tracking.</strong> No Gujarat city has a published asking-price range yet.</div>
            </>
          )}
        </ScrollRegion>
        )}
      </div>
      <div style={{ marginTop: 16 }}><Link className="btn" href="/gujarat/ahmedabad">Open Ahmedabad</Link></div>
    </div>
  );
}
