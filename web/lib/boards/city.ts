/** Live values for the City board (Ahmedabad is the reference). Ranges, counts and dates from the API only. */
import { getCityLocalities, getCityMarket, getDistricts, getIndexSeries, getStateStats, type MarketCard } from "@/lib/api";
import { dmy, inr, slugify } from "@/lib/format";
import { ads, chrome, indexChart } from "./common";
import { bars, latestOf, pick, rangeText } from "./market";
import { priceTile } from "./tiles";

// The board's schematic area grid (row,col -> code, name); column 7 is the river.
const NM: Record<string, string> = { "1,4": "CHK,Chandkheda", "1,5": "MOT,Motera", "1,9": "NRD,Naroda", "2,2": "BHD,Bhadaj", "2,3": "GOT,Gota", "2,4": "CLD,Chandlodia", "2,5": "RNP,Ranip", "2,6": "SBM,Sabarmati", "2,8": "SHB,Shahibaug", "3,1": "SLJ,Shilaj", "3,2": "SCC,Science City", "3,3": "SOL,Sola", "3,4": "GHT,Ghatlodia", "3,5": "NRP,Naranpura", "3,6": "USM,Usmanpura", "3,8": "ASW,Asarwa", "3,9": "BPN,Bapunagar", "3,10": "NKL,Nikol", "4,2": "THL,Thaltej", "4,3": "BDK,Bodakdev", "4,4": "MEM,Memnagar", "4,5": "NVP,Navrangpura", "4,6": "ELB,Ellisbridge", "4,9": "ODH,Odhav", "4,10": "VTL,Vastral", "5,1": "GHM,Ghuma", "5,2": "AMB,Ambli", "5,3": "VSP,Vastrapur", "5,4": "SAT,Satellite", "5,5": "ABW,Ambawadi", "5,6": "PLD,Paldi", "5,8": "MNG,Maninagar", "5,9": "AMR,Amraiwadi", "6,1": "BPL,Bopal", "6,2": "SBP,South Bopal", "6,3": "PRN,Prahlad Nagar", "6,4": "JDP,Jodhpur", "6,5": "VJP,Vejalpur", "6,6": "VSN,Vasna", "6,8": "ISP,Isanpur", "6,9": "VTV,Vatva", "7,1": "SHL,Shela", "7,3": "MKB,Makarba", "7,4": "SRK,Sarkhej", "7,5": "JHP,Juhapura", "7,8": "NRL,Narol" };
const LV = [["transparent", "#B5C2D0", "1.5px dashed #5B7389"], ["#3A2F17", "#FFFFFF", "0"], ["#6B531C", "#FFFFFF", "0"], ["#A87F22", "#0A1424", "0"], ["#E0AC33", "#0A1424", "0"], ["#FFD77A", "#0A1424", "0"]];
const norm = (s: string) => s.toLowerCase().replace(/[^a-z]/g, "");
const code3 = (n: string) => n.replace(/[^A-Za-z ]/g, "").split(/\s+/).map((w) => w[0]).join("").toUpperCase().padEnd(3, n.replace(/[^A-Za-z]/g, "").toUpperCase().slice(1, 3)).slice(0, 3);

export const WHOLE_CITY_BADGE = "No area range yet";

/** Only Ahmedabad has a reviewed schematic (NM, river in column 7). Any other city gets a plain alphabetical grid,
 *  filled row by row with no gap, so it can never be read as geography. Returns name -> "row,col". */
export function tileSlots(citySlug: string, names: string[]): Map<string, string> {
  const out = new Map<string, string>();
  if (citySlug !== "ahmedabad") {
    [...names].sort((a, b) => a.localeCompare(b)).forEach((n, i) => out.set(n, `${Math.floor(i / 11) + 1},${(i % 11) + 1}`));
    return out;
  }
  const named = new Map(Object.entries(NM).map(([pos, v]) => [norm(v.split(",")[1]), pos]));
  const used = new Set<string>();
  const unplaced: string[] = [];
  for (const n of names) { const pos = named.get(norm(n)); if (pos && !used.has(pos)) { used.add(pos); out.set(n, pos); } else unplaced.push(n); }
  const free: string[] = [];
  for (let r = 1; r <= 8; r++) for (let c = 1; c <= 11; c++) if (c !== 7 && !(r === 8 && c === 11) && !NM[`${r},${c}`]) free.push(`${r},${c}`);
  const spare = [...free, ...Object.keys(NM).filter((p) => !used.has(p))];
  for (const n of unplaced) out.set(n, spare.shift() ?? "8,10");
  return out;
}

export const mapCaption = (citySlug: string) =>
  citySlug === "ahmedabad" ? "schematic layout, west and east of the river" : "areas in alphabetical order; the grid is alphabetical, not a map";

/** The numbers of one range, written out: low, typical, high and the listing count (used under bars and in hover tips). */
const tipOf = (c: MarketCard | null | undefined, unit: "total" | "month") => { const t = priceTile(c ?? null, unit); return t ? `Low ${t.low} · typical ${t.typical} · high ${t.high} · ${inr(t.n)} listings` : "No range yet"; };

