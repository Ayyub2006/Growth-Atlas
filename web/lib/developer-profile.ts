/* Developer profile model (Nash 2026-12-12). Everything a builder page shows is derived here from two shipped files:
   web/data/promoters.json (who builds what, from the GujRERA public project pages) and web/data/developer-facts.json (per-project units, inventory, dates,
   price, extensions; platform/src/atlas_platform/developer_facts.py). Pure functions, so every chart and every strength or weakness is testable.
   Wording rule (spec): the register holds DECLARED dates, not delivery, so nothing here says delayed, late, completed-by-us, a score or a verdict. */
import promoters from "@/data/promoters.json";
import facts from "@/data/developer-facts.json";
import overflow from "@/data/developer-projects.json";

export type DevProject = {
  reg_no: string; name: string; area: string | null; start: number | null; startDate: string | null; completion: string | null; status: string | null;
  units: number | null; booked: number | null; unbooked: number | null; basis: "block" | "units" | null;
  classes: Record<string, number>; bhk: Record<string, number>; bhk_sqft: Record<string, [number, number]>;
  land_sqft: number | null; cost: number | null; ext: number | null; price_min: number | null; price_max: number | null;
};
export type Developer = {
  slug: string; id: string; name: string; type: string; district: string; projects: DevProject[]; indexable: boolean;
  coverage: { total: number; withUnits: number; withDates: number };
};
export type Market = { buildMonths: Record<number, number>; districtBooked: Record<string, number | null>; unitsByDistrict: Record<string, number[]> };
export type Insight = { id: string; kind: "strength" | "weakness"; text: string; figure: string; source: string };

export const MIN_INDEXABLE = 3;
const GOV = "COMPETENT AUTHORITY/ GOVERNMENT";
const slugify = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");

/** Slugs from the id's name part; the district (then the type) is appended only where two builders would collide. Key: `${id}|${district}`. */
export function assignSlugs(list: { id: string; district: string; type: string }[]): Map<string, string> {
  const base = (id: string) => slugify(id.split("|")[0]);
  const count = new Map<string, number>();
  for (const p of list) count.set(base(p.id), (count.get(base(p.id)) ?? 0) + 1);
  const withDistrict = list.map((p) => ((count.get(base(p.id)) ?? 0) > 1 ? `${base(p.id)}-${slugify(p.district)}` : base(p.id)));
  const c2 = new Map<string, number>();
  for (const s of withDistrict) c2.set(s, (c2.get(s) ?? 0) + 1);
  const out = new Map<string, string>(), seen = new Map<string, number>();
  list.forEach((p, i) => {
    const s = (c2.get(withDistrict[i]) ?? 0) > 1 ? `${withDistrict[i]}-${slugify(p.type)}` : withDistrict[i];
    const n = (seen.get(s) ?? 0) + 1; // a last guard: two builders that still share a slug get -2, -3 in a stable order
    seen.set(s, n);
    out.set(`${p.id}|${p.district}`, n > 1 ? `${s}-${n}` : s);
  });
  return out;
}

