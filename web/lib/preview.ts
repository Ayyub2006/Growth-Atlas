// Static boundary preview: the SVG shown where a map will be, before (and instead of) loading MapLibre.
// Server-side only (reads the same GeoJSON the map draws). Equirectangular with a cos(latitude) correction,
// coordinates rounded to 2 decimals (about 1 km) so the markup stays small.
import { readFile } from "fs/promises";
import path from "path";
import { GUJARAT_BBOX, SHIPPED_GEO_URLS } from "./geo-shipped";

/** Geometry is read only from files actually served with a receipt (lib/geo-shipped.ts); the legacy districts.json stays empty. */
const shipped = (file: string) => SHIPPED_GEO_URLS.includes(`/geo/${file}`);

export type PreviewPath = { d: string; hi: boolean; bin?: number; name?: string; href?: string; label?: string };
export type Preview = { viewBox: string; cos: number; minx: number; maxy: number; paths: PreviewPath[] };
type Feature = { properties: Record<string, string>; geometry: { type: string; coordinates: unknown } };

const cache = new Map<string, Feature[]>();
async function features(file: string): Promise<Feature[]> {
  if (!cache.has(file)) cache.set(file, JSON.parse(await readFile(path.join(process.cwd(), "public/geo", file), "utf8")).features);
  return cache.get(file)!;
}

const rings = (g: Feature["geometry"]): number[][][] => (g.type === "Polygon" ? (g.coordinates as number[][][]) : (g.coordinates as number[][][][]).flat());

export type PreviewOptions = { file: string; key: string; bbox: [number, number, number, number]; highlight?: string; only?: string; bins?: Record<string, number>; links?: Record<string, { href: string; label: string }> };

export async function boundaryPreview(o: PreviewOptions): Promise<Preview> {
  const [minx, miny, maxx, maxy] = o.bbox;
  const cos = Math.cos(((miny + maxy) / 2) * (Math.PI / 180));
  if (!shipped(o.file)) return { viewBox: `0 0 ${((maxx - minx) * cos).toFixed(2)} ${(maxy - miny).toFixed(2)}`, cos, minx, maxy, paths: [] };
  // precision follows the span: 0.01 deg (~1 km) is right for India, but staircases a city's wards (Codex/visual QA)
  const dp = maxx - minx > 3 ? 2 : maxx - minx > 0.6 ? 3 : 4;
  const X = (lon: number) => ((lon - minx) * cos).toFixed(dp);
  const Y = (lat: number) => (maxy - lat).toFixed(dp);
  const paths: PreviewPath[] = [];
  for (const f of await features(o.file)) {
    const name = f.properties[o.key];
    if (!name || (o.only && name !== o.only)) continue;
    // thin points closer than ~1/500 of the span (invisible at preview size): the SVG ships in both the HTML and the
    // RSC payload, so every vertex counts twice (home HTML was 164 KB gzipped)
    const tol = (maxx - minx) / 500;
    const keep = (r: number[][]) => { const out: number[][] = [r[0]]; for (let i = 1; i < r.length - 1; i++) { const last = out[out.length - 1]; if (Math.abs(r[i][0] - last[0]) + Math.abs(r[i][1] - last[1]) >= tol) out.push(r[i]); } out.push(r[r.length - 1]); return out; };
    const d = rings(f.geometry).map((r) => (r.length < 4 ? r : keep(r))).filter((r) => r.length >= 3).map((r) => "M" + r.map(([lon, lat]) => `${X(lon)} ${Y(lat)}`).join("L") + "Z").join("");
    paths.push({ d, hi: name === o.highlight, bin: o.bins?.[name], name, href: o.links?.[name]?.href, label: o.links?.[name]?.label });
  }
  return { viewBox: `0 0 ${((maxx - minx) * cos).toFixed(dp)} ${(maxy - miny).toFixed(dp)}`, cos, minx, maxy, paths };
}

export const bboxOfOne = async (file: string, key: string, name: string): Promise<[number, number, number, number]> => {
  if (!shipped(file)) return GUJARAT_BBOX; // no geometry is read from a withheld file
  const f = (await features(file)).find((x) => x.properties[key] === name);
  if (!f) throw new Error(`no ${name} in ${file}`);
  let b: [number, number, number, number] = [999, 999, -999, -999];
  for (const r of rings(f.geometry)) for (const [lon, lat] of r) b = [Math.min(b[0], lon), Math.min(b[1], lat), Math.max(b[2], lon), Math.max(b[3], lat)];
  const padx = (b[2] - b[0]) * 0.06, pady = (b[3] - b[1]) * 0.06;
  return [b[0] - padx, b[1] - pady, b[2] + padx, b[3] + pady];
};

/** Bounding box of every feature in a shipped file, padded (e.g. to frame a city's ward outlines tightly). */
export async function extentOf(file: string, pad = 0.03): Promise<[number, number, number, number] | null> {
  if (!shipped(file)) return null;
  let b: [number, number, number, number] = [999, 999, -999, -999];
  for (const f of await features(file)) for (const r of rings(f.geometry)) for (const [lon, lat] of r) b = [Math.min(b[0], lon), Math.min(b[1], lat), Math.max(b[2], lon), Math.max(b[3], lat)];
  const px = (b[2] - b[0]) * pad, py = (b[3] - b[1]) * pad;
  return [b[0] - px, b[1] - py, b[2] + px, b[3] + py];
}
