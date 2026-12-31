import { localityCoords } from "@/lib/geo";
import type { PreviewDot } from "@/components/MapPreview";

type Card = { name: string; slug: string; supply: { projects: { value: number | null } } };

/** Project-count bins (same cut points as the explorer); -1 = a CHECKED point whose count is not known yet (grey, s0). */
const bin = (n: number | null) => (n === null ? -1 : n >= 200 ? 4 : n >= 120 ? 3 : n >= 80 ? 2 : n >= 40 ? 1 : 0);

/** Map dots for a city's localities: city-qualified positions only (never another city's same-named area), each linked to
 *  its own area page (native SVG link, works without JS). No position = listed as unplaced, never invented. */
export function localityDots(cards: Card[], city: string, stateSlug: string, citySlug: string): { dots: PreviewDot[]; unplaced: string[] } {
  const dots: PreviewDot[] = [], unplaced: string[] = [];
  for (const c of cards) {
    const at = localityCoords(city, c.name);
    if (!at) { unplaced.push(c.name); continue; }
    const n = c.supply.projects.value;
    dots.push({ key: c.name, lng: at[0], lat: at[1], bin: bin(n), href: `/${stateSlug}/${citySlug}/${encodeURIComponent(c.slug)}`,
      label: n === null ? `${c.name}: no project count yet, open the area page` : `${c.name}: ${n} projects, open the area page` });
  }
  return { dots, unplaced };
}
