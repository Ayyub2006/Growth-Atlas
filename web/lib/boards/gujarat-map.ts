/** Gujarat district choropleth: ONE metric = GujRERA registered projects per district (the API's projects_total, export date
 *  shown). Polygons: Survey of India 2025 (33 districts). Vav-Tharad has no own polygon: it lies inside Banaskantha, so its
 *  row is listed (never coloured alone) and the Banaskantha tooltip says so. Districts are not city pages: no district link. */
import { GJ_DISTRICT_BY_LGD, GJ_DISTRICT_INSIDE } from "@/lib/district-codes";
import { inr } from "@/lib/format";

export const PROJECT_BINS = [
  { label: "1–9", min: 1, max: 9 }, { label: "10–49", min: 10, max: 49 }, { label: "50–249", min: 50, max: 249 },
  { label: "250–999", min: 250, max: 999 }, { label: "1,000+", min: 1000, max: Infinity },
] as const;
export const projectBin = (n: number | null | undefined): number | null => {
  if (!n) return null;
  const i = PROJECT_BINS.findIndex((b) => n >= b.min && n <= b.max);
  return i < 0 ? null : i;
};

export type DistrictIn = { district: string; projects_total: number | null };
export function districtRows(ds: DistrictIn[], asOf: string) {
  const inside = Object.entries(GJ_DISTRICT_INSIDE);
  return [...ds].sort((a, b) => (b.projects_total ?? -1) - (a.projects_total ?? -1) || a.district.localeCompare(b.district)).map((d) => {
    const n = d.projects_total;
    const within = GJ_DISTRICT_INSIDE[d.district];
    const holds = inside.filter(([, host]) => host === d.district).map(([k]) => k);
    const count = n == null ? "no count yet" : `${inr(n)} GujRERA registered ${n === 1 ? "project" : "projects"}`;
    const tip = `${d.district} district: ${count} (register export ${asOf}).` +
      (holds.length ? ` This 2025 boundary also contains ${holds.join(", ")}, now a separate district.` : "") +
      (within ? ` No own boundary yet: shown inside ${within}.` : "") + " Tap a city dot to open a city.";
    return { name: d.district, value: n == null ? "none" : inr(n), bin: within ? null : projectBin(n), tip, polygon: within ?? d.district };
  });
}

/** Fills per 2025 POLYGON (footprint), computed explicitly: a footprint that contains another district (Banaskantha + Vav-Tharad)
 *  is coloured by the SUM when every member has a count (labelled combined); when a member has no count, the footprint keeps
 *  the host's count and the tooltip says it is incomplete for that outline. A contained district never writes a fill. */
export function footprintFills(ds: DistrictIn[], asOf: string): Record<string, { bin: number | null; tip: string }> {
  const by = new Map(ds.map((d) => [d.district, d.projects_total]));
  const out: Record<string, { bin: number | null; tip: string }> = {};
  for (const d of ds) {
    if (GJ_DISTRICT_INSIDE[d.district]) continue;
    const members = Object.entries(GJ_DISTRICT_INSIDE).filter(([, host]) => host === d.district).map(([k]) => k);
    const own = d.projects_total;
    if (!members.length) {
      out[d.district] = { bin: projectBin(own), tip: districtRows([d], asOf)[0].tip };
      continue;
    }
    const counts = members.map((m) => by.get(m));
    const complete = own != null && counts.every((c) => c != null);
    const total = complete ? own! + counts.reduce((a, c) => a! + c!, 0)! : own;
    const names = [d.district, ...members].join(" + ");
    out[d.district] = complete
      ? { bin: projectBin(total), tip: `${names} (one 2025 outline): ${inr(total!)} GujRERA registered projects combined (register export ${asOf}). Tap a city dot to open a city.` }
      : { bin: projectBin(own), tip: `${d.district}: ${own == null ? "no count yet" : `${inr(own)} GujRERA registered projects`} (register export ${asOf}). This 2025 outline also contains ${members.join(", ")}, which has no separate count: the figure may be incomplete for this outline. Tap a city dot to open a city.` };
  }
  return out;
}

/** The map's district list comes from the canonical code table (33 outlines + the districts they contain), NOT from the API:
 *  when the GujRERA counts are unavailable the map, the full table and the city links still render, with neutral fills. */
export function gujaratDistrictInputs(api: DistrictIn[] | null | undefined): { ds: DistrictIn[]; countsOk: boolean } {
  const names = [...Object.values(GJ_DISTRICT_BY_LGD), ...Object.keys(GJ_DISTRICT_INSIDE)];
  const by = new Map((api ?? []).map((d) => [d.district, d.projects_total]));
  return { ds: names.map((district) => ({ district, projects_total: by.get(district) ?? null })), countsOk: by.size > 0 };
}
