import type { Preview } from "@/lib/preview";
import { previewHits } from "@/lib/preview-hit";

export type PreviewDot = { key: string; lng: number; lat: number; bin: number; href?: string; label?: string; current?: boolean };

/** The static boundary preview, rendered on the server: the browser hydrates none of it. */
/** Shapes and dots that carry an href are native SVG links (one tap, keyboard focusable, named), working before any JS.
 *  Shapes without an href (districts, 2016 wards) are drawing only: they are not pages, so they never pretend to link. */
export default function MapPreview({ preview, dots = [], context = false, label }: { preview: Preview; dots?: PreviewDot[]; context?: boolean; label?: string }) {
  if (preview.paths.length === 0) return null; // boundary geometry withheld (lib/geo-shipped.ts): no empty frame, no dots on nothing
  const vb = preview.viewBox.split(" ").map(Number);
  const r = Math.max(vb[2], vb[3]) * 0.012;
  const shaded = preview.paths.some((p) => p.bin != null);
  const linked = preview.paths.some((p) => p.href) || dots.some((d) => d.href);
  const exposed = linked || dots.some((d) => d.current); // a named "you are here" marker must reach the accessibility tree
  const xy = (d: PreviewDot) => ({ x: (d.lng - preview.minx) * preview.cos, y: preview.maxy - d.lat });
  const hits = previewHits(preview, dots).radii; // non-overlapping tap circles (lib/preview-hit)  // a choropleth: unshaded areas mean no records, not zero
  return (
    <svg className={`mappreview${linked ? " linked" : ""}`} viewBox={preview.viewBox} preserveAspectRatio="xMidYMid meet" focusable="false"
      {...(exposed ? { role: "group", "aria-label": label ?? "Map" } : { "aria-hidden": true })}>
      {shaded && <defs><pattern id="pvhatch" patternUnits="userSpaceOnUse" width={(vb[2] / 90).toFixed(3)} height={(vb[2] / 90).toFixed(3)} patternTransform="rotate(45)"><rect width="100%" height="100%" className="pvhatch-bg" /><line x1="0" y1="0" x2="0" y2={(vb[2] / 90).toFixed(3)} className="pvhatch-line" /></pattern></defs>}
      {preview.paths.map((p, i) => {
        const cls = context ? "pv ctx" : p.bin != null ? `pv b${p.bin}` : shaded ? "pv nd" : p.hi ? "pv hi" : "pv";
        return p.href ? <a key={i} href={p.href} aria-label={p.label ?? p.name}><path d={p.d} className={cls} /></a> : <path key={i} d={p.d} className={cls} />;
      })}
      {dots.filter((d) => !d.current).map((d) => {
        const { x, y } = xy(d);
        const c = <circle cx={x.toFixed(4)} cy={y.toFixed(4)} r={(d.href ? r * 1.25 : r).toFixed(3)} className={`pvdot s${d.bin + 1}`} />;
        return d.href
          ? <a key={d.key} href={d.href} aria-label={d.label ?? d.key}><circle cx={x.toFixed(4)} cy={y.toFixed(4)} r={hits.get(d.href)!.toFixed(3)} className="pvhit" />{c}</a>
          : <g key={d.key}>{c}</g>;
      })}
      {dots.filter((d) => d.current).map((d) => { // THIS place: drawn last (above wards and other dots), ringed, pinned, named
        const { x, y } = xy(d), u = Math.max(vb[2], vb[3]) / 260; // ~1 CSS px at the narrowest render
        const right = x + (14 + 13 * 0.62 * d.key.length) * u > vb[0] + vb[2]; // flip left when the label (estimated width) would cross the right edge
        return (
          <g key={d.key} role="img" aria-label={`${d.key}: this area's location (a point, not a boundary)`} data-current="">
            <circle cx={x} cy={y} r={11 * u} className="pvcur-halo" />
            <circle cx={x} cy={y} r={5 * u} className="pvcur-dot" />
            <text x={right ? x - 14 * u : x + 14 * u} y={y + 4.5 * u} fontSize={13 * u} strokeWidth={3 * u} textAnchor={right ? "end" : "start"} className="pvcur-label" aria-hidden="true">{d.key}</text>
          </g>
        );
      })}
    </svg>
  );
}