export function monthsBetween(a: string | null, b: string | null): number | null {
  const m1 = a?.match(/^(\d{4})-(\d{2})-(\d{2})/), m2 = b?.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (!m1 || !m2) return null;
  return (+m2[1] - +m1[1]) * 12 + (+m2[2] - +m1[2]);
}
const median = (a: number[]) => { if (!a.length) return null; const s = [...a].sort((x, y) => x - y), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
const sum = (a: (number | null)[]) => a.reduce<number>((t, v) => t + (v ?? 0), 0);
const isoDay = (d: Date) => d.toISOString().slice(0, 10);
const yearFrac = (iso: string | null) => { const m = iso?.match(/^(\d{4})-(\d{2})-(\d{2})/); return m ? +m[1] + (+m[2] - 1) / 12 + (+m[3] - 1) / 365 : null; };

/** The project's booked count, never above its units; pending = the rest. Only block inventory has booked at all. */
const clampBooked = (p: DevProject) => (p.basis === "block" && p.units != null && p.booked != null ? Math.min(p.booked, p.units) : null);

export function totalsOf(d: Developer, today = new Date()) {
  const ps = d.projects;
  const inv = ps.filter((p) => clampBooked(p) != null);
  const booked = sum(inv.map(clampBooked));
  const invUnits = sum(inv.map((p) => p.units));
  const years = ps.map((p) => p.start).filter((y): y is number => y != null);
  const known = ps.filter((p) => p.ext != null);
  const classes: Record<string, number> = {}, bhk: Record<string, number> = {}, acc: Record<string, [number, number]> = {};
  for (const p of ps) {
    for (const [k, v] of Object.entries(p.classes)) classes[k] = (classes[k] ?? 0) + v;
    for (const [k, v] of Object.entries(p.bhk)) bhk[k] = (bhk[k] ?? 0) + v;
    for (const [k, [sq, n]] of Object.entries(p.bhk_sqft)) { const e = acc[k] ?? [0, 0]; acc[k] = [e[0] + sq * n, e[1] + n]; }
  }
  const bhkSizes = Object.fromEntries(Object.entries(acc).filter(([, v]) => v[1] > 0).map(([k, v]) => [k, { sqft: Math.round(v[0] / v[1]), units: v[1] }]));
  const t = isoDay(today);
  return {
    projects: ps.length, areas: new Set(ps.map((p) => p.area).filter(Boolean)).size, units: sum(ps.map((p) => p.units)),
    booked, pending: Math.max(0, invUnits - booked), invUnits, invProjects: inv.length, bookedShare: invUnits > 0 ? booked / invUnits : null,
    bhkSizes, landSqft: sum(ps.map((p) => p.land_sqft)), cost: sum(ps.map((p) => p.cost)),
    firstYear: years.length ? Math.min(...years) : null, lastYear: years.length ? Math.max(...years) : null,
    extProjects: known.filter((p) => (p.ext ?? 0) > 0).length, extKnown: known.length,
    pastDeclared: ps.filter((p) => p.completion && p.completion < t && p.status !== "completed").length, classes, bhk,
  };
}

export function seriesOf(d: Developer, m: Market, today = new Date()) {
  const ps = d.projects, t = isoDay(today), tot = totalsOf(d, today);
  const byYearMap = new Map<number, { projects: number; units: number }>();
  for (const p of ps) if (p.start != null) { const e = byYearMap.get(p.start) ?? { projects: 0, units: 0 }; e.projects++; e.units += p.units ?? 0; byYearMap.set(p.start, e); }
  const byYear = [...byYearMap.entries()].sort((a, b) => a[0] - b[0]).map(([year, v]) => ({ year, ...v }));
  const timeline = ps.map((p) => ({
    reg_no: p.reg_no, label: p.name, start: yearFrac(p.startDate), end: yearFrac(p.completion), status: p.status, units: p.units,
    pastDeclared: !!p.completion && p.completion < t && p.status !== "completed",
  })).filter((r) => r.start != null).sort((a, b) => (a.start ?? 0) - (b.start ?? 0));
  const areaMap = new Map<string, { projects: number; units: number }>();
  for (const p of ps) if (p.area) { const e = areaMap.get(p.area) ?? { projects: 0, units: 0 }; e.projects++; e.units += p.units ?? 0; areaMap.set(p.area, e); }
  const areas = [...areaMap.entries()].map(([slug, v]) => ({ slug, ...v })).sort((a, b) => b.projects - a.projects || b.units - a.units);
  const invRows = ps.filter((p) => clampBooked(p) != null && (p.units ?? 0) > 0)
    .map((p) => ({ label: p.name, units: p.units as number, booked: clampBooked(p) as number })).sort((a, b) => b.units - a.units);
  const inventory = invRows.length ? { booked: tot.booked, unbooked: tot.pending, n: invRows.length, of: ps.length, rows: invRows.slice(0, 12) } : null;
  const own = new Map<number, number[]>();
  for (const p of ps) { const mo = monthsBetween(p.startDate, p.completion); if (p.start != null && mo != null && mo > 0) own.set(p.start, [...(own.get(p.start) ?? []), mo]); }
  const buildTime = [...own.entries()].sort((a, b) => a[0] - b[0]).map(([year, a]) => ({ year, own: median(a) as number, market: m.buildMonths[year] ?? null, n: a.length }));
  const price = ps.filter((p) => p.price_min != null && p.price_max != null).map((p) => ({ label: p.name, lo: p.price_min as number, hi: p.price_max as number })).slice(0, 14);
  const dist = m.unitsByDistrict[d.district] ?? [];
  const scale = tot.units > 0 && dist.length ? { units: tot.units, of: dist.length, percentile: Math.floor((100 * dist.filter((u) => u < tot.units).length) / dist.length) } : null;
  const costs = ps.filter((p) => p.cost != null).map((p) => ({ label: p.name, v: p.cost as number })).sort((a, b) => b.v - a.v).slice(0, 10);
  const bhkRows = Object.entries(tot.bhk).map(([label, v]) => ({ label, v })).sort((a, b) => (parseFloat(a.label) || 99) - (parseFloat(b.label) || 99));
  const classRows = Object.entries(tot.classes).map(([label, v]) => ({ label, v })).sort((a, b) => b.v - a.v);
  return { byYear, timeline, areas, inventory, buildTime, price, scale, costs, bhk: bhkRows, classes: classRows };
}

type Rule = { id: string; run: (d: Developer, m: Market, t: ReturnType<typeof totalsOf>, today: Date) => Omit<Insight, "id"> | null };
/** One table, one place for thresholds. Each rule is listed on /how-we-calculate. */
export const RULES = { buildMonths: 6, bookedPts: 0.1, extShare: 0.3, minProjects: 3, areas: 6, pipelineShare: 0.4, tenureYears: 8, concentration: 0.7 };
const SRC_DATES = "GujRERA declared start and completion dates; Gujarat median declared build time per start year";
const RULE_LIST: Rule[] = [
  { id: "buildtime", run: (d, m) => {
    const diffs: number[] = [];
    for (const p of d.projects) { const mo = monthsBetween(p.startDate, p.completion); const mk = p.start != null ? m.buildMonths[p.start] : undefined; if (mo != null && mo > 0 && mk != null) diffs.push(mo - mk); }
    if (diffs.length < RULES.minProjects) return null;
    const avg = diffs.reduce((a, b) => a + b, 0) / diffs.length, r = Math.round(avg);
    if (avg <= -RULES.buildMonths) return { kind: "strength", text: `Declared build time is shorter than the Gujarat median for the same start years`, figure: `${Math.abs(r)} months shorter on average across ${diffs.length} projects`, source: SRC_DATES };
    if (avg >= RULES.buildMonths) return { kind: "weakness", text: `Declared build time is longer than the Gujarat median for the same start years`, figure: `${r} months longer on average across ${diffs.length} projects`, source: SRC_DATES };
    return null;
  } },
  { id: "booked", run: (d, m, t) => {
    const bench = m.districtBooked[d.district];
    if (t.invProjects < RULES.minProjects || t.bookedShare == null || bench == null) return null;
    const diff = t.bookedShare - bench, fig = `${Math.round(t.bookedShare * 100)}% booked vs ${Math.round(bench * 100)}% across ${d.district} (${t.invProjects} projects with block inventory)`;
    const source = "GujRERA block inventory (booked and unbooked units per block), newest observation per block";
    if (diff >= RULES.bookedPts) return { kind: "strength", text: "A higher share of declared units is booked than the district average", figure: fig, source };
    if (diff <= -RULES.bookedPts) return { kind: "weakness", text: "A lower share of declared units is booked than the district average", figure: fig, source };
    return null;
  } },
  { id: "extensions", run: (d, _m, t) => {
    if (t.extKnown < RULES.minProjects) return null;
    const share = t.extProjects / t.extKnown, source = "GujRERA register: extensions recorded against each project";
    if (share >= RULES.extShare) return { kind: "weakness", text: "A notable share of projects carry a registered extension of their completion date", figure: `${t.extProjects} of ${t.extKnown} projects (${Math.round(share * 100)}%)`, source };
    if (t.extKnown >= 5 && t.extProjects === 0) return { kind: "strength", text: "No registered extension on any project", figure: `0 of ${t.extKnown} projects`, source };
    return null;
  } },
  { id: "breadth", run: (_d, _m, t) => (t.areas >= RULES.areas ? { kind: "strength", text: "Builds across many areas, not one pocket", figure: `${t.areas} areas across ${t.projects} projects`, source: "GujRERA project locations placed on Atlas areas" } : null) },
  { id: "pipeline", run: (d, _m, t, today) => {
    const y = today.getUTCFullYear(), recent = d.projects.filter((p) => p.start != null && p.start >= y - 1).length;
    return d.projects.length >= 5 && recent / d.projects.length >= RULES.pipelineShare
      ? { kind: "strength", text: "An active pipeline: a large share of projects were registered in the last two years", figure: `${recent} of ${d.projects.length} projects since ${y - 1}`, source: "GujRERA registered project start years" } : (void t, null);
  } },
  { id: "tenure", run: (d, _m, t, today) => {
    if (t.firstYear == null || d.projects.length < RULES.minProjects) return null;
    const yrs = today.getUTCFullYear() - t.firstYear;
    return yrs >= RULES.tenureYears ? { kind: "strength", text: "A long registered track in Gujarat", figure: `first project in the register started ${t.firstYear} (${yrs} years), ${d.projects.length} projects in total`, source: "GujRERA registered project start years" } : null;
  } },
  { id: "concentration", run: (d) => {
    const us = d.projects.map((p) => p.units ?? 0), total = us.reduce((a, b) => a + b, 0);
    if (d.projects.length < RULES.minProjects || total <= 0) return null;
    const top = Math.max(...us) / total;
    return top > RULES.concentration ? { kind: "weakness", text: "Most declared units sit in a single project", figure: `${Math.round(top * 100)}% of ${total.toLocaleString("en-IN")} units`, source: "GujRERA declared units per project" } : null;
  } },
];
export function insightsOf(d: Developer, m: Market, today = new Date()): Insight[] {
  const t = totalsOf(d, today);
  return RULE_LIST.flatMap((r) => { const x = r.run(d, m, t, today); return x ? [{ id: r.id, ...x }] : []; });
}

/* ---------- registry (lazy: parsing 11 MB of JSON happens once, on first use) ---------- */
type RawPromoter = { id: string; name: string; type: string; district: string; areas: Record<string, number>; list: { reg_no: string; name: string; area: string | null; start: number | null }[] };
type Fact = { status: string | null; start: string | null; completion: string | null; units: number | null; booked: number | null; unbooked: number | null; basis: "block" | "units" | null; classes: Record<string, number>; bhk: Record<string, number>; bhk_sqft: Record<string, [number, number]>; land_sqft: number | null; cost: number | null; ext: number | null; price_min: number | null; price_max: number | null };
const F = (facts as unknown as { projects: Record<string, Fact> }).projects;
export const FACTS_AS_OF = (facts as unknown as { as_of: string }).as_of;
export const PROMOTERS_AS_OF = (promoters as unknown as { as_of: string }).as_of;

const EXTRA = overflow as unknown as Record<string, { reg_no: string; name: string; area: string | null; start: number | null }[]>;

let cache: { devs: Developer[]; bySlug: Map<string, Developer>; market: Market } | null = null;
export function registry() {
  if (cache) return cache;
  const raw = ((promoters as unknown as { promoters: RawPromoter[] }).promoters).filter((p) => p.type !== GOV);
  const slugs = assignSlugs(raw);
  const devs: Developer[] = raw.map((p) => {
    const full = EXTRA[`${p.id}|${p.district}`] ?? p.list; // the shipped city list is capped at six; builders with more have the full list in developer-projects.json
    const projects: DevProject[] = full.map((x) => {
      const f = F[x.reg_no];
      return {
        reg_no: x.reg_no, name: x.name, area: x.area, start: x.start, startDate: f?.start ?? null, completion: f?.completion ?? null, status: f?.status ?? null,
        units: f?.units ?? null, booked: f?.booked ?? null, unbooked: f?.unbooked ?? null, basis: f?.basis ?? null, classes: f?.classes ?? {}, bhk: f?.bhk ?? {},
        bhk_sqft: f?.bhk_sqft ?? {}, land_sqft: f?.land_sqft ?? null, cost: f?.cost ?? null,
        ext: f?.ext ?? null, price_min: f?.price_min ?? null, price_max: f?.price_max ?? null,
      };
    });
    return {
      slug: slugs.get(`${p.id}|${p.district}`) as string, id: p.id, name: p.name, type: p.type, district: p.district, projects, indexable: projects.length >= MIN_INDEXABLE,
      coverage: { total: projects.length, withUnits: projects.filter((x) => x.units != null).length, withDates: projects.filter((x) => x.startDate && x.completion).length },
    };
  });
  const cohort = new Map<number, number[]>();
  for (const d of devs) for (const p of d.projects) { const mo = monthsBetween(p.startDate, p.completion); if (p.start != null && mo != null && mo > 0) cohort.set(p.start, [...(cohort.get(p.start) ?? []), mo]); }
  const buildMonths: Record<number, number> = {};
  for (const [y, a] of cohort) if (a.length >= 20) buildMonths[y] = median(a) as number;
  const bk = new Map<string, [number, number]>(), ub = new Map<string, number[]>();
  for (const d of devs) {
    const t = totalsOf(d);
    if (t.invUnits > 0) { const e = bk.get(d.district) ?? [0, 0]; bk.set(d.district, [e[0] + t.booked, e[1] + t.invUnits]); }
    if (t.units > 0) ub.set(d.district, [...(ub.get(d.district) ?? []), t.units]);
  }
  const market: Market = { buildMonths, districtBooked: Object.fromEntries([...bk].map(([k, [b, u]]) => [k, u > 0 ? b / u : null])), unitsByDistrict: Object.fromEntries(ub) };
  cache = { devs, bySlug: new Map(devs.map((d) => [d.slug, d])), market };
  return cache;
}
export const getDeveloper = (slug: string): Developer | null => registry().bySlug.get(slug) ?? null;
export const listDevelopers = () => registry().devs.filter((d) => d.indexable);

/** The builder behind a promoters.json row (id + district), or null: the city block links to a profile only when one exists. */
export function getDeveloperByKey(id: string, district: string): Developer | null {
  return registry().devs.find((d) => d.id === id && d.district === district) ?? null;
}

/** The developer sitemap: the index page and every builder whose page is indexable (3 or more projects). Nothing noindex is ever listed. */
export function developerSitemapEntries(): { path: string }[] {
  return [{ path: "/gujarat/developers" }, ...listDevelopers().map((d) => ({ path: `/gujarat/developers/${d.slug}` }))];
}
