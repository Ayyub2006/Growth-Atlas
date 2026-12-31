import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import type { AskingRow, IndexNumber } from "@/lib/api";
import { chooseSource, cityBands, cityDepth, cityYields, coverage, direction, indexChange, median, pKey, priceAxis, stateRows, totalRecords } from "@/lib/state-market";
import { rupeeShort } from "@/lib/format";

const R = (source: string, city: string, tx: "Sale" | "Rent", sub: string, bhk: string, n: number, med: number, extra: Partial<AskingRow> = {}): AskingRow =>
  ({ source_platform: source, state: "Maharashtra", city, transaction_type: tx, property_type: "Residential", sub_type: sub, bedrooms: bhk, as_of: "2026-11-28", n, price_p10: med * 0.5, price_median: med, price_p90: med * 2, drop_id: "d", ...extra });
const I = (period: string, yoy: number | null, measure: "rbi_hpi" | "nhb_residex" = "rbi_hpi", provisional = false): IndexNumber =>
  ({ value: 100, unit: "index", measure, base: "x", period, as_of: null, provisional, yoy_pct: yoy });

const rows = [
  R("MagicBricks", "Mumbai", "Sale", "Apartment", "all", 5000, 22_000_000), R("MagicBricks", "Pune", "Sale", "Apartment", "all", 3000, 9_000_000), R("MagicBricks", "Nagpur", "Sale", "Apartment", "all", 12, 5_000_000),
  R("SquareYards", "Mumbai", "Sale", "Apartment", "all", 400, 25_000_000),
  R("MagicBricks", "Mumbai", "Sale", "Apartment", "2", 2000, 20_000_000), R("MagicBricks", "Mumbai", "Rent", "Apartment", "2", 900, 70_000),
  R("MagicBricks", "Pune", "Sale", "Apartment", "2", 800, 8_000_000), R("MagicBricks", "Pune", "Rent", "Apartment", "2", 15, 30_000), // 15 rent listings: no yield
  R("MagicBricks", "Mumbai", "Sale", "all", "all", 6000, 1), R("MagicBricks", "Mumbai", "Rent", "all", "all", 3000, 1), R("MagicBricks", "Pune", "Sale", "all", "all", 3500, 1),
  { ...R("MagicBricks", "Goa-City", "Sale", "Apartment", "all", 900, 7_000_000), state: "Goa" },
];

