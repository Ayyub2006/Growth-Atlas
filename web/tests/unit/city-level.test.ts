import { describe, expect, it } from "vitest";
import type { AskingCoverage, AskingRow } from "@/lib/api";
import { commercialBands, compareCities, latestRows, portalGap, portalsBySize, quality, tiles, typeMix, yieldByBhk } from "@/lib/city-level";

const R = (source: string, tx: "Sale" | "Rent", sub: string, bhk: string, n: number, med: number, extra: Partial<AskingRow> = {}): AskingRow =>
  ({ source_platform: source, state: "Delhi", city: "Delhi", transaction_type: tx, property_type: "Residential", sub_type: sub, bedrooms: bhk, as_of: "2026-11-28", n, price_p10: med * 0.5, price_median: med, price_p90: med * 2, drop_id: "t", ...extra });
const C = (source: string, tx: string, total: number, used: number): AskingCoverage => ({ source_platform: source, transaction_type: tx, as_of: "2026-11-28", rows_total: total, rows_used: used, rows_out_of_bounds: total - used, rows_invalid: 0 });

const rows = [
  R("MagicBricks", "Sale", "Apartment", "2", 2657, 11_500_000), R("MagicBricks", "Rent", "Apartment", "2", 2617, 32_000),
  R("SquareYards", "Sale", "Apartment", "2", 395, 14_000_000), R("SquareYards", "Rent", "Apartment", "2", 1903, 34_500),
  R("MagicBricks", "Sale", "Apartment", "3", 12, 27_500_000), R("MagicBricks", "Rent", "Apartment", "3", 2352, 60_000), // 12 sale listings: too few for a yield
  R("MagicBricks", "Sale", "Builder Floor", "all", 900, 1), R("MagicBricks", "Sale", "Apartment", "all", 4000, 1), R("MagicBricks", "Sale", "all", "all", 9000, 1),
];
const cov = [C("MagicBricks", "Sale", 17351, 16533), C("MagicBricks", "Rent", 19192, 18774), C("SquareYards", "Sale", 5000, 4900), C("SquareYards", "Rent", 38196, 37526)];

describe("city-level blocks", () => {
  it("gross yield needs the same source and 20+ listings on both sides", () => {
    const y = yieldByBhk(rows);
    expect(y.map((r) => `${r.source}|${r.bhk}`)).toEqual(["MagicBricks|2", "SquareYards|2"]); // 3 BHK sale has 12 listings
    expect(y[0].yld).toBeCloseTo((32_000 * 12) / 11_500_000 * 100, 6);
  });
  it("the biggest source by usable listings is primary", () => {
    expect(portalsBySize(rows, cov)).toEqual(["SquareYards", "MagicBricks"].sort((a, b) => ({ MagicBricks: 35307, SquareYards: 42426 }[b as "MagicBricks"] - ({ MagicBricks: 35307, SquareYards: 42426 } as Record<string, number>)[a])));
  });
  it("source gap is the second source's median against the first's, only where both have 30+", () => {
    const g = portalGap(rows, "MagicBricks", "SquareYards");
    expect(g.map((x) => `${x.tx}${x.bhk}`)).toEqual(["Sale2", "Rent2"]);
    expect(g[0].pct).toBeCloseTo((14_000_000 / 11_500_000 - 1) * 100, 6);
  });
  it("type mix uses the sub types of the 'all sizes' slices, never the 'all types' row", () => {
    expect(typeMix(rows, "MagicBricks").map((c) => c.label)).toEqual(["Apartment", "Builder Floor"]);
  });
  it("quality reports delivered, used and excluded per source and transaction", () => {
    const q = quality(cov).find((x) => x.source === "MagicBricks" && x.tx === "Sale")!;
    expect([q.total, q.used, q.oob]).toEqual([17351, 16533, 818]);
  });
  it("only a source's newest capture is used", () => {
    const old = R("MagicBricks", "Sale", "Apartment", "2", 99, 1, { as_of: "2026-11-20" });
    expect(latestRows([...rows, old]).some((r) => r.as_of === "2026-11-20")).toBe(false);
  });
  it("commercial bands need 10+ listings and keep sale and rent apart", () => {
    const c = [R("MagicBricks", "Sale", "Office Space", "all", 40, 5e6, { property_type: "Commercial" }), R("MagicBricks", "Rent", "Office Space", "all", 40, 5e4, { property_type: "Commercial" }), R("MagicBricks", "Sale", "Shop", "all", 4, 1, { property_type: "Commercial" })];
    expect(commercialBands(c, "MagicBricks").map((b) => `${b.tx}:${b.label}`)).toEqual(["Sale:Office Space", "Rent:Office Space"]);
  });
  it("city comparison needs four cities with the same source and marks the page's own city", () => {
    const mk = (city: string, v: number) => R("MagicBricks", "Sale", "Apartment", "2", 100, v, { city, state: city });
    expect(compareCities([mk("Delhi", 1), mk("Jaipur", 2), mk("Kolkata", 3)], "Delhi", "Sale")).toBeNull();
    const cmp = compareCities([mk("Delhi", 1), mk("Jaipur", 2), mk("Kolkata", 3), mk("Lucknow", 4)], "Delhi", "Sale")!;
    expect(cmp.rows.map((r) => r.city)).toEqual(["Lucknow", "Kolkata", "Jaipur", "Delhi"]);
    expect(cmp.rows.find((r) => r.self)?.city).toBe("Delhi");
    expect(compareCities([mk("Jaipur", 2), mk("Kolkata", 3), mk("Lucknow", 4), mk("Kanpur", 5)], "Delhi", "Sale")).toBeNull(); // the page's own city is missing
  });
  it("each city is read at its own newest capture, so cities delivered on different days are all compared", () => {
    const mk = (city: string, v: number, day: string) => R("MagicBricks", "Sale", "Apartment", "2", 100, v, { city, state: city, as_of: day });
    const cmp = compareCities([mk("Delhi", 1, "2026-11-28"), mk("Jaipur", 2, "2026-11-27"), mk("Jaipur", 9, "2026-11-20"), mk("Kolkata", 3, "2026-11-28"), mk("Lucknow", 4, "2026-11-27")], "Delhi", "Sale")!;
    expect(cmp.rows.map((r) => `${r.city}:${r.value}`)).toEqual(["Lucknow:4", "Kolkata:3", "Jaipur:2", "Delhi:1"]); // Jaipur's older 9 is ignored
  });
  it("headline tiles show only what exists", () => {
    const t = tiles(rows, cov, (v) => String(v));
    expect(t.map((x) => x.key)).toEqual(["listings", "buy", "rent", "yield"]);
    expect(tiles([], [], String)).toEqual([]);
  });
});

