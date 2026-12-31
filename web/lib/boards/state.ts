/** Live values for the State board (Gujarat today). Counts and ranges only from the API; never copied from the mockup. */
import { getCityLocalities, getDistricts, getMarketCities, getStateStats, type MarketCities } from "@/lib/api";
import { dmy, inr, slugify } from "@/lib/format";
import { axis, span } from "@/lib/tpl";
import { ads, chrome } from "./common";

// The board's district tile map (row, column); names as the boundary file spells them.
const TILES: [string, string, number, number][] = [
  ["VT", "Vav-Tharad", 1, 4], ["BK", "Banaskantha", 1, 5], ["KA", "Kutch", 2, 2], ["PA", "Patan", 2, 4], ["ME", "Mehsana", 2, 5], ["SK", "Sabarkantha", 2, 6],
  ["AR", "Aravalli", 2, 7], ["MB", "Morbi", 3, 3], ["SN", "Surendranagar", 3, 4], ["AH", "Ahmedabad", 3, 5], ["GN", "Gandhinagar", 3, 6], ["MS", "Mahisagar", 3, 7],
  ["DH", "Dahod", 3, 8], ["DD", "Devbhumi Dwarka", 4, 1], ["JM", "Jamnagar", 4, 2], ["RJ", "Rajkot", 4, 3], ["BT", "Botad", 4, 4], ["AN", "Anand", 4, 5],
  ["KH", "Kheda", 4, 6], ["PM", "Panchmahal", 4, 7], ["CU", "Chhota Udaipur", 4, 8], ["PB", "Porbandar", 5, 2], ["JU", "Junagadh", 5, 3], ["AM", "Amreli", 5, 4],
  ["BV", "Bhavnagar", 5, 5], ["BR", "Bharuch", 5, 6], ["VD", "Vadodara", 5, 7], ["NR", "Narmada", 5, 8], ["GS", "Gir Somnath", 6, 3], ["SU", "Surat", 6, 6],
  ["TP", "Tapi", 6, 7], ["NV", "Navsari", 7, 6], ["DG", "Dang", 7, 7], ["VL", "Valsad", 8, 6],
];
const LV = [["transparent", "#B5C2D0", "1.5px dashed #5B7389"], ["#17324A", "#FFFFFF", "0"], ["#1F5563", "#FFFFFF", "0"], ["#23807F", "#FFFFFF", "0"], ["#2FC4B5", "#0A1424", "0"], ["#A5F2E7", "#0A1424", "0"]];
// cities whose name is not their district's name
const CITY_DISTRICT: Record<string, string> = { Vapi: "Valsad", "GIFT City": "Gandhinagar", Nadiad: "Kheda", Gandhidham: "Kutch", Bhuj: "Kutch", Mehsana: "Mehsana", Morbi: "Morbi" };
const pct = (a: number, b: number) => (b > 0 ? `${Math.round((a / b) * 100)}%` : "");
const latest = (m: MarketCities | null) => (m?.cities ?? []).map((c) => c.price_as_of).filter((d): d is string => !!d).sort().pop() ?? null;

