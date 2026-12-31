/* JobLens-style choropleth card (Nash 2026-11-26): verified polygons, ONE stated metric in five labelled numeric bins,
   neutral fill for no data, hover tooltip, click and table links, credit + disclosure. Optional point layer (e.g. cities). */
import MapView, { type Fill, type MapPoint } from "@/components/MapView";
import { previewHits } from "@/lib/preview-hit";
import MapPreview from "@/components/MapPreview";
import { boundaryPreview } from "@/lib/preview";

const SCALE = ["--s1", "--s2", "--s3", "--s4", "--s5"];
export type ChoroRow = { name: string; href?: string; value: string; bin: number | null; tip: string };

type Props = {
  dataAttr: string; title: string; sub: string; label: string; url: string; kind: "states" | "districts";
  bbox: [[number, number], [number, number]]; center: [number, number]; zoom: number;
  bins: readonly { label: string }[]; rows: ChoroRow[];
  columns: [string, string]; credit: string; note: string; points?: MapPoint[]; frameClass: string;
  listHref?: string; // where the linked list of the dots lives (shown when dots are too close to tap)
  fills?: Record<string, Fill>; // explicit per-polygon fills (footprints that differ from rows); else one fill per row
  noneLabel?: string; // what the hatch means for THIS metric (default "None yet")
  anchorId?: string;
  skipTo?: { href: string; label: string }; // keyboard bypass past the preview's state links (shown on focus only)
};

/** Server component: the static SVG choropleth (same file, same bins) shows at once; WebGL loads only near the viewport. */
export default async function PolygonChoropleth(p: Props) {
  const fills: Record<string, Fill> = p.fills ?? Object.fromEntries(p.rows.map((r) => [r.name, { bin: r.bin, href: r.href, tip: r.tip }]));
  const bins = Object.fromEntries(Object.entries(fills).filter(([, f]) => f.bin != null).map(([k, f]) => [k, f.bin as number]));
  const links = Object.fromEntries(Object.entries(fills).filter(([, f]) => f.href).map(([k, f]) => [k, { href: f.href!, label: `${k}: open the page` }]));
  const preview = await boundaryPreview({ file: p.url.replace("/geo/", ""), key: p.kind === "states" ? "name" : "district", bbox: [p.bbox[0][0], p.bbox[0][1], p.bbox[1][0], p.bbox[1][1]], bins, links });
  const pdots = (p.points ?? []).map((d) => ({ key: d.name, lng: d.lng, lat: d.lat, bin: 4, href: d.href, label: d.href ? `${d.name}: open the city page` : d.name }));
  const tight = p.listHref ? previewHits(preview, pdots).tight : 0;
  return (
    <div className="b-c" id={p.anchorId} style={{ flex: "1.5 1 520px", scrollMarginTop: "12px" }} {...{ [`data-${p.dataAttr}`]: "" }}>
      <div>
        <h2 className="b-h" style={{ fontSize: "22px", fontWeight: 600, margin: 0 }}>{p.title}</h2>
        <p className="b-src" style={{ marginTop: "4px" }}>{p.sub}</p>
      </div>
      {tight > 0 && <p className="b-src" data-tight-note="" data-tight={tight} style={{ margin: 0 }}>Some city dots are close together on this map. <a href={p.listHref} style={{ color: "inherit", textDecoration: "underline" }}>Pick a city from the list</a>.</p>}
      {p.skipTo && <a className="skip-map" href={p.skipTo.href}>{p.skipTo.label}</a>}
      <div className={`mapframe ${p.frameClass}`}>
        <MapView label={p.label} center={p.center} zoom={p.zoom} bbox={p.bbox} points={p.points}
          polygons={{ url: p.url, kind: p.kind, choropleth: true, fills, credit: p.credit }}
          previewNode={<MapPreview preview={preview} dots={pdots} label={p.label} />} />
      </div>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px 12px", fontSize: "12px", color: "var(--k-text-C9D4E0)" }} aria-label={`Legend: ${p.title}`}>
        <span>Fewer</span>
        {p.bins.map((b, i) => (
          <span key={b.label} style={{ display: "inline-flex", alignItems: "center", gap: "4px" }}>
            <span aria-hidden="true" style={{ width: "18px", height: "10px", borderRadius: "3px", background: `var(${SCALE[i]})` }} />{b.label}
          </span>
        ))}
        <span>More</span>
        <span style={{ display: "inline-flex", alignItems: "center", gap: "4px" }}><span aria-hidden="true" className="swatch-none" style={{ width: "18px", height: "10px", borderRadius: "3px", border: "1px solid var(--k-border-5B7389)" }} />{p.noneLabel ?? "None yet"} (hatched)</span>
      </div>
      <details id={`${p.dataAttr}-table`}>
        <summary className="b-tb" style={{ display: "inline-flex", alignItems: "center", listStyle: "none" }}>Table: all {p.rows.length}</summary>
        <div style={{ overflowX: "auto" }} tabIndex={0} role="region" aria-label={`${p.title}, table`}>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "13px", marginTop: "10px", minWidth: "280px" }}>
            <thead><tr><th style={{ textAlign: "left", padding: "6px 8px 6px 0", color: "var(--k-text-A9B8C8)" }}>{p.columns[0]}</th><th style={{ textAlign: "right", padding: "6px 0", color: "var(--k-text-A9B8C8)" }}>{p.columns[1]}</th></tr></thead>
            <tbody>{p.rows.map((r) => (
              <tr key={r.name}>
                <td style={{ padding: "6px 8px 6px 0", borderTop: "1px solid var(--k-border-1A2B42)" }}>{r.href ? <a href={r.href} style={{ color: "var(--k-text-EAF0F6)", textDecoration: "underline", display: "inline-block", minHeight: "24px" }}>{r.name}</a> : r.name}</td>
                <td style={{ padding: "6px 0", borderTop: "1px solid var(--k-border-1A2B42)", textAlign: "right" }}>{r.value}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </details>
      <p className="b-src">{p.note}</p>
    </div>
  );
}
