/* The city data wall (Nash 2026-11-29: "lots of charts, graphs and data points, not text"). One composed grid of small multiples that
   answers, in order: what does it cost, where, what pays, what is moving, what is being built, who builds it, what is listed.
   Every figure is derived here from published API rows (asking prices, GujRERA register, RBI / NHB indices); nothing is invented, and each
   panel's takeaway sentence is computed from the same numbers it draws, so the text can never disagree with the chart. */
import type { ReactNode } from "react";
import { Group, packSpans } from "@/components/atlas/dash/group";
import { matchName, nameIndex } from "@/lib/name-key";
import promoters from "@/data/promoters.json";
import { C, Cols, WideCols, HBars, Lines, Panel, RangeBars, Ring, Scatter, Spark, type Dot } from "@/components/atlas/dash/charts";
import type { AreaPsf, ProjectProfile } from "@/lib/api";
import type { AreaMarket, BhkBands, JantriDataset, MarketCard, DistrictSupply, IndexNumber, StateStats, UnitSupply } from "@/lib/api";
import type { Pipeline } from "@/lib/gujrera-pipeline";
import { STATUS_COLOR } from "@/lib/gujrera-pipeline";
import { dmy, inr, pct, rupeeShort } from "@/lib/format";
import { ldScript } from "@/lib/seo";
import { ticks } from "@/components/atlas/dash/ticks";

type Props = {
  /** which piece of the old wall to render: the headline strip (default), the price-insight panels, or the completion timeline. Every other panel of the wall repeated a block that already sits on the page (see docs/platform/CITY_PAGE_REVIEW_20261130.md). */
  part?: "strip" | "prices" | "supply" | "builders";
  profile?: ProjectProfile | null;
  psf?: AreaPsf | null;
  name: string; base: string; district: string;
  areas: AreaMarket[]; totalAreas: number; listings: number | null; priceAsOf: string | null;
  rbi: IndexNumber[]; nhb: IndexNumber[];
  dsup: DistrictSupply | null; pipe: Pipeline | null; units: UnitSupply | null; bhk: BhkBands | null; stats: StateStats | null;
  growth: { name: string; href: string; started3: number; total: number }[];
  jantri: JantriDataset | null; areaNames: { name: string; href: string }[];
  cards: MarketCard[]; locProjects: { name: string; href: string; projects: number }[];
  portals: { asOf: string; rows: { source: string; n: number; p10: number; median: number; p90: number; few: boolean }[] } | null;
};

const median = (a: number[]) => { const s = [...a].sort((x, y) => x - y), m = s.length >> 1; return s.length ? (s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2) : null; };
const lakh = (v: number) => (v >= 1e7 ? `${(v / 1e7).toFixed(1)} Cr` : `${Math.round(v / 1e5)} L`);
const rentK = (v: number) => (v >= 1e5 ? `${(v / 1e5).toFixed(1)} L` : `${Math.round(v / 1000)}k`);