export async function cityData(stateSlug: string, stateName: string, citySlug: string) {
  const [mkt, locs, districts, stats, series, gift] = await Promise.all([
    getCityMarket(citySlug), getCityLocalities(citySlug), getDistricts(stateSlug), getStateStats(stateSlug), getIndexSeries("rbi_hpi", "city", citySlug.replace(/-/g, " ")),
    citySlug === "gift-city" ? Promise.resolve(null) : getCityLocalities("gift-city"),
  ]);
  const name = mkt?.name ?? locs?.city ?? citySlug;
  const cards = mkt?.cards ?? [];
  const areas = mkt?.areas ?? [];
  const localities = locs?.localities ?? [];
  const href = (slug: string) => `/${stateSlug}/${citySlug}/${slug}`;

  // selected area: Bopal when it has a range (the reference), else the area with the most flat sale listings
  const byN = [...areas].filter((a) => a.sale).sort((a, b) => (b.sale?.n_listings ?? 0) - (a.sale?.n_listings ?? 0));
  const sel = areas.find((a) => a.slug === "bopal" && a.sale) ?? byN[0] ?? null;
  const selSale = sel ? sel.sale : pick(cards, "sale", "flat", "total"), selRent = sel ? sel.rent : pick(cards, "rent", "flat", "per_month");
  const sb = bars([selSale]), rb = bars([selRent]);

  // tiles: every published area on the board's grid; shade = rank by flat sale listings, unshaded = no market range
  const rank = new Map(byN.map((a, i) => [a.slug, i]));
  const slots = tileSlots(citySlug, localities.map((l) => l.name));
  const schematic = citySlug === "ahmedabad";
  const tiles = localities.map((l) => {
    const at = slots.get(l.name) ?? "8,10";
    const k = rank.get(l.slug);
    const lv = k == null ? 0 : 5 - Math.min(4, Math.floor((k / Math.max(1, byN.length)) * 5));
    const [bg, fg, bd] = LV[lv];
    const a = areas.find((x) => x.slug === l.slug);
    return { ga: at.replace(",", "/"), code: (schematic && NM[at]?.split(",")[1] && norm(NM[at].split(",")[1]) === norm(l.name)) ? NM[at].split(",")[0] : code3(l.name), name: a?.sale ? `${l.name}: ${inr(a.sale.n_listings ?? 0)} flat sale listings` : `${l.name}: no market range yet`,
      bg, fg, bd, ol: sel && l.slug === sel.slug ? "3px solid #5EDCCB" : "none", href: href(l.slug) };
  });

  // prices by property type (city level), each measure on its own axis
  const sF = pick(cards, "sale", "flat", "total"), sH = pick(cards, "sale", "house", "total"), sP = pick(cards, "sale", "plot", "total");
  const rF = pick(cards, "rent", "flat", "per_month"), rH = pick(cards, "rent", "house", "per_month");
  const sBar = bars([sF, sH, sP]), rBar = bars([rF, rH]);
  const off = pick(cards, "sale", "office", "total", undefined, "commercial"), shop = pick(cards, "sale", "shop", "total", undefined, "commercial");
  const cBar = bars([off, shop]);
  const n = (...cs: (MarketCard | null)[]) => inr(cs.reduce((a, c) => a + (c?.n_listings ?? 0), 0));
  const g = {
    selBF: sb(selSale).full, selBT: sb(selSale).typ, selRF: rb(selRent).full, selRT: rb(selRent).typ,
    flatBF: sBar(sF).full, flatBT: sBar(sF).typ, flatRF: rBar(rF).full, flatRT: rBar(rF).typ, flatN: n(sF, rF),
    houseBF: sBar(sH).full, houseBT: sBar(sH).typ, houseRF: rBar(rH).full, houseRT: rBar(rH).typ, houseN: n(sH, rH),
    plotBF: sBar(sP).full, plotBT: sBar(sP).typ, plotN: n(sP),
    offF: cBar(off).full, offT: cBar(off).typ, shopF: cBar(shop).full, shopT: cBar(shop).typ,
  };
  const psfC = pick(cards, "sale", "flat", "per_sqft", "carpet"), psfS = pick(cards, "sale", "flat", "per_sqft", "super_built_up");

  // ranked areas: most flat sale listings, one shared axis
  const top = byN.slice(0, 8);
  const rk = bars(top.map((a) => a.sale));
  const rankRows = top.map((a, i) => { const b = rk(a.sale); const t = priceTile(a.sale, "total"); return { num: t ? `${t.low} – ${t.high} · typical ${t.typical} · ${inr(t.n)} listings` : "No range", i: i + 1, n: a.name, href: href(a.slug), l1: b.full.left, w1: b.full.width, l2: b.typ.left, w2: b.typ.width, v: inr(a.sale?.n_listings ?? 0) }; });

  const ch = indexChart(series?.points ?? []);
  const dist = (districts?.districts ?? []).find((d) => slugify(d.district) === citySlug);
  const usable = (stats?.city_totals ?? []).find((c) => slugify(c.city) === citySlug)?.usable;
  const giftZones = gift?.localities.length ?? 0, giftProj = (gift?.localities ?? []).reduce((a, l) => a + (l.supply.projects.value ?? 0), 0);
  const asOf = dmy(latestOf([...cards, ...areas.map((a) => a.sale)]));
  return {
    ...chrome(), ad: ads(name), name, stateName, stateHref: `/${stateSlug}`,
    usableN: usable ?? null,
    kUsable: usable != null ? inr(usable) : "—", // areas exist but none has a range yet (Surat district market): lead with the city's own flat range, never a "0" KPI
    ...((mkt?.area_ranges?.ranges ?? 0) === 0 && localities.length > 0 && sF
      ? { kAreaRanges: rangeText(sF, "total"), kAreasRanged: "0", kAreaRangesLabel: "flat asking range, whole city (no area range yet)" }
      : { kAreaRanges: inr(mkt?.area_ranges?.ranges ?? 0), kAreasRanged: inr(mkt?.area_ranges?.areas ?? 0), kAreaRangesLabel: `area ranges, ${inr(mkt?.area_ranges?.areas ?? 0)} areas` }),
    kProj: dist?.projects_total != null ? inr(dist.projects_total) : "—", kAreas: inr(localities.length), kNoRange: inr(Math.max(0, localities.length - (mkt?.area_ranges?.areas ?? 0))),
    kLegacy: inr(localities.filter((l) => l.evidence === "range").length), kLinked: inr(localities.reduce((a, l) => a + (l.supply.projects.value ?? 0), 0)),
    asOf, tiles,
    sel: sel
      ? { name: sel.name, href: href(sel.slug), open: `Open ${sel.name} →`, badge: sel.sale?.confidence === "corroborated" ? "Corroborated" : "Indicative", n: `${inr(sel.sale?.n_listings ?? 0)} buy · ${inr(sel.rent?.n_listings ?? 0)} rent`, buy: rangeText(sel.sale, "total"), rent: rangeText(sel.rent, "month"), buyNum: tipOf(sel.sale, "total"), rentNum: tipOf(sel.rent, "month") }
      : { name, href: "#prices", open: "See every price range ↓", badge: WHOLE_CITY_BADGE, n: `${inr(sF?.n_listings ?? 0)} buy · ${inr(rF?.n_listings ?? 0)} rent`, buy: rangeText(sF, "total"), rent: rangeText(rF, "month"), buyNum: tipOf(sF, "total"), rentNum: tipOf(rF, "month") },
    typeRows: [
      { label: "Flat", buy: priceTile(sF, "total"), rent: priceTile(rF, "month") },
      { label: "House or villa", buy: priceTile(sH, "total"), rent: priceTile(rH, "month") },
      { label: "Plot", buy: priceTile(sP, "total"), rent: null, rentNote: "No rent evidence" },
    ],
    // no asking-price evidence at all (city or area): the empty price/trend/ranking sections and ad slots are hidden
    // (app/boards-mobile.css .tpl-no-prices) so the register evidence leads (Third Eye, GIFT City 2026-11-27)
    noPrices: ![sF, rF, sH, rH, sP].some(Boolean) && (mkt?.area_ranges?.ranges ?? 0) === 0,
    cityOnly: localities.length === 0, // no reviewed areas: price-first variant (app/boards-mobile.css .tpl-city-only)
    selEyebrow: sel ? "Selected area" : "Whole city · flats",
    eyebrow: localities.length ? "City · area-level detail" : "City · city-level ranges",
    mapTitle: localities.length ? "Tap an area to open it" : "Area-level detail is not published here yet",
    mapDesc: localities.length ? "One square per area. Brighter means more listings behind its ranges." : `${name} has city-wide ranges only: there is no reviewed list of its areas yet, so no area squares are drawn.`,
    mapSrc: localities.length ? `${inr(localities.length)} areas, ${inr(mkt?.area_ranges?.areas ?? 0)} with market ranges · ${asOf} · ${mapCaption(citySlug)}; shade = flat listings behind the area's ranges` : `City-level ranges only · ${asOf}`,
    river: citySlug === "ahmedabad" && localities.length > 0,
    showGift: ["ahmedabad", "gandhinagar"].includes(citySlug),
    rankTitle: byN.length ? "Areas with the most listings · flat, buy" : "No area ranges yet · city-level only",
    g, psf: { carpet: rangeText(psfC, "sqft"), super: rangeText(psfS, "sqft") }, offShopN: `${n(off, shop)} listings · ${asOf}`,
    rbi: ch ? { ...ch, aria: `Quarterly RBI house price index for ${name}, ${ch.n} points${ch.last.provisional ? ", latest provisional" : ""}`, note: `An index of direction, not rupees per square foot. Base ${ch.last.base}; latest ${ch.latest}, ${ch.last.period}.` }
      : { area: "M0 110", line: "", prov: "M0 0", x0: "", x1: "", x2: "", aria: "No index series for this city", note: "No RBI index series is published for this city." },
    rank1: rankRows.slice(0, 4), rank2: rankRows.slice(4),
    gift: { href: `/${stateSlug}/gift-city`, line: `${giftZones} zones · ${inr(giftProj)} linked registered projects · no price range yet` },
  };
}
