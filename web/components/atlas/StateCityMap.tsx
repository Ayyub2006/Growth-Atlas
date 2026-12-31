/* State city map for states without verified district polygons (Codex 2026-11-26): the Survey of India state outline with a
   dot per index city at a checked GeoNames point (inside its own state polygon), each dot a link; unplotted cities listed. */
import MapPreview from "@/components/MapPreview";
import points from "@/lib/data/index-city-points.json";
import { slugify } from "@/lib/format";
import { bboxOfOne, boundaryPreview } from "@/lib/preview";
import { previewHits } from "@/lib/preview-hit";

// states with a verified Survey of India district layer (web/public/geo/PROVENANCE.json): drawn as CONTEXT outlines only.
// Districts are not pages and are never linked; the city dots link (backlog 27).
const DISTRICT_FILES: Record<string, string> = { Maharashtra: "maharashtra-districts.json", Karnataka: "karnataka-districts.json", "Uttar Pradesh": "uttar-pradesh-districts.json", "West Bengal": "west-bengal-districts.json" };
/** Visible short-line wording when the source outlines predate a current district split (never imply current shapes). */
const DISTRICT_SHORT: Record<string, string> = { Karnataka: "30 source district outlines; Vijayanagara is not separate here and remains within the Ballari outline" };
/** Per-state disclosure for the district layer (names, splits the 2025 source predates). Shown in "Map sources and coverage". */
const DISTRICT_NOTES: Record<string, string> = {
  Maharashtra: "three districts carry their current names (Ahilyanagar, Chhatrapati Sambhajinagar, Dharashiv; the source file uses Ahmednagar, Aurangabad, Osmanabad).",
  Karnataka: "the source has 30 district outlines; Karnataka now has 31 districts, and Vijayanagara, carved out of Ballari, is not drawn separately but lies inside the Ballari outline. Names are as in the source file.",
  "Uttar Pradesh": "75 district outlines with the names in the source file (Ayodhya, Prayagraj).",
  "West Bengal": "23 district outlines, matching the 23 districts in the West Bengal government directory; eight source spellings are shown in their official form (for example the source's \"24 Paraganas North\" is North 24 Parganas).",
};

const P = (points as { points: Record<string, { lng: number; lat: number }> }).points;

/** SIGNED year-over-year NHB RESIDEX change (one series, one quarter; see the state page). A diverging scale with its own
 *  colours (app/boards-mobile.css .yoy-heat), so a decline never reads as "fewer" on the teal registration scale. */
const YOY_BINS = [
  { label: "decline (below −1%)", max: -1, color: "var(--yoy-1)" },
  { label: "roughly flat (−1% to +1%)", max: 1, color: "var(--yoy-2)" },
  { label: "growth (+1% to +5%)", max: 5, color: "var(--yoy-3)" },
  { label: "strong growth (+5% or more)", max: Infinity, color: "var(--yoy-4)" },
];
const yoyBin = (v: number) => YOY_BINS.findIndex((b) => v < b.max);