import { bedroomLadder, compareYield, indexPeak, listingBalance, otherStock, portalGapByType, spreadBySize, supplyMixByPortal, typeEconomics } from "@/lib/city-level";

const X = (source: string, tx: "Sale" | "Rent", ptype: string, sub: string, bhk: string, n: number, med: number, p10 = med / 2, p90 = med * 2, city = "Delhi"): AskingRow =>
  ({ source_platform: source, state: "Delhi", city, transaction_type: tx, property_type: ptype, sub_type: sub, bedrooms: bhk, as_of: "2026-11-28", n, price_p10: p10, price_median: med, price_p90: p90, drop_id: "d" }) as unknown as AskingRow;

const more = [
  X("B", "Sale", "Residential", "Apartment", "1", 90, 4_800_000), X("B", "Sale", "Residential", "Apartment", "2", 395, 14_000_000, 5_000_000, 27_000_000), X("B", "Sale", "Residential", "Apartment", "3", 1026, 25_000_000), X("B", "Sale", "Residential", "Apartment", "4", 10, 35_000_000),
  X("B", "Sale", "Residential", "Builder Floor", "2", 4880, 5_200_000), X("B", "Rent", "Residential", "Builder Floor", "2", 8291, 28_000), X("B", "Rent", "Residential", "Apartment", "2", 1903, 34_500),
  X("B", "Sale", "Residential", "Villa", "2", 5, 6_000_000), X("B", "Rent", "Residential", "Villa", "2", 59, 80_000),
  X("B", "Sale", "Residential", "Apartment", "all", 3956, 1), X("B", "Sale", "Residential", "Builder Floor", "all", 32438, 1), X("B", "Sale", "Residential", "Villa", "all", 3, 1),
  X("B", "Sale", "Residential", "all", "all", 40576, 1), X("B", "Rent", "Residential", "all", "all", 66159, 1),
  X("B", "Rent", "Residential", "PG / Hostel", "all", 53, 15_000), X("B", "Sale", "Residential", "Penthouse", "all", 16, 127_500_000), X("B", "Rent", "Plot", "Plot / Land", "all", 8, 900_000), X("B", "Sale", "Plot", "Plot / Land", "all", 520, 5_995_000),
];

