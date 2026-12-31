import { gujaratRera } from "@/lib/boards/rera-map";
/** Live values for the Main board (India). Every number comes from the API; nothing is copied from the mockup. */
import { getCities, getCityLocalities, getCoverage, getDistricts, getIndexSeries, getStateStats, getSummary } from "@/lib/api";
import { dmy, inr, slugify } from "@/lib/format";
import { ALL_STATES } from "@/lib/states";
import { ads, chrome, indexChart } from "./common";

// The board's tile map: one square per state or UT, at the board's grid position (row, column).
const GRID: Record<string, [string, number, number]> = {
  "Jammu and Kashmir": ["JK", 1, 4], Ladakh: ["LA", 1, 5], Chandigarh: ["CH", 2, 2], Punjab: ["PB", 2, 3], "Himachal Pradesh": ["HP", 2, 4],
  Uttarakhand: ["UK", 2, 5], Haryana: ["HR", 3, 3], Delhi: ["DL", 3, 4], "Uttar Pradesh": ["UP", 3, 5], Bihar: ["BR", 3, 6], Sikkim: ["SK", 3, 7],
  Assam: ["AS", 3, 8], "Arunachal Pradesh": ["AR", 3, 9], Rajasthan: ["RJ", 4, 3], "Madhya Pradesh": ["MP", 4, 4], Chhattisgarh: ["CG", 4, 5],
  Jharkhand: ["JH", 4, 6], "West Bengal": ["WB", 4, 7], Meghalaya: ["ML", 4, 8], Nagaland: ["NL", 4, 9], Gujarat: ["GJ", 5, 2],
  "Dadra and Nagar Haveli and Daman and Diu": ["DD", 5, 3], Maharashtra: ["MH", 5, 4], Telangana: ["TS", 5, 5], Odisha: ["OD", 5, 6],
  Tripura: ["TR", 5, 7], Mizoram: ["MZ", 5, 8], Manipur: ["MN", 5, 9], Goa: ["GA", 6, 3], Karnataka: ["KA", 6, 4], "Andhra Pradesh": ["AP", 6, 5],
  Lakshadweep: ["LD", 7, 2], Kerala: ["KL", 7, 4], "Tamil Nadu": ["TN", 7, 5], Puducherry: ["PY", 7, 6], "Andaman and Nicobar Islands": ["AN", 7, 8],
};
export type Kind = "g" | "i" | "n";
export type MainState = { code: string; name: string; ga: string; kind: Kind; href: string };
const norm = (c: string) => c.trim().toLowerCase();

import { indexBin, indexCitiesByState } from "./india-map";

