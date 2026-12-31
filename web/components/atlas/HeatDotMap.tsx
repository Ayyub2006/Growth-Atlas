/* "Sliced" heat map (Nash 2026-11-26): coloured dots on the OpenStreetMap basemap, one per place with a CHECKED position.
   Colour = typical flat asking price (five steps, low to high), size = listings behind it; grey = no price range yet.
   No boundaries are drawn (their source is unverified). The map loads only as it nears the screen; a table holds every
   number, and places without a checked position are counted, never placed by guesswork. */
import { mapCountLine } from "@/lib/heat-count";
import MapView, { type MapPoint, type Polygons } from "@/components/MapView";
import { previewHits } from "@/lib/preview-hit";
import AreaFinder from "@/components/atlas/AreaFinder";
import { placeable, safeFrame, splitByFrame } from "@/lib/boards/frame-split";
import MapPreview from "@/components/MapPreview";
import { boundaryPreview, extentOf } from "@/lib/preview";
import { dmy, inr } from "@/lib/format";

type Props = { neutral?: boolean; projects?: boolean; binRanges?: string[];
  /** replaces the default colour sentence / table headings for a map of another measure (e.g. source median asking prices); openList opens the table */
  legendText?: string; swipeText?: string; emptyValueText?: string; sizeText?: string; valueHeading?: string; basisHeading?: string; listLabel?: string; openList?: boolean;
  title: string; sub: string; label: string; center: [number, number]; zoom: number;
  points: MapPoint[]; unplaced: string[]; emptyNote?: string; context?: { polygons: Polygons; note: string; creditHref?: string };
  /** outlines drawn under the dots in the static preview (a shipped boundary file), so the card is never a blank box */
  backdrop?: { file: string; key: string; only?: string; fit?: "outline"; label?: string; outerLabel?: string }; pointCredit?: string; rows: { name: string; href?: string; value: string; n: number; basis: string | null; asOf: string | null }[]; source: string;
};

