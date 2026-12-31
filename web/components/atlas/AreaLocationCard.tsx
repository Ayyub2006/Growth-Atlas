/* Area location context (2026-11-26): where this area sits in its city, as a POINT (OSM place point, checked), never an
   area boundary. Ahmedabad shows the dated 2016 AMC ward outlines as context. Static SVG only (no WebGL on area pages).
   An area without a checked position says so; nothing is placed or outlined by guesswork. */
import MapPreview from "@/components/MapPreview";
import { previewHits } from "@/lib/preview-hit";
import type { Sibling } from "@/lib/area-siblings";
import { districtNote } from "@/lib/area-district";
import { areaPoint, areaPointsFor } from "@/lib/coords-osm";
import { districtMarketByName, scopeNote } from "@/lib/district-markets";
import { boundaryPreview, extentOf } from "@/lib/preview";

/** Nearby text links: the closest linked siblings, so the map's area->area hop also exists as plain text. */
const NEARBY = 6;

export default async function AreaLocationCard({ area, cityName, cityHref, siblings = {}, index = [] }: { area: string; cityName: string; cityHref: string; siblings?: Record<string, string>; index?: Sibling[] }) {
  const me = areaPoint(cityName, area);
  const dn = districtNote(cityName, area); // an Ahmedabad-market area in another district (backlog 20 taxonomy review) // city-qualified: a same-named area elsewhere never borrows an Ahmedabad point
  const wards = cityName === "Ahmedabad";
  // Surat (2026-11-27): areas are the Surat DISTRICT market (GujRERA Surat-district filings); the backdrop is the Survey of
  // India Surat district outline, context only, and some places lie beyond Surat Municipal Corporation limits.
  const market = districtMarketByName(cityName);
  const others = Object.entries(areaPointsFor(cityName)).filter(([n]) => n !== area);
  let body: React.ReactNode;
  if (me && (wards || market)) {
    const frame = wards ? ((await extentOf("ahmedabad-wards-2016.json")) ?? [72.4, 22.9, 72.75, 23.2]) : (market!.frame ?? [me[0] - 0.15, me[1] - 0.15, me[0] + 0.15, me[1] + 0.15]);
    const box: [number, number, number, number] = [Math.min(frame[0], me[0] - 0.02), Math.min(frame[1], me[1] - 0.02), Math.max(frame[2], me[0] + 0.02), Math.max(frame[3], me[1] + 0.02)];
    const preview = wards ? await boundaryPreview({ file: "ahmedabad-wards-2016.json", key: "ward", bbox: box }) : await boundaryPreview({ file: "gujarat-districts.json", key: "district", bbox: box, only: market!.district });
    // a neighbour dot links only to a verified page in this city (siblings); others stay inert context points
    // only points inside the ward frame are drawn: a dot outside it is clipped, and a clipped LINK is an invisible focus stop
    // (Third Eye: Adalaj, Bavla, Dholka, Gandhinagar, Kalol, Sanand fell outside Paldi's frame). They stay in the text index.
    const inFrame = ([, [lng, lat]]: [string, [number, number]]) => lng >= box[0] && lng <= box[2] && lat >= box[1] && lat <= box[3];
    const drawn = new Set(others.filter(inFrame).map(([n]) => n));
    const dots = [...others.filter(inFrame).map(([n, [lng, lat]]) => ({ key: n, lng, lat, bin: -1, ...(siblings[n] ? { href: siblings[n], label: `${n}: open the page` } : {}) })), { key: area, lng: me[0], lat: me[1], bin: 4, current: true }];
    const near = others.filter(([n]) => siblings[n]).map(([n, [lng, lat]]) => ({ n, d: Math.hypot((lng - me[0]) * Math.cos((me[1] * Math.PI) / 180), lat - me[1]) }))
      .sort((a, b) => a.d - b.d || a.n.localeCompare(b.n)).slice(0, NEARBY);
    const tight = previewHits(preview, dots).tight; // dots too close to tap reliably on a phone
    // EVERY same-city page, drawn or not, same-name pages kept apart (index = siblingLinks().index, by slug)
    const beyond = index.filter((s) => !(drawn.has(s.name) && siblings[s.name] === s.href)).length; // not drawn as THIS page's dot
    body = (
      <>
      {index.length > 0 && <a className="skip-map" href="#area-index">Skip the map: area list</a>}
      <div className="mapframe" style={{ position: "relative", height: "clamp(240px, 60vw, 320px)", overflow: "hidden" }} data-area-map="">
        <MapPreview preview={preview} dots={dots} context label={`Where ${area} is in ${cityName}`} />
      </div>
      </>
    );
    // the caption sits BELOW the frame: inside it, it covered the top of the map and hid northern areas' markers
    body = (
      <>
        {body}
        <p className="sub" data-area-caption="" style={{ margin: "8px 0 0" }}>{area} is the ringed, labelled point: a location, not an area boundary. {wards ? "Ward outlines are the AMC wards of 2016, context only: not today’s city boundary, and some listed areas lie outside them." : `The outline is ${market!.district} district (Survey of India), context only. ${scopeNote(market!)}`}{near.length ? " Linked dots open their area pages." : ""}</p>
        {/* the exact count stays in data-tight (diagnostics/tests), not in the visible copy (Third Eye: it read as broken) */}
        {tight > 0 && <p className="b-src" data-tight-note="" data-tight={tight} style={{ margin: "4px 0 0" }}>Some places are close together on this map. <a href="#area-index" style={{ color: "inherit", textDecoration: "underline", display: "inline-block", minHeight: "24px" }}>Open the complete area list below</a>.</p>}
        {near.length > 0 && (
          <p className="b-src" data-area-nearby="" style={{ margin: "4px 0 0", display: "flex", flexWrap: "wrap", gap: "0 12px", alignItems: "center" }}>
            <span>Nearby:</span>
            {near.map(({ n }) => <a key={n} href={siblings[n]} style={{ color: "inherit", textDecoration: "underline", display: "inline-flex", alignItems: "center", minHeight: "24px" }}>{n}</a>)}
          </p>
        )}
        {index.length > 0 && (
          // the complete text route to every linked dot (crowded dots are not reliably tappable at phone width)
          <details id="area-index" data-area-index="" style={{ marginTop: "8px", scrollMarginTop: "12px" }}>
            <summary className="b-tb" style={{ display: "inline-flex", alignItems: "center", gap: "6px", listStyle: "none" }}><span aria-hidden="true" className="disc-mark">▸</span>All {index.length} other {cityName} area pages</summary>
            {beyond > 0 && <p className="b-src" data-area-beyond={beyond} style={{ margin: "8px 0 0" }}>{beyond === 1 ? "One is" : `${beyond} are`} not drawn as a link on the map (outside this map frame, no checked map point yet, or a name shared with another area), so {beyond === 1 ? "it is" : "they are"} listed here only.</p>}
            <ul style={{ margin: "8px 0 0", padding: 0, listStyle: "none", display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(140px, 1fr))", gap: "2px 12px", fontSize: "14px" }}>
              {index.map((s) => <li key={s.slug}><a href={s.href} style={{ color: "inherit", textDecoration: "underline", display: "inline-flex", alignItems: "center", minHeight: "32px" }}>{s.label}</a></li>)}
            </ul>
          </details>
        )}
      </>
    );
  } else if (me) {
    body = <p className="b-src" data-area-map="">{area} is at {me[1].toFixed(3)}° N, {me[0].toFixed(3)}° E (OpenStreetMap place point): a location, not an area boundary.</p>;
  } else {
    body = <p className="b-src" data-area-map="">Location unverified: {area} has no checked map position yet, so it is not placed on a map. Its figures below still apply.{market ? ` ${scopeNote(market)}` : ""} <a href={`${cityHref}#map`} style={{ color: "inherit", textDecoration: "underline" }}>All {cityName} area pages</a></p>;
  }
  return (
    <section style={{ padding: "48px 0 0" }} id="where">
      <div className="b-w">
        <div className="b-c">
          <div className="b-h" style={{ fontSize: "20px", fontWeight: 600 }}>Where {area} is</div>
          {dn && <p data-district-note="" style={{ margin: 0, fontSize: "14px" }}><b>{area} is in {dn.district} district.</b> It is listed with the {cityName} market because listings group it there; this is not an administrative boundary. Source: <a href={dn.sourceUrl} rel="noopener noreferrer" style={{ color: "inherit", textDecoration: "underline", display: "inline-block", minHeight: "24px" }}>{dn.source}</a>.</p>}
          {body}
          {me && <p className="b-src">Positions: {market ? "OpenStreetMap place points (ODbL) and GeoNames (CC BY 4.0)" : "OpenStreetMap place points (ODbL)"}, checked against the place and its district. {wards ? "Ward outlines: AMC wards as of 2016 (DataMeet, CC BY-SA 2.5 India); areas added in 2020 lie outside them. " : ""}<a href={`${cityHref}#map`} style={{ color: "inherit", textDecoration: "underline" }}>See every area on the {cityName} map</a></p>}
        </div>
      </div>
    </section>
  );
}