export { packSpans };
export default function CityDashboard(p: Props) {
  // ── per-area asking figures: typical band only (middle 80% of listings), flats; no band = not charted
  const rows = p.areas.flatMap((a) => {
    const s = a.sale, r = a.rent;
    const lo = s?.typical_low, hi = s?.typical_high, n = s?.n_listings ?? 0;
    if (lo == null || hi == null || n < 10) return [];
    const rl = r?.typical_low, rh = r?.typical_high;
    return [{ slug: a.slug, name: a.name, href: `${p.base}/${a.slug}`, lo, hi, mid: (lo + hi) / 2, n, rent: rl != null && rh != null && (r?.n_listings ?? 0) >= 10 ? (rl + rh) / 2 : null, rentN: r?.n_listings ?? 0 }];
  });
  const byListings = [...rows].sort((a, b) => b.n - a.n);
  const ladder = byListings.slice(0, 12).sort((a, b) => b.mid - a.mid);
  const both = rows.filter((r) => r.rent != null).map((r) => ({ ...r, yld: ((r.rent as number) * 12) / r.mid * 100 }));
  const yields = [...both].sort((a, b) => b.yld - a.yld);
  const medBuy = median(rows.map((r) => r.mid)), medYield = median(both.map((r) => r.yld));
  const pricedAreas = rows.length;

  // ── index lines
  const lastOf = (s: IndexNumber[]) => (s.length ? s[s.length - 1] : null);
  const rl = lastOf(p.rbi), nl = lastOf(p.nhb);
  const label = (x: string) => x.replace(/^Q(\d)\.(\d{4})-(\d{2})$/, "Q$1 FY$2-$3").replace(/^(\d{4})-(\d{2})$/, "$1-$2");

  // ── supply
  const startY = (p.dsup?.supply_by_start_year ?? []).map((y) => ({ y: Number(y.key), v: y.projects })).filter((y) => Number.isFinite(y.y) && y.y >= 2010).sort((a, b) => a.y - b.y);
  const doneY = (p.dsup?.supply_by_completion_year ?? []).map((y) => ({ y: Number(y.key), v: y.projects })).filter((y) => y.y >= 2016 && y.y <= 2032).sort((a, b) => a.y - b.y);
  const thisYear = new Date().getFullYear();
  const types = [...(p.dsup?.types ?? [])].sort((a, b) => b.projects - a.projects).slice(0, 6);
  const peakStart = startY.reduce((b, y) => (y.v > b.v ? y : b), { y: 0, v: 0 });
  const unitSegs = (p.units?.mix ?? []).filter((m) => m.units > 0).map((m) => ({ label: m.unit_class[0].toUpperCase() + m.unit_class.slice(1), v: m.units, color: ({ residential: C.teal, commercial: C.amber, mixed: C.indigo, plot: C.coral, other: C.slate } as Record<string, string>)[m.unit_class] ?? C.slate }));
  const due = (p.units?.due ?? []).filter((d) => d.year >= thisYear - 1 && d.year <= thisYear + 6).sort((a, b) => a.year - b.year);

  // ── developers (named promoters only; same JSON as the developers block)
  const devs = promoters.promoters.filter((d) => d.district === p.district).slice(0, 8);

  // ── listing depth
  const cityTypes = (p.stats?.type_mix ?? []).filter((t) => t.city === p.name && t.listing_type === "sale" && t.segment === "residential");
  const typeSegs = ["flat", "house", "plot"].map((k, i) => ({ label: k[0].toUpperCase() + k.slice(1), v: cityTypes.filter((t) => t.ptype === k).reduce((a, t) => a + t.n, 0), color: [C.teal, C.amber, C.coral][i] })).filter((s) => s.v > 0);
  const saleBhk = (p.stats?.bhk_mix ?? []).filter((b) => b.city === p.name && b.listing_type === "sale").sort((a, b) => Number(a.bhk) - Number(b.bhk));
  const bhkBands = (p.bhk?.sale?.flat ?? []).filter((b) => b.typical_low != null && b.typical_high != null && !b.limited);

  const dots: Dot[] = both.map((r) => ({ label: r.name, x: r.mid, y: r.rent as number, r: r.n, href: r.href, tip: `${r.name}: buy ${rupeeShort(r.mid)}, rent ${rupeeShort(r.rent as number)}/month, ${r.n} buy listings`, show: false }));
  const labelled = new Set([...both].sort((a, b) => b.n - a.n).slice(0, 5).map((r) => r.name).concat(yields.slice(0, 2).map((r) => r.name), yields.slice(-1).map((r) => r.name)));
  dots.forEach((d) => { d.show = labelled.has(d.label); });
  const pct90 = (v: number[]) => { const q = [...v].sort((a, b) => a - b); return q[Math.min(q.length - 1, Math.floor(q.length * 0.9))] * 1.1; }; // outliers sit on the edge; their tooltip still gives the real value
  const xT = ticks(pct90(both.map((r) => r.mid)), lakh, 4), yT = ticks(pct90(both.map((r) => r.rent as number)), rentK, 3);
  const priceAxis = ticks(Math.max(...ladder.map((r) => r.hi), 1), lakh, 4);
  const newest = p.areas.map((a) => a.sale?.price_as_of).filter((x): x is string => !!x).sort().pop() ?? p.priceAsOf;
  const asOf = newest ? `captured ${dmy(newest)}` : "latest capture";

  // ── added blocks: sources, rent by bedrooms, commercial, listing depth, project depth, booking
  const rentBands = (p.bhk?.rent?.flat ?? []).filter((b) => b.typical_low != null && b.typical_high != null && !b.limited);
  const commercial = (kind: "sale" | "rent") => {
    const unit = kind === "sale" ? "total" : "per_month"; // per-sq-ft cards are a different measure: never mixed into a total-price axis
    const best = new Map<string, MarketCard>();
    for (const c of p.cards) {
      if (c.segment !== "commercial" || c.listing_type !== kind || c.price_unit !== unit || c.typical_low == null || c.typical_high == null || (c.n_listings ?? 0) < 10) continue;
      const cur = best.get(c.ptype);
      if (!cur || (c.n_listings ?? 0) > (cur.n_listings ?? 0)) best.set(c.ptype, c);
    }
    return [...best.values()].sort((a, b) => (b.n_listings ?? 0) - (a.n_listings ?? 0));
  };
  const comSale = commercial("sale"), comRent = commercial("rent");
  const comOther = comSale.filter((c) => !["office", "shop"].includes(c.ptype)); // offices and shops already sit in the board's commercial block
  const ptLabel = (t: string) => t.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
  const depth = [...rows].sort((a, b) => b.n - a.n).slice(0, 10);
  const projTop = p.locProjects.filter((l) => l.projects > 0).sort((a, b) => b.projects - a.projects).slice(0, 10);
  const bk = p.units?.booking && p.units.booking.total > 0 ? p.units.booking : null;
  // ── Jantri: statutory land rate by village, flats first; a village links to an Atlas area only on an exact name match
  const jRows = (p.jantri?.rows ?? []).filter((r) => matchName(r.district, p.name) !== "none" && matchName(r.district, p.name) !== "review");
  const jType = ["Residential - Flat / Apartment", "Non-Agriculture Land (Open Plot)"].find((t) => new Set(jRows.filter((r) => r.land_type === t).map((r) => r.village)).size >= 8);
  const jByVillage = new Map<string, { village: string; median: number; n: number }>();
  for (const r of jRows.filter((x) => x.land_type === jType)) { const m = Number(r.j1_median); const cur = jByVillage.get(r.village); if (Number.isFinite(m) && (!cur || r.survey_rows > cur.n)) jByVillage.set(r.village, { village: r.village, median: m, n: r.survey_rows }); }
  const areaIx = nameIndex(p.areaNames, (a) => a.name); // spelling variants link; ambiguous or merely similar names do not
  const areaHref = { get: (v: string) => areaIx.find(v)?.item.href, has: (v: string) => !!areaIx.find(v) };
  const jTop = [...jByVillage.values()].sort((a, b) => b.median - a.median).slice(0, 10);
  const jMatched = [...jByVillage.values()].filter((v) => areaHref.has(v.village)).length;
  const jAsOf = jRows.map((r) => r.as_of).sort().pop();
  const measures = [
    pricedAreas >= 5 ? "Typical flat asking price by area" : null, both.length >= 6 ? "Gross asking yield by area" : null, p.rbi.length > 2 ? "RBI house price index" : null, p.nhb.length > 2 ? "NHB RESIDEX" : null,
    startY.length > 2 ? "GujRERA projects by declared start year" : null, doneY.length > 2 ? "GujRERA projects by declared completion year" : null, p.pipe ? "GujRERA registration status" : null, unitSegs.length > 1 ? "GujRERA declared units by class" : null,
  ].filter((x): x is string => !!x);
  const datasetJson = { "@context": "https://schema.org", "@type": "Dataset", name: `${p.name} housing market data wall`, description: `Charts of ${p.name} asking prices, rental yield, official price indices and GujRERA registered projects. Asking prices are not sale prices; project counts are not units.`,
    spatialCoverage: { "@type": "Place", name: `${p.name}, Gujarat, India` }, variableMeasured: measures.map((m) => ({ "@type": "PropertyValue", name: m })) };
  // ── cross-source blocks (2026-11-30): GujRERA register x listing asking prices, one row per area. Every takeaway is computed from the drawn numbers.
  const prof = new Map((p.profile?.areas ?? []).map((a) => [a.slug, a]));
  const supplyDots = rows.flatMap((r) => { const a = prof.get(r.slug); return a ? [{ ...r, new3: a.started_3y, units: a.units, projects: a.projects }] : []; });
  const medMid = median(supplyDots.map((r) => r.mid));
  const newTotal = supplyDots.reduce((a, r) => a + r.new3, 0);
  const newBelow = supplyDots.filter((r) => medMid != null && r.mid < medMid).reduce((a, r) => a + r.new3, 0);
  const sDots: Dot[] = supplyDots.map((r) => ({ label: r.name, x: r.mid, y: r.new3, r: Math.max(r.n, 10), href: r.href, tip: `${r.name}: typical flat asking ${rupeeShort(r.mid)}, ${r.new3} projects declared a start in the last three years, ${inr(r.n)} listings`, show: false }));
  const sLab = new Set([...supplyDots].sort((a, b) => b.new3 - a.new3).slice(0, 5).map((r) => r.name).concat([...supplyDots].sort((a, b) => b.mid - a.mid).slice(0, 2).map((r) => r.name)));
  sDots.forEach((d) => { d.show = sLab.has(d.label); });
  const sX = ticks(pct90(supplyDots.map((r) => r.mid)), lakh, 4), sY = ticks(Math.max(...supplyDots.map((r) => r.new3), 1), (v) => String(v), 4);
  const scale = (p.profile?.areas ?? []).flatMap((a) => (a.units != null && (a.unit_projects ?? 0) >= 8 ? [{ slug: a.slug, name: p.areaNames.find((x) => x.href.endsWith(`/${a.slug}`))?.name ?? a.slug, href: `${p.base}/${a.slug}`, avg: a.units / (a.unit_projects as number), projects: a.unit_projects as number }] : [])).sort((a, b) => b.avg - a.avg);
  const scaleShow = [...scale.slice(0, 6), ...scale.slice(-4)];
  const cityAvg = (() => { const u = (p.profile?.areas ?? []).reduce((a, x) => a + (x.units ?? 0), 0), n = (p.profile?.areas ?? []).reduce((a, x) => a + (x.unit_projects ?? 0), 0); return n ? u / n : null; })();
  const build = (p.profile?.build_time_by_start_year ?? []).filter((b) => b.year >= 2014 && b.year <= thisYear - 1);
  const b0 = build[0], b1 = build[build.length - 1];
  const bMin = build.reduce((m, b) => (b.median_months < m.median_months ? b : m), build[0] ?? { year: 0, projects: 0, median_months: 0 });
  const bMax = build.reduce((m, b) => (b.median_months > m.median_months ? b : m), build[0] ?? { year: 0, projects: 0, median_months: 0 });
  // ── who builds: size of promoters and their legal form (named promoters only; individuals' names are never stored)
  const allDevs = promoters.promoters.filter((d) => d.district === p.district);
  const devProjects = allDevs.reduce((a, d) => a + d.projects, 0);
  const bucket = (n: number) => (n === 1 ? 0 : n === 2 ? 1 : n <= 5 ? 2 : n <= 10 ? 3 : 4);
  const bucketNames = ["1 project", "2 projects", "3 to 5 projects", "6 to 10 projects", "11 or more"];
  const tail = bucketNames.map((label, i) => ({ label, projects: allDevs.filter((d) => bucket(d.projects) === i).reduce((a, d) => a + d.projects, 0), promoters: allDevs.filter((d) => bucket(d.projects) === i).length }));
  const top10 = [...allDevs].sort((a, b) => b.projects - a.projects).slice(0, 10).reduce((a, d) => a + d.projects, 0);
  const formOf = (t: string) => (/PARTNERSHIP FIRM/.test(t) && !/LIMITED LIABILITY/.test(t) ? "Partnership firm" : /LIMITED LIABILITY/.test(t) ? "LLP" : t === "COMPANY" ? "Company" : "Government, trust, other");
  const forms = ["Partnership firm", "LLP", "Company", "Government, trust, other"].map((label, i) => ({ label, v: allDevs.filter((d) => formOf(d.type) === label).length, color: [C.indigo, C.teal, C.amber, C.slate][i] })).filter((x) => x.v > 0);
  const devCov = promoters.districts?.[p.district as keyof typeof promoters.districts] as { total: number; named: number } | undefined;
  // ── four more cross-source blocks (Nash 2026-11-30: "add the first 4"): each states its own limit in the source line, and a block with too few areas does not render.
  const nameBySlug = new Map(rows.map((r) => [r.slug, r.name]));
  const midBySlug = new Map(rows.map((r) => [r.slug, r.mid]));
  // 1) developer-declared unit price against asking price
  const declared = (p.profile?.areas ?? []).flatMap((a) => (a.declared_price && midBySlug.has(a.slug) ? [{ slug: a.slug, name: nameBySlug.get(a.slug) as string, href: `${p.base}/${a.slug}`, dmax: a.declared_price.max, dmin: a.declared_price.min, ask: midBySlug.get(a.slug) as number, n: rows.find((r) => r.slug === a.slug)?.n ?? 10 }] : []));
  const dDots: Dot[] = declared.map((r) => ({ label: r.name, x: r.dmax, y: r.ask, r: Math.max(r.n, 10), href: r.href, tip: `${r.name}: asking ${rupeeShort(r.ask)}; developers declare ${rupeeShort(r.dmin)} to ${rupeeShort(r.dmax)} per unit`, show: false }));
  const dLab = new Set([...declared].sort((a, b) => b.ask / b.dmax - a.ask / a.dmax).slice(0, 3).map((r) => r.name).concat([...declared].sort((a, b) => a.ask / a.dmax - b.ask / b.dmax).slice(0, 2).map((r) => r.name), [...declared].sort((a, b) => b.n - a.n).slice(0, 3).map((r) => r.name)));
  dDots.forEach((d) => { d.show = dLab.has(d.label); });
  const dRatio = declared.map((r) => r.ask / r.dmax).sort((a, b) => a - b);
  const dX = ticks(pct90(declared.map((r) => r.dmax)), lakh, 4), dY = ticks(pct90(declared.map((r) => r.ask)), lakh, 4);
  // 3) asking price per sq m against the Jantri flat rate, and 4) carpet against super built-up price per sq ft
  const psfBy = new Map((p.psf?.areas ?? []).map((a) => [a.slug, a]));
  const jRatio = [...jByVillage.values()].flatMap((v) => {
    const hit = areaIx.find(v.village); if (!hit || !jType?.startsWith("Residential - Flat")) return [];
    const slug = hit.item.href.split("/").pop() as string, a = psfBy.get(slug); const basis = a?.super_built_up ?? a?.carpet; if (!basis || !(v.median > 0)) return [];
    const sqm = basis.per_sqft * 10.764; return [{ name: hit.item.name, href: hit.item.href, ratio: sqm / v.median, sqm, jantri: v.median, basis: a?.super_built_up ? "super built-up" : "carpet" }];
  }).sort((a, b) => b.ratio - a.ratio);
  const loading = (p.psf?.areas ?? []).flatMap((a) => (a.carpet && a.super_built_up ? [{ slug: a.slug, name: nameBySlug.get(a.slug) ?? a.slug, href: `${p.base}/${a.slug}`, ratio: a.carpet.per_sqft / a.super_built_up.per_sqft, c: a.carpet.per_sqft, s: a.super_built_up.per_sqft, nc: a.carpet.n_listings, ns: a.super_built_up.n_listings }] : [])).sort((a, b) => b.ratio - a.ratio);
  // 2) bookings as developers report them, among the projects that report
  const booked = (p.profile?.areas ?? []).flatMap((a) => (a.booking && a.booking.reporting_projects >= 8 && a.booking.units > 0 ? [{ slug: a.slug, name: p.areaNames.find((x) => x.href.endsWith(`/${a.slug}`))?.name ?? a.slug, href: `${p.base}/${a.slug}`, share: a.booking.booked / a.booking.units, booked: a.booking.booked, units: a.booking.units, rep: a.booking.reporting_projects, all: a.booking.reporting_projects + a.booking.not_reporting_projects }] : [])).sort((a, b) => b.share - a.share);
  const bookedShow = [...booked.slice(0, 6), ...booked.slice(-4)].filter((r, i, arr) => arr.findIndex((x) => x.slug === r.slug) === i);
  if (p.part === "builders") {
    if (allDevs.length < 50 || tail[0].projects === 0) return null;
    return (
      <Group id="builder-patterns" label="bp-h" eyebrow="GujRERA public project pages" title={`How concentrated is building in ${p.name}?`}>
            <Panel id="d-devtail" span={2} title="Projects by size of promoter" source={`GujRERA public project pages, ${inr(devCov?.named ?? devProjects)} of ${inr(devCov?.total ?? devProjects)} ${p.district} district projects with a named company, LLP or firm; individuals' names are not stored. A promoter is one registered name; the same group can register under several names.`}
              takeaway={<><b>{Math.round((tail[0].projects / devProjects) * 100)}%</b> of projects come from promoters with a single project; the ten largest promoters hold only <b>{Math.round((top10 / devProjects) * 100)}%</b> across {inr(allDevs.length)} names.</>}>
              <HBars label="Projects by size of promoter" color={C.indigo} rows={tail.map((b) => ({ label: b.label, v: b.projects, text: `${inr(b.projects)} (${Math.round((b.projects / devProjects) * 100)}%)`, sub: `${inr(b.promoters)} promoters` }))} />
            </Panel>
            <Panel id="d-devtype" title="Legal form of promoters" source="Constitution as recorded on the register, one count per promoter name."
              takeaway={<><b>{forms[0].label}</b> is the most common form: {inr(forms[0].v)} of {inr(forms.reduce((a, f) => a + f.v, 0))} promoters.</>}>
              <Ring label="Promoters by legal form" centre={inr(forms.reduce((a, f) => a + f.v, 0))} caption="promoters" segs={forms.sort((a, b) => b.v - a.v)} />
            </Panel>
</Group>
    );
  }
  if (p.part === "prices") {
    return (
      <Group id="price-insights" label="pi-h" eyebrow="What the asking prices imply" title="What the asking prices imply and how they compare">
          {dots.length >= 6 && (
            <Panel id="d-buyrent" title="Buy price against monthly rent" source={`Each dot is an area; size = buy listings. Dashed rays mark gross asking yield (annual asking rent ÷ asking price). ${asOf}.`}
              takeaway={<>Areas on the upper rays pay more rent per rupee of price; the median is <b>{medYield?.toFixed(1)}%</b> a year on asking figures.</>}>
              <Scatter dots={dots} label="Flat asking price against asking rent by area" xTitle="Typical buy price (midpoint)" yTitle="Rent per month" xTicks={xT.list} yTicks={yT.list}
                rays={[3, 5, 7].map((y) => ({ k: y / 100 / 12, text: `${y}%` }))} />
            </Panel>
          )}


          {yields.length >= 8 && (
            <Panel id="d-yield" title="Gross asking yield, highest and lowest areas" source="Annual asking rent ÷ typical asking price, flats, areas with 10+ buy and 10+ rent listings. A comparison of asking figures, not a return."
              takeaway={<><b>{yields[0].name}</b> reads {yields[0].yld.toFixed(1)}% and <b>{yields[yields.length - 1].name}</b> {yields[yields.length - 1].yld.toFixed(1)}%: a {(yields[0].yld - yields[yields.length - 1].yld).toFixed(1)} point spread between areas.</>}>
              <HBars label="Gross asking yield by area" color={C.teal}
                rows={[...yields.slice(0, 6), ...yields.slice(-4)].map((r, i) => ({ label: r.name, v: r.yld, text: `${r.yld.toFixed(1)}%`, href: r.href, color: i < 6 ? C.teal : C.coral, sub: `buy ${rupeeShort(r.mid)} · rent ${rupeeShort(r.rent as number)}` }))} />
            </Panel>
          )}


          {saleBhk.length >= 3 && (
            <Panel id="d-bhkmix" title="Flats for sale by bedrooms" source="Distinct flat listings with a stated bedroom count (source listings, deduplicated)."
              takeaway={<>{(() => { const t = saleBhk.reduce((a, b) => a + b.n, 0), top = [...saleBhk].sort((a, b) => b.n - a.n)[0]; return <><b>{top.bhk} BHK</b> is {Math.round((top.n / t) * 100)}% of the {inr(t)} listings.</>; })()}</>}>
              <Cols label="Flats for sale by bedrooms" color={C.teal} cols={saleBhk.map((b) => ({ label: `${b.bhk} BHK`, v: b.n }))} />
            </Panel>
          )}


          {comOther.length >= 1 && (() => { const ax = ticks(Math.max(...comOther.map((c) => c.typical_high as number)), lakh, 4); return (
            <Panel id="d-comsale" title="Other commercial property for sale" source="Source asking prices (total price, not per sq ft), commercial for sale; typical = middle 80%; types with 10+ listings. Offices and shops are in the commercial block in the price section above."
              takeaway={<>{ptLabel(comOther[0].ptype)} is the most listed other commercial type ({inr(comOther[0].n_listings ?? 0)} listings), asking <b>{rupeeShort(comOther[0].typical_low as number)}</b> to <b>{rupeeShort(comOther[0].typical_high as number)}</b>.</>}>
              <RangeBars color={C.teal} label="Typical commercial asking price" axis={{ max: ax.max, ticks: ax.list }}
                rows={comOther.map((c) => ({ label: ptLabel(c.ptype), lo: c.typical_low as number, hi: c.typical_high as number, lowText: rupeeShort(c.typical_low as number), highText: rupeeShort(c.typical_high as number), n: c.n_listings ?? 0 }))} />
            </Panel>); })()}


          {jType && jTop.length >= 8 && (
            <Panel id="d-jantri" title={`Statutory (Jantri) rate by village · ${jType.split(" - ").pop()?.replace(/ \(.*\)$/, "").toLowerCase()}`}
              source={`Gujarat Jantri statutory rates${jAsOf ? `, observed ${dmy(jAsOf)}` : ""}; rupees per sq m (column j1, the rate for this property class; the page's own area field is in sq m), median over survey rows of that village. Government rates for stamp duty: context only, never a market price. Asking prices on this page are per sq ft, so the two are not compared.`}
              takeaway={<><b>{jTop[0].village}</b> has the highest statutory rate, <b>{inr(jTop[0].median)}</b>; {inr(jByVillage.size)} villages carry a rate for this class, {inr(jMatched)} match an Atlas area by name.</>}>
              <HBars label="Statutory rate by village" color={C.slate} rows={jTop.map((v) => ({ label: v.village, v: v.median, text: `${inr(v.median)}/sq m`, href: areaHref.get(v.village), sub: `${v.n} survey rows` }))} />
            </Panel>
          )}

            {dDots.length >= 8 && (
              <Panel id="d-declared" span={2} title="What developers declare against what homes ask" source={`Developer-declared unit price (median of each project's own maximum, projects with a usable price, areas with 5+) against typical flat asking price (${asOf}). Limit: the register does not say what a declared unit price covers (which unit, and whether parking, GST or land are in it), so this compares two different kinds of figure and is not a new-build against resale price gap.`}
                takeaway={<>Typical asking is <b>{dRatio[0].toFixed(1)}x to {dRatio[dRatio.length - 1].toFixed(1)}x</b> the declared maximum across {inr(declared.length)} areas; the gap is widest in <b>{[...declared].sort((a, b) => b.ask / b.dmax - a.ask / a.dmax)[0].name}</b>.</>}>
                <Scatter dots={dDots} label="Typical flat asking price against the developer-declared maximum unit price, by area" xTitle="Developer-declared maximum unit price (median)" yTitle="Typical flat asking price" xTicks={dX.list} yTicks={dY.list}
                  rays={[1, 2, 3, 4].map((k) => ({ k, text: k === 1 ? "equal" : `${k}x` }))} />
              </Panel>
            )}

            {jRatio.length >= 5 && (
              <Panel id="d-jantrysqm" title="Asking price against the statutory (Jantri) rate" source={`Asking price per sq m (typical flat price per sq ft on the area's stated basis x 10.764) divided by the Jantri flat rate in rupees per sq m (${jAsOf ? `observed ${dmy(jAsOf)}` : "latest observation"}), for the ${jRatio.length} areas whose name matches a Jantri village exactly. Limit: the Jantri class is not stated to be carpet or built-up, and one village row stands for a whole zone, so the ratio is indicative and swings widely between neighbours.`}
                takeaway={<>Where an area matches a Jantri village, flat asking is <b>{jRatio[jRatio.length - 1].ratio.toFixed(1)}x to {jRatio[0].ratio.toFixed(1)}x</b> the statutory rate; the highest is <b>{jRatio[0].name}</b>.</>}>
                <HBars label="Asking price per sq m divided by the Jantri flat rate" color={C.slate} rows={jRatio.slice(0, 10).map((r) => ({ label: r.name, v: r.ratio, text: `${r.ratio.toFixed(1)}x`, href: r.href, sub: `₹${inr(Math.round(r.sqm))} asking vs ₹${inr(r.jantri)} Jantri per sq m (${r.basis})` }))} />
              </Panel>
            )}

            {loading.length >= 5 && (
              <Panel id="d-loading" title="Carpet price against super built-up price per sq ft" source={`Typical flat asking price per sq ft on each basis, areas with 10+ listings on both. Limit: the two prices come from different listings (a listing states one basis), so this is a ratio of two unpaired medians and not the loading of any one home; it can overstate how much extra area a buyer pays for.`}
                takeaway={<>The carpet price per sq ft runs <b>{Math.round((loading[loading.length - 1].ratio - 1) * 100)}% to {Math.round((loading[0].ratio - 1) * 100)}%</b> above the super built-up price across {inr(loading.length)} areas.</>}>
                <HBars label="Carpet price per sq ft divided by super built-up price per sq ft" color={C.teal} rows={loading.slice(0, 10).map((r) => ({ label: r.name, v: r.ratio, text: `${r.ratio.toFixed(2)}x`, href: r.href, sub: `₹${inr(r.c)} carpet (${r.nc} listings) / ₹${inr(r.s)} super (${r.ns})` }))} />
              </Panel>
            )}
</Group>
    );
  }
  if (p.part === "supply") {
    return (
      <Group id="supply-timeline" label="st-h" eyebrow="GujRERA register beside asking prices" title="Where projects are going up, how big, and how long they say they take">
            {sDots.length >= 8 && medMid != null && newTotal > 0 && (
              <Panel id="d-supplyprice" span={2} title="Where new supply is, against what homes cost" source={`Typical flat asking price (middle 80%, areas with 10+ listings, ${asOf}) against registered projects that declared a start in the last three calendar years (GujRERA register${p.profile?.as_of ? `, ${dmy(p.profile.as_of)}` : ""}). Dot size = listings. A supply signal beside an asking level, not a forecast.`}
                takeaway={<><b>{Math.round((newBelow / newTotal) * 100)}%</b> of the {inr(newTotal)} projects started in the last three years sit in areas whose typical asking is below the city median of <b>{rupeeShort(medMid)}</b>; <b>{[...supplyDots].sort((a, b) => b.new3 - a.new3)[0].name}</b> alone declared {inr([...supplyDots].sort((a, b) => b.new3 - a.new3)[0].new3)}.</>}>
                <Scatter dots={sDots} label="Typical flat asking price against projects started in the last three years, by area" xTitle="Typical flat asking price (midpoint)" yTitle="Projects started, last 3 years" xTicks={sX.list} yTicks={sY.list} />
              </Panel>
            )}

            {scale.length >= 8 && (
              <Panel id="d-scale" title="How big the projects are" source={`Declared units per registered project (GujRERA unit inventory, projects that filed unit lines; areas with 8+ such projects). ${cityAvg != null ? `District average ${inr(Math.round(cityAvg))} units. ` : ""}Units as filed, not homes sold or finished.`}
                takeaway={<><b>{scale[0].name}</b> projects declare about <b>{inr(Math.round(scale[0].avg))}</b> units each, {Math.round(scale[0].avg / scale[scale.length - 1].avg)}x the <b>{inr(Math.round(scale[scale.length - 1].avg))}</b> of {scale[scale.length - 1].name}.</>}>
                <HBars label="Declared units per project by area" color={C.indigo} rows={scaleShow.map((r, i) => ({ label: r.name, v: r.avg, text: `${inr(Math.round(r.avg))} units`, href: r.href, color: i < 6 ? C.indigo : C.teal, sub: `${r.projects} projects` }))} />
              </Panel>
            )}

            {booked.length >= 6 && (
              <Panel id="d-bookedarea" title="Reported bookings by area" source={`Units reported booked as a share of the declared units in the projects that report bookings (GujRERA unit inventory, collected through ${p.units?.collected_through ? dmy(p.units.collected_through) : "the latest filing"}; areas with 8+ reporting projects). Limit: developers' own figures, unverified, and many projects do not report (the count is shown on each row), so a low share can mean non-reporting rather than weak demand.`}
                takeaway={<>Among reporting projects, <b>{booked[0].name}</b> shows the highest booked share (<b>{Math.round(booked[0].share * 100)}%</b>) and <b>{booked[booked.length - 1].name}</b> the lowest (<b>{Math.round(booked[booked.length - 1].share * 100)}%</b>).</>}>
                <HBars label="Units reported booked, share of declared units in reporting projects" color={C.coral} rows={bookedShow.map((r) => ({ label: r.name, v: r.share, text: `${(r.share * 100).toFixed(1)}%`, href: r.href, sub: `${inr(r.booked)} of ${inr(r.units)} units · ${r.rep} of ${r.all} projects report` }))} />
              </Panel>
            )}

            {build.length >= 6 && (
              <Panel id="d-buildtime" title="How long developers say they will take" source={`Median declared build time: months between the declared start and the declared completion on the GujRERA register, by declared start year (years with 5+ projects). A plan on the register, not delivery.`}
                takeaway={<>Median declared build time is shortest for <b>{bMin.year}</b> starts (<b>{bMin.median_months}</b> months) and longest for <b>{bMax.year}</b> starts (<b>{bMax.median_months}</b>); the latest full year, {b1.year}, declares <b>{b1.median_months}</b>.</>}>
                <WideCols label="Median declared build time in months by declared start year" color={C.indigo} cols={build.map((b) => ({ label: String(b.year), v: b.median_months, hi: b.year === bMax.year }))} />
              </Panel>
            )}


          {doneY.length > 2 && (
            <Panel id="d-done" span={2} title="Projects by declared completion year" source="GujRERA declared completion dates: a plan on the register, not delivery. The current year is highlighted."
              takeaway={<><b>{inr(doneY.filter((y) => y.y >= thisYear).reduce((a, y) => a + y.v, 0))}</b> projects declare a completion in {thisYear} or later; the busiest year is {doneY.reduce((b, y) => (y.v > b.v ? y : b)).y}.</>}>
              <WideCols label="Projects by declared completion year" color={C.indigo} hiColor={C.coral} cols={doneY.map((y) => ({ label: String(y.y), v: y.v, hi: y.y === thisYear }))} />
            </Panel>
          )}

</Group>
    );
  }
  // headline tiles: only the ones this city has data for (no "n/a" tiles); fewer than two and the strip is not shown at all
  const tiles = [
    medBuy != null ? { key: "ask", value: rupeeShort(medBuy), label: `median flat asking, middle band of ${pricedAreas} areas`, spark: null as ReactNode } : null,
    medYield != null ? { key: "yld", value: `${medYield.toFixed(1)}%`, label: `median gross asking yield, ${both.length} areas`, spark: null as ReactNode } : null,
    rl?.yoy_pct != null ? { key: "rbi", value: pct(rl.yoy_pct), label: "RBI house price index, over the year", spark: <Spark pts={p.rbi.map((x) => x.value)} color={C.indigo} label={`RBI index, ${p.rbi.length} quarters`} /> } : null,
    nl?.yoy_pct != null ? { key: "nhb", value: pct(nl.yoy_pct), label: "NHB RESIDEX lender valuations, over the year", spark: <Spark pts={p.nhb.map((x) => x.value)} color={C.deep} label={`NHB RESIDEX, ${p.nhb.length} points`} /> } : null,
  ].filter((t): t is NonNullable<typeof t> => t !== null);
  if (tiles.length < 2) return null; // no headline strip, no empty band
  return (
    <section id="dashboard" className="dash" aria-label={`${p.name} headline numbers`}>
      <div className="b-w">
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(datasetJson) }} />
        {tiles.length >= 2 ? (
          <ul className="dk-row" aria-label={`${p.name} headline numbers`}>
            {tiles.map((t) => (<li key={t.key} className={`dk${t.spark ? " dk-3" : ""}`}><b>{t.value}</b><span>{t.label}</span>{t.spark}</li>))}
          </ul>
        ) : null}
      </div>
    </section>
  );
}