export async function mainData() {
  const [summary, rbi, nhb, coverage, districts, stats, series, amd, srt, vad] = await Promise.all([
    getSummary(), getCities("rbi_hpi"), getCities("nhb_residex"), getCoverage(), getDistricts("gujarat"), getStateStats("gujarat"),
    getIndexSeries("rbi_hpi", "country"), getCityLocalities("ahmedabad"), getCityLocalities("surat"), getCityLocalities("vadodara"),
  ]);
  const cov = new Map((coverage?.states ?? []).map((s) => [s.state, s]));
  const states: MainState[] = ALL_STATES.map((name) => {
    const c = cov.get(name);
    const kind: Kind = c?.deep_data ? "g" : c?.measured ? "i" : "n";
    const [code, r, col] = GRID[name] ?? [name.slice(0, 2).toUpperCase(), 8, 1];
    return { code, name, ga: `${r}/${col}`, kind, href: `/${slugify(name)}` };
  });
  const nDeep = states.filter((s) => s.kind === "g").length, nIdx = states.filter((s) => s.kind === "i").length, nNone = states.length - nDeep - nIdx;
  const rSet = new Set((rbi?.cities ?? []).map((c) => norm(c.city))), nSet = new Set((nhb?.cities ?? []).map((c) => norm(c.city)));
  const both = [...rSet].filter((c) => nSet.has(c)).length;
  const idxStates = new Set([...(rbi?.cities ?? []), ...(nhb?.cities ?? [])].map((c) => c.state).filter(Boolean)).size;
  const dRows = (districts?.districts ?? []).filter((d) => d.projects_total != null).sort((a, b) => (b.projects_total ?? 0) - (a.projects_total ?? 0));
  const projects = dRows.reduce((a, d) => a + (d.projects_total ?? 0), 0);
  const maxD = dRows[0]?.projects_total ?? 1;
  const listings = (stats?.type_mix ?? []).reduce((a, m) => a + m.n, 0);
  const ch = indexChart(series?.points ?? []);
  const rbiCities = rSet.size;
  return {
    ...chrome(),
    ad: ads("India"),
    states, nStates: states.length, nIndexMore: nIdx, nNone, nDeep,
    kIdx: inr(new Set([...rSet, ...nSet]).size), kStates: inr(nDeep + nIdx), kRanges: inr(stats?.ranges?.total ?? 0), kProj: inr(projects),
    rbi: ch
      ? { ...ch, sub: `${rbiCities} cities · ${ch.n} quarterly points · ${ch.range}`, aria: `Quarterly all-India RBI house price index, ${ch.n} points${ch.last.provisional ? ", latest provisional" : ""}`,
          note: `All-India index, base ${ch.last.base}. Latest ${ch.latest}, ${ch.last.period}. Direction only, not a price.` }
      : { area: "M0 130", line: "", prov: "M0 0", x0: "", x1: "", x2: "", sub: `${rbiCities} cities`, aria: "Index series not available", note: "The index series is not available right now." },
    venn: { r: rSet.size - both, b: both, n: nSet.size - both, rbi: rSet.size, nhb: nSet.size, all: new Set([...rSet, ...nSet]).size, states: idxStates,
      aria: `${rSet.size - both} cities RBI only, ${both} in both, ${nSet.size - both} NHB only` },
    guj: { listings: inr(listings), cities: inr(stats?.ranges?.cities ?? 0), areas: inr((amd?.localities.length ?? 0) + (srt?.localities.length ?? 0) + (vad?.localities.length ?? 0)),
      // area-level cities: each links straight to its map (Ahmedabad areas, Surat and Vadodara district markets)
      areaCities: [{ name: "Ahmedabad", n: inr(amd?.localities.length ?? 0), href: "/gujarat/ahmedabad" }, { name: "Surat", n: inr(srt?.localities.length ?? 0), href: "/gujarat/surat" }, { name: "Vadodara", n: inr(vad?.localities.length ?? 0), href: "/gujarat/vadodara" }].filter((c) => c.n !== "0"),
      asOf: dmy(districts?.export_coverage?.as_of ?? null) },
    gujRera: gujaratRera(projects, districts?.export_coverage?.as_of),
    top: dRows.slice(0, 5).map((d) => ({ n: d.district, v: inr(d.projects_total ?? 0), w: `${((d.projects_total ?? 0) / maxD) * 100}%` })),
    nTypical: inr(stats?.ranges?.typical ?? 0),
    summaryOk: !!summary,
    indexMap: ((byState) => ({
      rows: ALL_STATES.map((name) => { const c = byState.get(name) ?? []; return { name, href: `/${slugify(name)}`, n: c.length, cities: c, bin: indexBin(c.length) }; }),
      rbiPeriod: rbi?.cities?.[0] ? `${rbi.cities[0].period}, as of ${dmy(rbi.cities[0].as_of ?? null)}` : null, nhbPeriod: nhb?.cities?.[0] ? `${nhb.cities[0].period}, as of ${dmy(nhb.cities[0].as_of ?? null)}` : null,
    }))(indexCitiesByState(rbi?.cities ?? [], nhb?.cities ?? [])),
  };
}
export type MainData = Awaited<ReturnType<typeof mainData>>;
