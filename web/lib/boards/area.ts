/** Live values for the Area board (Bopal is the reference). Ranges with n and date, measures never mixed. */
import { apiGet, getCityLocalities, getCityMarket, getIndexSeries, getLocality, getLocalityMarket } from "@/lib/api";
import { dmy, inr, rupeeShort } from "@/lib/format";
import { siblingLinks } from "@/lib/area-siblings";
import { BUDGET_MAX, BUDGET_MIN, type LensData, type LensType } from "@/lib/lens";
import { localityCoords, nearest } from "@/lib/geo";
import { ads, chrome, indexChart } from "./common";
import { bars, latestOf, NONE, pick, rangeText } from "./market";
import { priceTile } from "./tiles";

export const LENS_MIN = BUDGET_MIN, LENS_MAX = BUDGET_MAX, LENS_START = 75; // lakh, the board's slider (one range with the typed field)
/** The API takes 1 to 3 areas and keeps their order: this area first, then up to two others for the comparison. */
export const lensUrl = (lakh: number, slugs: string[], city: string, type: LensType = "flat") =>
  `/budget-lens?budget_inr=${lakh * 100_000}&areas=${slugs.slice(0, 3).join(",")}&city=${encodeURIComponent(city)}&type=${type}`;
/** This area has evidence for a type when the lens returns a range or a typical size for it. */
const hasOwnEvidence = (d: LensData | null, slug: string) => {
  const a = d?.areas.find((x) => x.slug === slug);
  return !!a && ("size_sqft_range" in a || (a.typical_sizes?.length ?? 0) > 0);
};
/** the lens result in the board's two boxes: carpet (bar on a 0-3,200 sqft scale) and super built-up, kept apart */
const CONTEXT = "Shown for context and never merged into today's range.";
/** The "Earlier evidence" caption: dated when the collection date is a real date, else says so plainly (never "dated date not
 *  stated" or "1 undefined 2026"). The no-older case is its own sentence: nothing is shown, so no "shown for context" tail. */
export function olderLead(iso: string | null | undefined): string {
  const d = iso ? dmy(iso) : "";
  return /^\d{1,2} [A-Z][a-z]{2} \d{4}$/.test(d) ? `From an earlier collection, dated ${d}. ${CONTEXT}` : `Collection date unavailable. ${CONTEXT}`;
}
export const NO_OLDER = "No earlier collection for this area.";

export function lensView(d: LensData | null, slug?: string) {
  const ts = (slug ? d?.areas.find((a) => a.slug === slug) : d?.areas[0])?.typical_sizes ?? [];
  const c = ts.find((t) => t.area_basis === "carpet"), s = ts.find((t) => t.area_basis === "super_built_up");
  const max = 3200;
  return {
    lo: c ? inr(c.size_sqft.low) : "–", hi: c ? inr(c.size_sqft.high) : "–",
    barLeft: c ? `${Math.min(100, (c.size_sqft.low / max) * 100)}%` : "0%", barWidth: c ? `${Math.min(100, ((c.size_sqft.high - c.size_sqft.low) / max) * 100)}%` : "0%",
    superLo: s ? inr(s.size_sqft.low) : "–", superHi: s ? inr(s.size_sqft.high) : "–",
    lensNote: c || s ? `Likely sizes from the typical asking price per square foot, not a quote. Carpet: ${inr(c?.n_listings ?? 0)} listings; super built-up: ${inr(s?.n_listings ?? 0)}.` : "Not enough flat listings with a stated area measure to size this budget yet.",
  };
}
export const budgetLabel = (b: number) => (b < 100 ? `${b} lakh` : `${(b / 100).toFixed(2).replace(/\.?0+$/, "")} crore`);