export default async function StateCityMap({ state, cities, heat }: { state: string; cities: string[]; heat?: { period: string; values: Record<string, number> } | null }) {
  const bbox = await bboxOfOne("states.json", "name", state).catch(() => null);
  if (!bbox) return null;
  const dpreview = DISTRICT_FILES[state] ? await boundaryPreview({ file: DISTRICT_FILES[state], key: "district", bbox }) : null;
  // a district layer that comes back empty (not shipped, unreadable) never removes the map: fall back to the state outline
  const dfile = dpreview?.paths.length ? DISTRICT_FILES[state] : undefined;
  const preview = dfile ? dpreview! : await boundaryPreview({ file: "states.json", key: "name", bbox, only: state });
  if (!preview.paths.length) return null;
  const placed = cities.filter((c) => P[`${state}|${c}`]);
  const unplaced = cities.filter((c) => !P[`${state}|${c}`]);
  const dots = placed.map((c) => {
    const v = heat?.values[c];
    return { key: c, lng: P[`${state}|${c}`].lng, lat: P[`${state}|${c}`].lat, bin: heat ? (v == null ? -1 : yoyBin(v)) : 4, href: `/${slugify(state)}/${slugify(c)}`,
      label: heat && v != null ? `${c}: open the city page (NHB RESIDEX ${v > 0 ? "+" : ""}${v.toFixed(1)}% over the year to ${heat.period})` : `${c}: open the city page` };
  });
  const tight = previewHits(preview, dots).tight; // dots too close to tap reliably on a phone
  return (
    <div className={`card${heat ? " yoy-heat" : ""}`} id="city-map" data-state-map="">
      <h2>Where the indexed cities are</h2>
      <p className="sub" style={{ margin: "0 0 8px" }}>Tap a city dot to open its page{dfile ? "; district outlines are for orientation and are not pages" : ""}.{tight > 0 ? <> Some dots are close together: <a href="#cities" data-tight-note="" data-tight={tight} style={{ textDecoration: "underline", display: "inline-block", minHeight: "24px" }}>pick a city from the list</a>.</> : null}</p>
      <div className="mapframe" style={{ position: "relative", height: "clamp(260px, 70vw, 420px)", overflow: "hidden" }}>
        <MapPreview preview={preview} dots={dots} context label={`${state}: cities with a price index`} />
      </div>
      {tight > 0 && (
        // Dots that crowd each other keep small, collision-safe tap circles (lib/preview-hit.ts); a thumb cannot hit them reliably.
        // The picker puts every city one 44px tap away, right under the map, instead of relying on a text link further down.
        <nav data-city-chooser="" aria-label={`Pick a city in ${state}`} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "4px 8px", marginTop: "8px" }}>
          <span className="sub" style={{ margin: 0 }}>Dots close together are hard to tap. Pick a city:</span>
          {cities.map((c) => <a key={c} href={`/${slugify(state)}/${slugify(c)}`} style={{ display: "inline-flex", alignItems: "center", minHeight: "44px", padding: "0 12px", border: "1px solid var(--k-border-1A2B42)", borderRadius: "12px", color: "inherit", fontWeight: 600, textDecoration: "none" }}>{c}</a>)}
        </nav>
      )}
      {heat && (
        <div data-yoy-legend="" aria-label={`Legend: NHB RESIDEX year-over-year change, ${heat.period}`} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "6px 12px", fontSize: "12px", marginTop: "8px" }}>
          <span style={{ fontWeight: 600 }}>Dot colour: NHB RESIDEX (lender valuations), change over the year to {heat.period}</span>
          {YOY_BINS.map((b) => <span key={b.label} style={{ display: "inline-flex", alignItems: "center", gap: "4px" }}><span aria-hidden="true" style={{ width: "10px", height: "10px", borderRadius: "50%", background: b.color }} />{b.label}</span>)}
          <span style={{ display: "inline-flex", alignItems: "center", gap: "4px" }}><span aria-hidden="true" style={{ width: "10px", height: "10px", borderRadius: "50%", background: "var(--yoy-none)" }} />no NHB value for that quarter</span>
          <span className="sub" style={{ flexBasis: "100%", margin: 0 }}>One series and one quarter for every coloured dot. This is a price-index change, not a ₹ price level, and it describes the city, not its district.</span>
        </div>
      )}
      <p className="sub" style={{ marginTop: "8px" }} data-map-coverage="">{placed.length} of {cities.length} cities plotted{dfile ? ` · ${DISTRICT_SHORT[state] ?? "Survey of India district outlines"}` : " · Survey of India state outline"}{heat ? ` · NHB RESIDEX ${heat.period}` : ""}.</p>
      <details data-map-sources="" style={{ marginTop: "4px" }}>
        <summary style={{ cursor: "pointer", minHeight: "44px", display: "inline-flex", alignItems: "center", fontSize: "13px", fontWeight: 600 }}>Map sources and coverage</summary>
        <p className="sub" style={{ margin: "4px 0 0" }}>{placed.length} of {cities.length} cities plotted at their GeoNames points (CC BY 4.0), each checked to lie inside the Survey of India outline of {state}. {dfile ? `District outlines: Survey of India via the National Water Data Portal (2025 dataset; licence listed as "Other (Open)"); ${DISTRICT_NOTES[state] ?? ""}` : `District boundaries for ${state} are not shown yet.`}{unplaced.length ? ` Not plotted yet (indexed city pages, listed below with links): ${unplaced.join(", ")}.` : ""}</p>
      </details>
    </div>
  );
}
