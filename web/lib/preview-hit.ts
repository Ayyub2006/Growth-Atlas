/** Invisible tap circles for linked map dots. Design goal: a 44px target where geometry allows (WCAG 2.2 SC 2.5.5 Target
 *  Size, Enhanced, AAA). The AA floor is SC 2.5.8 Target Size (Minimum): 24x24 CSS px, or an equivalent control elsewhere.
 *  Each radius is the target, capped at half the distance to the nearest linked neighbour, so two circles NEVER overlap
 *  (an overlap sends a tap to the wrong place). In dense clusters that can be smaller than the visible dot; the visible dot
 *  takes no taps (CSS .pvdot pointer-events:none), and the linked list beside the map is the reliable route there. */
const GAP = 0.95;
export function hitRadii(pts: { x: number; y: number }[], target: number): number[] {
  return pts.map((p, i) => {
    let nearest = Infinity;
    pts.forEach((q, j) => { if (j !== i) nearest = Math.min(nearest, Math.hypot(p.x - q.x, p.y - q.y)); });
    return Math.min(target, (nearest / 2) * GAP); // GAP: a sliver between neighbours, so rounding never makes them touch
  });
}

type P = { viewBox: string; minx: number; maxy: number; cos: number };
type D = { key: string; lng: number; lat: number; href?: string };
/** Tap radii for a preview's LINKED dots, in viewBox units: 22 CSS px (the 44px enhanced goal, SC 2.5.5) at a 260px-wide
 *  render, capped by hitRadii. `tight` counts dots whose tap circle is under 12 CSS px radius, i.e. below the 24px AA minimum
 *  (SC 2.5.8): those rely on the 2.5.8 "equivalent" exception, so the page must point to a linked list whose links are at
 *  least 24px tall. One function, so the drawing and the caption can never disagree. */
export function previewHits(preview: P, dots: D[]): { radii: Map<string, number>; tight: number; linked: number } {
  const vb = preview.viewBox.split(" ").map(Number);
  // ponytail: assumes the preview renders at least 260 CSS px on its limiting side (a 320px phone after card padding is ~272).
  // Narrower renders shrink circles a little and under-count `tight`; they never overlap. Upgrade: measure in the client.
  const unit = Math.max(vb[2], vb[3]) / 260;
  const linked = dots.filter((d) => d.href);
  const r = hitRadii(linked.map((d) => ({ x: (d.lng - preview.minx) * preview.cos, y: preview.maxy - d.lat })), 22 * unit);
  // ponytail: on maps whose polygons are links too (the Gujarat districts), a tap on a tight dot OUTSIDE its small circle lands
  // on the district below, not the city. The tight-dot caption points to the city list; a proper fix needs a zoom/chooser.
  return { radii: new Map(linked.map((d, i) => [d.href!, r[i]])), // keyed by href: two same-named places stay distinct
    tight: r.filter((x) => x < 12 * unit).length, linked: linked.length };
}