/** Server component: a static SVG (backdrop outlines + the same dots) shows at once; WebGL loads only near the viewport. */
export default async function HeatDotMap({ title, sub, label, center, zoom, points, unplaced, rows, source, emptyNote, context, backdrop, neutral, projects, binRanges, pointCredit, legendText, swipeText, emptyValueText, sizeText, valueHeading, basisHeading, listLabel, openList }: Props) {
  ({ points, unplaced } = placeable(points, unplaced)); // non-finite coordinates are not drawn and count as "no checked position"
  const pad = 0.04;
  const xs = points.map((p) => p.lng), ys = points.map((p) => p.lat);
  const bbox: [number, number, number, number] = xs.length ? [Math.min(...xs) - pad, Math.min(...ys) - pad, Math.max(...xs) + pad, Math.max(...ys) + pad] : [68.1, 20.1, 74.5, 24.75];
  // fit "outline": frame the backdrop (e.g. the 2016 wards) tightly; dots beyond it are counted, never silently cut
  const frame = backdrop?.fit === "outline" ? safeFrame(await extentOf(backdrop.file), bbox) : bbox; // malformed extent -> the points' own frame
  const preview = backdrop && points.length ? await boundaryPreview({ file: backdrop.file, key: backdrop.key, bbox: frame, only: backdrop.only }) : null;
  const { inside, outside: outer } = splitByFrame(points, frame); // beyond a fitted outline (e.g. Sanand, Bavla): listed, never drawn off-canvas
  const outside = outer.length;
  const dots = inside.map((p) => ({ key: p.name, lng: p.lng, lat: p.lat, bin: p.bin ?? -1, href: p.href, label: p.href ? `${p.name}: open the page` : p.name }));
  const tight = preview ? previewHits(preview, dots).tight : 0; // dots too close for a 24px tap: the table is their route
  return (
    <div className="b-c" style={{ flex: "1.5 1 540px" }}>
      <div>
        <h2 className="b-h" style={{ fontSize: "22px", fontWeight: 600, margin: 0 }}>{title}</h2>
        <p className="b-src" style={{ marginTop: "4px" }}>{sub}</p>
      </div>
      {tight > 0 && <p className="b-src" data-tight-note="" data-tight={tight} style={{ margin: 0 }}>Some places are close together on this map. <a href={`#${slugId(title)}-list`} style={{ color: "inherit", textDecoration: "underline" }}>Pick from the list instead</a>.</p>}
      {points.length === 0 ? (
        <p style={{ margin: 0, padding: "16px", borderRadius: "14px", background: "var(--k-bg-0E1A2C)", fontSize: "14px", color: "var(--k-text-C9D4E0)" }}>{emptyNote ?? "No place here has a checked map point yet; every one is listed in the table."}</p>
      ) : (
        <div className="mapframe mapframe-heat">
        <MapView label={label} center={center} zoom={zoom} basemap points={points} polygons={context?.polygons} {...(backdrop?.fit === "outline" ? { bbox: [[frame[0], frame[1]], [frame[2], frame[3]]] as [[number, number], [number, number]] } : { fitToPoints: true })}
          previewNode={preview ? <><MapPreview preview={preview} dots={dots} context={backdrop?.fit === "outline"} label={label} />{backdrop?.label && <span className="pvlabel">{backdrop.label}{outside ? ` · ${outside} ${outside === 1 ? "area lies" : "areas lie"} beyond these outlines, linked below the map` : ""}</span>}</> : <p style={{ margin: 0, padding: "16px", fontSize: "13px", color: "var(--k-text-A9B8C8)" }}>The map loads as you reach it. Every value is also in the table below.</p>}
          attribution={pointCredit ?? "Points © OpenStreetMap contributors"} />
      </div>
      )}
      {outer.length > 0 && backdrop?.fit === "outline" && (
        <nav aria-label="Areas beyond the map frame" data-outer-areas="" style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "4px 14px", fontSize: "13px" }}>
          <span style={{ color: "var(--k-text-A9B8C8)" }}>{backdrop.outerLabel ?? "Beyond the map outlines"}:</span>
          {outer.map((p) => p.href
            ? <a key={p.name} data-outer-item="" href={p.href} style={{ display: "inline-flex", alignItems: "center", minHeight: "24px", color: "var(--k-text-EAF0F6)", textDecoration: "underline" }}>{p.name}</a>
            : <span key={p.name} data-outer-item="">{p.name}</span>)}
        </nav>
      )}
      {neutral ? (
        <p data-neutral-legend="" style={{ margin: 0, fontSize: "12px", color: "var(--k-text-C9D4E0)" }}>Dots: area locations, neutral (no asking-price colour scale; no area has a flat range yet)</p>
      ) : <div data-legend-mode={projects ? "projects" : "price"} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px 14px", fontSize: "12px", color: "var(--k-text-C9D4E0)" }}>
        <span>{projects ? "Colour: registered projects matched to the area (GujRERA). Fewer" : (legendText ?? "Colour: middle of the flat asking band (typical with 20+ listings, else observed). Lower")}</span>
        <span aria-hidden="true" style={{ display: "flex", gap: "3px" }}>
          {["--s1", "--s2", "--s3", "--s4", "--s5"].map((v) => <span key={v} style={{ width: "22px", height: "10px", borderRadius: "3px", background: `var(${v})` }} />)}
        </span>
        <span>{projects ? "More" : "Higher"}</span>
        <span style={{ display: "flex", alignItems: "center", gap: "6px" }}><span aria-hidden="true" style={{ width: "10px", height: "10px", borderRadius: "50%", background: "var(--k-bg-5B7389)" }} />{projects ? "No project count yet" : (emptyValueText ?? "No flat range yet")}</span>
        <span>{projects ? "Bigger dot = more projects (not units, demand or prices)" : (sizeText ?? "Bigger dot = more listings")}</span>
        {projects && <span data-bin-ranges="" style={{ flexBasis: "100%" }}>Colour steps are relative to the {points.length} areas of this city with a checked position, not comparable with other cities. Projects per step, lowest to highest: {binRanges?.join(" · ")}. Exact counts are in the table.</span>}
      </div>}
      {context && <p className="b-src" data-ward-note="">{context.note}{context.creditHref && <> <a href={context.creditHref} style={{ color: "inherit", textDecoration: "underline" }}>Source, licence and changes</a></>}</p>}
      {/* closed by default (an open 79-row table made the card 5,581px tall at 390px). The tight-dot caption links to THIS
          element: with JS the site-wide hash handler opens it and focuses the summary; without JS the jump lands on the
          summary, which names the action. Every row stays in the DOM. */}
      {rows.length > 20 && <AreaFinder tableId={`${slugId(title)}-list`} total={rows.length} />}
      <details id={`${slugId(title)}-list`} open={openList} style={{ scrollMarginTop: "12px" }}>
        <summary className="b-tb" style={{ display: "inline-flex", alignItems: "center", listStyle: "none" }}>{listLabel ?? "Open area table"} ({rows.length} {rows.length === 1 ? "place" : "places"})</summary>
        {swipeText ? <p className="b-src only-narrow" data-swipe-note="" style={{ margin: "8px 0 0" }}>{swipeText}</p> : null}
        <div style={{ overflowX: "auto" }} tabIndex={0} role="region" aria-label={`${label}, table`}>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "13px", marginTop: "10px", minWidth: "300px" }} aria-label={label}>
          <thead><tr><th style={{ textAlign: "left", padding: "6px 8px 6px 0", color: "var(--k-text-A9B8C8)" }}>Place</th><th style={{ textAlign: "left", padding: "6px 8px 6px 0", color: "var(--k-text-A9B8C8)" }}>{projects ? "Registered projects (matched)" : (valueHeading ?? "Flat asking band")}</th><th style={{ textAlign: "left", padding: "6px 8px 6px 0", color: "var(--k-text-A9B8C8)" }}>{projects ? "Source, as of" : (basisHeading ?? "Basis, date")}</th>{!projects && <th style={{ textAlign: "right", padding: "6px 0", color: "var(--k-text-A9B8C8)" }}>Listings</th>}</tr></thead>
          <tbody>{rows.map((r) => <tr key={r.name} data-area={r.name.toLowerCase()}><td style={{ padding: "6px 8px 6px 0", borderTop: "1px solid var(--k-border-1A2B42)" }}>{r.href ? <a href={r.href} style={{ color: "var(--k-text-EAF0F6)", textDecoration: "underline", display: "inline-block", minHeight: "24px" }}>{r.name}</a> : r.name}</td><td style={{ padding: "6px 8px 6px 0", borderTop: "1px solid var(--k-border-1A2B42)" }}>{r.value}</td><td style={{ padding: "6px 8px 6px 0", borderTop: "1px solid var(--k-border-1A2B42)", color: "var(--k-text-A9B8C8)" }}>{r.basis ? `${r.basis}, ${dmy(r.asOf)}` : "–"}</td>{!projects && <td style={{ padding: "6px 0", borderTop: "1px solid var(--k-border-1A2B42)", textAlign: "right" }}>{r.n ? inr(r.n) : "none"}</td>}</tr>)}</tbody>
        </table>
        </div>
      </details>
      <p className="b-src" data-count-line="">{mapCountLine({ rows: rows.length, checked: points.length, shown: inside.length, linked: outer.length, unplaced: unplaced.length, framed: backdrop?.fit === "outline" })} · {source}</p>
    </div>
  );
}

const slugId = (t: string) => t.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