describe("Delhi page blocks (Template 2, 2026-12-01)", () => {
  it("supply mix per portal: residential for-sale listings by type, types under 5 listings dropped", () => {
    const s = supplyMixByPortal(more);
    expect(s).toHaveLength(1);
    expect(s[0].items.map((i) => i.label)).toEqual(["Builder Floor", "Apartment", "Penthouse"]); // Villa has 3 listings
    expect(s[0].total).toBe(32438 + 3956 + 16);
  });
  it("type economics: 2 BHK median by type, yield and years of rent only where both sides have 20+ listings", () => {
    const t = typeEconomics(more, "2");
    const floor = t.find((x) => x.sub === "Builder Floor")!, apt = t.find((x) => x.sub === "Apartment")!;
    expect(floor.yld).toBeCloseTo((28_000 * 12) / 5_200_000 * 100, 6);
    expect(floor.years).toBeCloseTo(5_200_000 / (28_000 * 12), 6);
    expect(apt.yld).toBeCloseTo((34_500 * 12) / 14_000_000 * 100, 6);
    expect(t.find((x) => x.sub === "Villa")).toBeUndefined(); // 5 sale listings
    expect(typeEconomics([X("B", "Sale", "Residential", "Villa", "2", 238, 6_000_000), X("B", "Rent", "Residential", "Villa", "2", 59, 80_000)], "2")[0].yld).toBeUndefined(); // villa rent stock differs
  });
  it("bedroom ladder: apartment sale medians 20+ listings with the multiple over the previous size", () => {
    const l = bedroomLadder(more, "B");
    expect(l.map((x) => x.bhk)).toEqual(["1", "2", "3"]); // 4 BHK has 10 listings
    expect(l[0].step).toBeNull();
    expect(l[2].step).toBeCloseTo(25_000_000 / 14_000_000, 6);
  });
  it("spread is p90 over p10 of apartment asking prices, 20+ listings", () => {
    expect(spreadBySize(more).find((x) => x.bhk === "2")!.ratio).toBeCloseTo(27_000_000 / 5_000_000, 6);
    expect(spreadBySize(more).find((x) => x.bhk === "4")).toBeUndefined();
  });
  it("listing balance is rent listings per sale listing, residential, per source", () => {
    const b = listingBalance(more);
    expect(b[0]).toMatchObject({ source: "B", sale: 40576, rent: 66159 });
    expect(b[0].ratio).toBeCloseTo(66159 / 40576, 6);
  });
  it("other stock lists PG, plots and penthouses with 10+ listings and the source", () => {
    const o = otherStock(more);
    expect(o.map((x) => `${x.label}|${x.tx}`).sort()).toEqual(["PG / hostel|Rent", "Penthouse|Sale", "Plot / land|Sale"]);
  });
  it("source gap by type compares 2 BHK sale medians where both sources have 30+ listings", () => {
    const g = portalGapByType([...more, X("A", "Sale", "Residential", "Builder Floor", "2", 244, 5_400_000), X("A", "Sale", "Residential", "Apartment", "2", 2657, 11_500_000)], "A", "B");
    expect(g.map((x) => x.sub).sort()).toEqual(["Apartment", "Builder Floor"]);
    expect(g.find((x) => x.sub === "Apartment")!.pct).toBeCloseTo((14_000_000 / 11_500_000 - 1) * 100, 6);
  });
  it("compare yield ranks cities on one source, newest capture, 30+ listings both sides, needs 4 cities and the page's own", () => {
    const cities = ["Delhi", "Jaipur", "Kolkata", "Hyderabad"];
    const all = cities.flatMap((c, i) => [X("A", "Sale", "Residential", "Apartment", "2", 50, 10_000_000 + i * 1e6, undefined, undefined, c), X("A", "Rent", "Residential", "Apartment", "2", 50, 30_000, undefined, undefined, c)]);
    const y = compareYield(all, "Delhi")!;
    expect(y.rows).toHaveLength(4);
    expect(y.rows[0].city).toBe("Delhi"); // same rent, cheapest price = highest yield (3.6%)
  });
  it("index peak: highest value, its period and how far the latest sits below it", () => {
    const p = indexPeak([{ period: "a", value: 100 }, { period: "b", value: 103.4 }, { period: "c", value: 96.2 }] as never);
    expect(p).toMatchObject({ period: "b", peak: 103.4 });
    expect(p!.fromPeakPct).toBeCloseTo((96.2 / 103.4 - 1) * 100, 6);
    expect(indexPeak([] as never)).toBeNull();
  });
});