describe("state market reductions", () => {
  it("keeps only this state's rows and each city's newest capture per source", () => {
    const old = R("MagicBricks", "Pune", "Sale", "Apartment", "all", 1, 1, { as_of: "2026-11-01" });
    const out = stateRows([...rows, old], "Maharashtra");
    expect(out.some((r) => r.state === "Goa")).toBe(false);
    expect(out.some((r) => r.as_of === "2026-11-01")).toBe(false);
  });
  it("picks the one source with the most usable cities (ties: records), never blending", () => {
    expect(chooseSource(stateRows(rows, "Maharashtra"))).toBe("MagicBricks");
    expect(chooseSource([])).toBeNull();
  });
  it("bands need 20+ listings, are sorted dearest first, and bracket their median", () => {
    const b = cityBands(stateRows(rows, "Maharashtra"), "MagicBricks");
    expect(b.map((x) => x.city)).toEqual(["Mumbai", "Pune"]); // Nagpur has 12 listings
    expect(b[0]).toMatchObject({ lo: 11_000_000, mid: 22_000_000, hi: 44_000_000 });
    const bad = [R("A", "X", "Sale", "Apartment", "all", 50, 10, { price_p10: 20, price_p90: 30 })];
    expect(cityBands(bad, "A")).toEqual([]); // p10 above the median: a data fault, not drawn
  });
  it("depth sums residential records across sources and ignores slices that are not all-types/all-sizes", () => {
    const d = cityDepth(stateRows(rows, "Maharashtra"));
    expect(d).toEqual([{ city: "Mumbai", n: 9000 }, { city: "Pune", n: 3500 }]);
    expect(totalRecords(d)).toBe(12500);
    expect(cityDepth([])).toEqual([]);
  });
  it("yield needs 20+ listings on both sides, same source", () => {
    const y = cityYields(stateRows(rows, "Maharashtra"), "MagicBricks");
    expect(y.map((x) => x.city)).toEqual(["Mumbai"]); // Pune rent has 15
    expect(y[0].yld).toBeCloseTo((70_000 * 12) / 20_000_000 * 100, 6);
  });
  it("median handles empty, odd and even lists", () => {
    expect(median([])).toBeNull();
    expect(median([3, 1, 2])).toBe(2);
    expect(median([4, 1, 2, 3])).toBe(2.5);
  });
  it("index change is the median of the cities' latest yoy, null when none state one", () => {
    const c = [{ city: "A", indices: [I("Q1.2026-27", 4)] }, { city: "B", indices: [I("Q2.2026-27", 8)] }, { city: "C", indices: [I("Q1.2026-27", null)] }];
    expect(indexChange(c, "rbi_hpi")).toMatchObject({ median: 6, cities: 2, period: "Q2.2026-27" });
    expect(indexChange(c, "nhb_residex")).toBeNull();
  });
  it("period keys sort quarters and month-years chronologically", () => {
    expect(pKey("Q4.2025-26")).toBeLessThan(pKey("Q1.2026-27"));
    expect(pKey("Sep-2024")).toBeLessThan(pKey("Mar-2025"));
  });
  it("direction uses RBI when two cities have 3+ points, falls back to NHB, never mixes them, else null", () => {
    const rbi = (ys: number[]) => ys.map((y, i) => I(`Q${i + 1}.2025-26`, y));
    const nhb = (ys: number[]) => ys.map((y, i) => I(`Q${i + 1}.2025-26`, y, "nhb_residex"));
    const both = direction([{ city: "A", rbi: rbi([1, 2, 3]), nhb: [] }, { city: "B", rbi: rbi([2, 3, 4]), nhb: nhb([9, 9, 9]) }], (p) => p.period);
    expect(both?.measure).toBe("rbi_hpi");
    expect(both?.xs).toEqual(["Q1.2025-26", "Q2.2025-26", "Q3.2025-26"]);
    const fall = direction([{ city: "A", rbi: rbi([1, 2]), nhb: nhb([1, 2, 3]) }, { city: "B", rbi: [], nhb: nhb([2, 3, 4]) }], (p) => p.period);
    expect(fall?.measure).toBe("nhb_residex");
    expect(direction([{ city: "A", rbi: rbi([1, 2, 3]), nhb: [] }], (p) => p.period)).toBeNull(); // one city is not a comparison
    expect(direction([], (p) => p.period)).toBeNull();
  });
  it("price axis ends at a tick at or above the max and prints lakh/crore labels", () => {
    const a = priceAxis(44_000_000);
    expect(a.max).toBeGreaterThanOrEqual(44_000_000);
    expect(a.ticks.map((t) => t.text)).toContain(rupeeShort(a.max));
    expect(priceAxis(0).ticks).toEqual([]);
  });
  it("coverage counts index cities without listing data", () => {
    const c = coverage(stateRows(rows, "Maharashtra"), ["Mumbai", "Pune", "Nagpur", "Nashik", "Thane"]);
    expect(c.withData).toEqual(["Mumbai", "Nagpur", "Pune"]);
    expect(c.withoutCount).toBe(2);
  });
  it("the component never names a listing site", () => {
    const src = readFileSync("components/atlas/StateMarketReport.tsx", "utf8") + readFileSync("lib/state-market.ts", "utf8");
    expect(src).not.toMatch(/MagicBricks|Square ?Yards|99acres|Housing\.com|Houssed|IndiaProperty/i);
    expect(src).toMatch(/portalLabel\(source\)/);
  });
});