export async function stateData(stateSlug: string, name: string) {
  const [districts, stats, sale, rent, amd, gift] = await Promise.all([
    getDistricts(stateSlug), getStateStats(stateSlug), getMarketCities("sale"), getMarketCities("rent"), getCityLocalities("ahmedabad"), getCityLocalities("gift-city"),
  ]);
  const st = slugify(name);
  const inSt = (m: MarketCities | null) => (m?.cities ?? []).filter((c) => slugify(c.state ?? "") === st && c.low != null && c.high != null);
  const sCities = inSt(sale), rCities = inSt(rent);
  const ranged = new Set([...sCities, ...rCities].map((c) => c.city));

  // usable listings per city (every type and segment), largest first
  const byCity = new Map<string, number>((stats?.city_totals ?? []).map((c) => [c.city, c.usable]));
  const cityRows = [...byCity.entries()].filter(([c]) => ranged.has(c)).sort((a, b) => b[1] - a[1]);
  const maxC = cityRows[0]?.[1] ?? 1;
  const areas = (c: string) => (c === "Ahmedabad" && amd ? `${inr(amd.localities.length)} areas` : "city level");
  const cityHref = (c: string) => `/${st}/${slugify(c)}`;
  const cities = cityRows.slice(0, 10).map(([c, n], i) => ({ i: i + 1, n: c, v: inr(n), tag: areas(c), w: `${Math.max((n / maxC) * 100, 1.5)}%`, href: cityHref(c) }));
  const allDir = cityRows.map(([c, n], i) => ({ i: i + 1, n: c, v: inr(n), tag: areas(c), href: cityHref(c) }));

  // districts: registered projects, five shades by rank, unshaded = no records in the export
  const dRows = (districts?.districts ?? []).filter((d) => d.projects_total != null).sort((a, b) => (b.projects_total ?? 0) - (a.projects_total ?? 0));
  const rank = new Map(dRows.map((d, i) => [d.district, i]));
  const count = new Map(dRows.map((d) => [d.district, d.projects_total ?? 0]));
  const cityDistricts = new Set([...ranged].map((c) => CITY_DISTRICT[c] ?? c));
  const tiles = TILES.map(([code, dname, r, c]) => {
    const k = rank.get(dname);
    const lv = k == null ? 0 : 5 - Math.min(4, Math.floor((k / Math.max(1, dRows.length)) * 5));
    const [bg, fg, bd] = LV[lv];
    const city = [...ranged].find((x) => x === dname);
    return { code, name: k == null ? `${dname}: no records in this export` : `${dname}: ${inr(count.get(dname) ?? 0)} registered projects`, ga: `${r}/${c}`, bg, fg, bd,
      n: k != null && k < 5 ? inr(count.get(dname) ?? 0) : "", city: cityDistricts.has(dname), href: city ? cityHref(city) : "#cities" };
  });
  const projects = dRows.reduce((a, d) => a + (d.projects_total ?? 0), 0);
  const maxD = dRows[0]?.projects_total ?? 1;
  const rest = dRows.slice(5);
  const dist = [...dRows.slice(0, 5).map((d) => ({ n: d.district, v: inr(d.projects_total ?? 0), w: `${((d.projects_total ?? 0) / maxD) * 100}%`, c: "#2FC4B5" })),
    ...(rest.length ? [{ n: `${rest.length} other districts`, v: inr(rest.reduce((a, d) => a + (d.projects_total ?? 0), 0)), w: `${(rest.reduce((a, d) => a + (d.projects_total ?? 0), 0) / maxD) * 100}%`, c: "#5B7389" }] : [])];

  // flats: buy and rent bands for the five largest cities, each measure on its own log axis
  const top5 = cityRows.slice(0, 5).map(([c]) => c);
  const sOf = (c: string) => sCities.find((x) => x.city === c), rOf = (c: string) => rCities.find((x) => x.city === c);
  const sAx = axis(top5.flatMap((c) => [sOf(c)?.low ?? 0, sOf(c)?.high ?? 0])), rAx = axis(top5.flatMap((c) => [rOf(c)?.low ?? 0, rOf(c)?.high ?? 0]));
  const none = { left: "0%", width: "0%" };
  const bands = top5.map((c) => {
    const s = sOf(c), r = rOf(c);
    const sf = s ? span(s.low as number, s.high as number, sAx) : none, st2 = s?.typical_low != null && s.typical_high != null ? span(s.typical_low, s.typical_high, sAx) : none;
    const rf = r ? span(r.low as number, r.high as number, rAx) : none, rt = r?.typical_low != null && r.typical_high != null ? span(r.typical_low, r.typical_high, rAx) : none;
    return { n: c, href: cityHref(c), l1: sf.left, w1: sf.width, l2: st2.left, w2: st2.width, l3: rf.left, w3: rf.width, l4: rt.left, w4: rt.width };
  });

  // what is listed: every distinct listing identity, and the usable share
  const L = (lt: string, sg: string) => (stats?.listings ?? []).find((x) => x.listing_type === lt && x.segment === sg);
  const parts = [L("sale", "residential"), L("rent", "residential"), L("sale", "commercial"), L("rent", "commercial")];
  const total = parts.reduce((a, p) => a + (p?.n ?? 0), 0), usable = parts.reduce((a, p) => a + (p?.usable ?? 0), 0);
  const colors = ["#2FC4B5", "#F0825A", "#A5F2E7", "#F9C2AC"];
  let acc = 0;
  const conic = `conic-gradient(${parts.map((p, i) => { const a = acc; acc += total ? ((p?.n ?? 0) / total) * 100 : 0; return `${colors[i]} ${a.toFixed(1)}% ${acc.toFixed(1)}%`; }).join(",")})`;
  const f = (i: number) => inr(parts[i]?.n ?? 0);

  // completion years: two years back to four ahead
  const yNow = new Date().getFullYear();
  const yr = new Map((stats?.completion_years ?? []).map((y) => [y.year, y.n]));
  // EVERY declared year, first to last, zero-filled: the chart and its total describe the same set (it drew 2024-2030 = 10,271 under a total of 17,126)
  const yKeys = [...yr.keys()].filter((y) => Number.isFinite(y)), y0 = yKeys.length ? Math.min(...yKeys) : yNow, y1 = yKeys.length ? Math.max(...yKeys) : yNow;
  const ys = Array.from({ length: y1 - y0 + 1 }, (_, i) => y0 + i);
  const maxY = Math.max(1, ...ys.map((y) => yr.get(y) ?? 0));
  const yrs = ys.map((y, i) => ({ h: `${Math.max(2, ((yr.get(y) ?? 0) / maxY) * 100)}%`, c: y < yNow ? "#383BA0" : "#9A9DFF", l: ys.length > 9 && (ys.length - 1 - i) % 2 === 1 ? "" : `'${String(y).slice(2)}`, t: `${y}: ${inr(yr.get(y) ?? 0)} projects${y >= yNow ? " (this year or later: a planned date)" : ""}` }));

  const giftZones = gift?.localities.length ?? 0, giftProj = (gift?.localities ?? []).reduce((a, l) => a + (l.supply.projects.value ?? 0), 0);
  const asOfList = dmy(latest(sale)), asOfProj = dmy(districts?.export_coverage?.as_of ?? null);
  const dir1 = allDir.slice(0, 6), dir2 = allDir.slice(6);
  return {
    ...chrome(), ad: ads(name), name,
    kProj: inr(projects), kListings: inr(total), kCityRanges: inr(stats?.ranges?.city ?? 0), kCities: inr(stats?.ranges?.cities ?? ranged.size),
    kDistricts: `${dRows.length} of ${TILES.length}`, nNoRec: TILES.length - TILES.filter(([, d]) => rank.has(d)).length, nWithRec: dRows.length,
    asOfProj, asOfList, nTop: cities.length,
    tiles, cities, dist, bands, dir1, dir2, moreLabel: "Ranked by usable listings ↑",
    mix: { aria: `Donut: homes for sale ${f(0)}, homes for rent ${f(1)}, commercial for sale ${f(2)}, commercial for rent ${f(3)}`, conic, sr: f(0), rr: f(1), sc: f(2), rc: f(3) },
    use: { u: usable, x: total - usable, uf: inr(usable), xf: inr(total - usable), pct: pct(usable, total), aria: `${inr(usable)} usable, ${inr(total - usable)} excluded` },
    yrs, yrSpan: y0 === y1 ? `${y0}` : `${y0}–${y1}`, yrN: inr([...yr.values()].reduce((a, n) => a + n, 0)), yrFuture: inr(ys.filter((y) => y >= yNow).reduce((a, y) => a + (yr.get(y) ?? 0), 0)), yrTable: ys.map((y) => ({ y: String(y), n: inr(yr.get(y) ?? 0) })),
    jan: { rows: inr(stats?.jantri?.rows ?? 0), villages: inr(stats?.jantri?.villages ?? 0), districts: inr(stats?.jantri?.districts ?? 0) },
    gift: { href: `/${st}/gift-city`, line: `${giftZones} zones · ${inr(giftProj)} linked projects · no price range yet` },
  };
}