export async function areaData(stateSlug: string, stateName: string, citySlug: string, slug: string) {
  const [mkt, loc, city, cityLocs, series, lens] = await Promise.all([
    getLocalityMarket(slug, citySlug), getLocality(slug, citySlug), getCityMarket(citySlug), getCityLocalities(citySlug),
    getIndexSeries("rbi_hpi", "city", citySlug.replace(/-/g, " ")), apiGet<LensData>(lensUrl(LENS_START, [slug], citySlug)),
  ]);
  const name = mkt?.name ?? loc?.name ?? slug, cityName = mkt?.city ?? city?.name ?? citySlug;
  const cards = mkt?.cards ?? [];
  const sF = pick(cards, "sale", "flat", "total"), rF = pick(cards, "rent", "flat", "per_month");
  const sH = pick(cards, "sale", "house", "total"), rH = pick(cards, "rent", "house", "per_month"), sP = pick(cards, "sale", "plot", "total");
  const hb = bars([sF]), hr = bars([rF]), tb = bars([sF, sH, sP]), tr = bars([rF, rH]);
  // neighbours: the city's other areas with the most flat sale listings, on one shared axis with this area
  const ranged = (city?.areas ?? []).filter((a) => a.slug !== slug && a.sale);
  const hasCoords = localityCoords(cityName, name) != null;
  const near = nearest(cityName, name, ranged.map((a) => a.name), 4); // without coordinates this is not a distance order: labelled "Other areas"
  const others = near.map((n) => ranged.find((a) => a.name === n)!).filter(Boolean);
  const nb = bars([sF, ...others.map((a) => a.sale)]);
  // Budget Lens: this area and its first two other areas on the same budget; which types this area has evidence for
  const compareSlugs = [slug, ...others.slice(0, 2).map((a) => a.slug)];
  const [cmp0, lensHouse, lensPlot] = await Promise.all([
    apiGet<LensData>(lensUrl(LENS_START, compareSlugs, citySlug)).catch(() => null),
    apiGet<LensData>(lensUrl(LENS_START, [slug], citySlug, "house")).catch(() => null),
    apiGet<LensData>(lensUrl(LENS_START, [slug], citySlug, "plot")).catch(() => null),
  ]);
  const lensAvail: Record<LensType, boolean> = { flat: hasOwnEvidence(lens, slug), house: hasOwnEvidence(lensHouse, slug), plot: hasOwnEvidence(lensPlot, slug) };
  const nrow = (a: (typeof others)[number]) => { const b = nb(a.sale); const t = priceTile(a.sale, "total"); return { num: t ? `${t.low} – ${t.high} · typical ${t.typical} · ${t.n} listings` : "No range", n: a.name, href: `/${stateSlug}/${citySlug}/${a.slug}`, l1: b.full.left, w1: b.full.width, l2: b.typ.left, w2: b.typ.width, cmp: `Add ${a.name} to compare` }; };
  const older = loc?.price && loc.evidence === "range" && loc.price.low != null && loc.price.high != null ? loc.price : null;
  const oBar = older ? bars([{ low: older.low, high: older.high } as never])({ low: older.low, high: older.high, typical_low: null, typical_high: null } as never) : { full: NONE };
  const g = {
    heroBF: hb(sF).full, heroBT: hb(sF).typ, heroRF: hr(rF).full, heroRT: hr(rF).typ,
    flatBF: tb(sF).full, flatBT: tb(sF).typ, flatRF: tr(rF).full, flatRT: tr(rF).typ, houseBF: tb(sH).full, houseRF: tr(rH).full, plotBF: tb(sP).full, plotBT: tb(sP).typ,
    olderF: oBar.full, hereF: nb(sF).full, hereT: nb(sF).typ,
    flatN: inr((sF?.n_listings ?? 0) + (rF?.n_listings ?? 0)), houseN: inr((sH?.n_listings ?? 0) + (rH?.n_listings ?? 0)), plotN: inr(sP?.n_listings ?? 0),
  };
  // completion years of the linked projects: this year back one, ahead three
  const yNow = new Date().getFullYear();
  const yc = new Map((loc?.supply_by_completion_year ?? []).map((y) => [Number(y.key), y.projects]));
  // EVERY declared year, first to last, zero-filled (Bopal 2018-2030): the chart and its total describe the same set. The old window
  // (this year -1 .. +3) drew 5 bars (35 projects) under a footer that said 79; the template fix is all years plus an explicit span.
  const yKeys = [...yc.keys()].filter((y) => Number.isFinite(y)), y0 = yKeys.length ? Math.min(...yKeys) : yNow, y1 = yKeys.length ? Math.max(...yKeys) : yNow;
  const ys = Array.from({ length: y1 - y0 + 1 }, (_, i) => y0 + i), maxY = Math.max(1, ...ys.map((y) => yc.get(y) ?? 0));
  const ch = indexChart(series?.points ?? []);
  const psfC = pick(cards, "sale", "flat", "per_sqft", "carpet"), psfS = pick(cards, "sale", "flat", "per_sqft", "super_built_up");
  const asOfBuy = dmy(sF?.price_as_of ?? null), asOfRent = dmy(rF?.price_as_of ?? null);
  return {
    ...chrome(), ad: ads(name), name, cityName, stateName, stateHref: `/${stateSlug}`, cityHref: `/${stateSlug}/${citySlug}`, slug, citySlug,
    badge: !sF && !rF ? "No price range yet" : (sF ?? rF)?.confidence === "corroborated" ? "Corroborated · 2+ sources" : "Indicative · one source",
    nBoth: `${inr(sF?.n_listings ?? 0)} buy · ${inr(rF?.n_listings ?? 0)} rent`,
    asOf: asOfBuy === asOfRent || !rF ? asOfBuy : `${asOfBuy} buy, ${asOfRent} rent`,
    kBuy: rangeText(sF, "total"), kRent: rangeText(rF, "month").replace(/ – /, "–"), nBuy: inr(sF?.n_listings ?? 0), nRent: inr(rF?.n_listings ?? 0),
    buyLbl: sF?.typical_low != null ? "Typical band" : "Full range, indicative", rentLbl: rF?.typical_low != null ? "Typical band" : "Full range, indicative",
    psf: { carpet: rangeText(psfC, "sqft"), super: rangeText(psfS, "sqft") },
    nProj: loc?.supply.projects.value != null ? inr(loc.supply.projects.value) : "—",
    // verified sibling area pages in THIS city (name -> canonical path): the area map links its neighbour dots only to these
    // sibling pages in THIS city: the full index keeps every page (by slug); map dots use unique names only
    sib: siblingLinks(cityLocs?.localities ?? [], slug, `/${stateSlug}/${citySlug}`),
    linkedReg: loc?.supply.projects.value != null ? { count: loc.supply.projects.value, asOf: loc.supply.projects.as_of } : null, // the unit card names it beside its own count
    // nProj: null = not matched in the export, never a known zero
    cityProj: inr((cityLocs?.localities ?? []).reduce((a, l) => a + (l.supply.projects.value ?? 0), 0)),
    // property types with fewer than five listings: named, never given a range
    few: [["House or villa", sH], ["Plot", sP]].filter(([, c]) => !c).map(([label]) => ({ label })),
    typesNote: [sH && sH.typical_low == null ? "House or villa has under 20 listings: full range only, labelled indicative" : "", "By property type; bedroom-level ranges are not published yet. Buy and rent each on their own scale"].filter(Boolean).join(". "),
    heroTipBuy: (() => { const t = priceTile(sF, "total"); return t ? `Flat, buy · typical ${t.typical} · full range ${t.low} – ${t.high} · ${t.n} listings` : "No flat buy range"; })(),
    heroTipRent: (() => { const t = priceTile(rF, "month"); return t ? `Flat, rent · typical ${t.typical} a month · full range ${t.low} – ${t.high} · ${t.n} listings` : "No flat rent range"; })(),
    hereNum: (() => { const t = priceTile(sF, "total"); return t ? `${t.low} – ${t.high} · typical ${t.typical} · ${t.n} listings` : "No range"; })(),
    g, nb1: others.slice(0, 2).map(nrow), nb2: others.slice(2, 4).map(nrow),
    yrs: ys.map((y, i) => ({ h: `${Math.max(2, ((yc.get(y) ?? 0) / maxY) * 100)}%`, c: y < yNow ? "#23807F" : "#2FC4B5", l: ys.length > 9 && (ys.length - 1 - i) % 2 === 1 ? "" : `'${String(y).slice(2)}`, y: String(y), n: yc.get(y) ?? 0, t: `${y}: ${inr(yc.get(y) ?? 0)} projects` })),
    yrN: inr([...yc.values()].reduce((a, n) => a + n, 0)),
    yrSpan: yKeys.length ? (y0 === y1 ? `${y0}` : `${y0}–${y1}`) : "",
    yrFuture: inr(ys.filter((y) => y >= yNow).reduce((a, y) => a + (yc.get(y) ?? 0), 0)), // this year or later: a planned date, not delivery
    yrTable: ys.map((y) => ({ y: String(y), n: inr(yc.get(y) ?? 0) })),
    rbi: ch ? { ...ch, aria: `Quarterly RBI house price index for ${cityName}${ch.last.provisional ? ", latest provisional" : ""}` } : { area: "M0 110", line: "", prov: "M0 0", range: "not published for this city", aria: "No index series for this city" },
    // the older range keeps its own unit: a per-sq-ft rate is never shown as a total price
    older: older
      ? { title: /sqft/.test(older.unit) ? "Older flat asking rate" : "Older sale-price range", range: /sqft/.test(older.unit) ? `₹${inr(older.low as number)} – ₹${inr(older.high as number)} per sq ft${!older.area_basis || older.area_basis === "unknown" ? " (area measure not stated)" : ""}` : `${rupeeShort(older.low as number)} – ${rupeeShort(older.high as number)}`,
          lead: olderLead(older.as_of ?? loc?.price_as_of ?? null) }
      : { title: "Older sale-price range", range: "No older range", lead: NO_OLDER },
    nbLabel: hasCoords ? "Nearest" : "Other",
    lens0: lens, cmp0, compareSlugs, lensAvail, asOfAny: dmy(latestOf(cards)),
  };
}
export type AreaData = Awaited<ReturnType<typeof areaData>>;
