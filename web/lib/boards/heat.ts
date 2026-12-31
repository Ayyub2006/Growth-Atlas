/** Heat dots on the OSM basemap: one point per place with a CHECKED position (lib/coords-osm.ts). Colour = value quintile
 *  (bins 0-4, the map's five-step scale), size = listings behind it. Places without a checked point are returned as
 *  unplaced (said in the legend), never positioned by guesswork. A place without a value gets no colour bin. */
import type { MapPoint } from "@/components/MapView";

export type HeatItem = { name: string; value: number | null; n: number; tip: string; href?: string };

export function heatPoints(items: HeatItem[], coords: Record<string, [number, number]>): { points: MapPoint[]; unplaced: string[] } {
  const placed = items.filter((i) => coords[i.name]);
  const vals = placed.map((i) => i.value).filter((v): v is number => v != null).sort((a, b) => a - b);
  const bin = (v: number) => Math.min(4, Math.floor((vals.filter((x) => x < v).length / Math.max(1, vals.length)) * 5));
  const maxN = Math.max(1, ...placed.map((i) => i.n));
  const points = placed.map((i) => ({
    name: i.name, href: i.href, lng: coords[i.name][0], lat: coords[i.name][1], tip: i.tip,
    bin: i.value == null ? undefined : bin(i.value),
    r: Math.round(5 + 9 * Math.sqrt(i.n / maxN)),
  }));
  return { points, unplaced: items.filter((i) => !coords[i.name]).map((i) => i.name) };
}
