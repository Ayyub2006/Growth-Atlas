import { describe, expect, it } from "vitest";
import { developmentWindows, indexChange, rentToPrice, rangeRows, type Card } from "@/lib/boards/area-brief";

const card = (o: Partial<Card>): Card => ({ listing_type: "sale", segment: "residential", ptype: "flat", area_basis: "unknown", price_unit: "total", low: 1, high: 10, typical_low: 2, typical_high: 8, n_listings: 5, price_as_of: "2026-11-26", ...o });

describe("developmentWindows", () => {
  const starts = [{ key: 2014, projects: 3 }, { key: 2018, projects: 4 }, { key: 2024, projects: 2 }, { key: 2026, projects: 1 }];
  const done = [{ key: 2019, projects: 2 }, { key: 2025, projects: 3 }, { key: 2028, projects: 5 }];
  it("counts declared starts inside each calendar window and the stock N years earlier", () => {
    const w = developmentWindows(starts, done, 2026);
    expect(w.map((x) => x.years)).toEqual([1, 3, 5, 10]);
    expect(w[0]).toMatchObject({ started: 1, stockThen: 9, stockNow: 10 }); // 2026 only; stock to 2025 = 9
    expect(w[1].started).toBe(3); // 2024-2026
    expect(w[3].started).toBe(7); // 2017-2026: 2018 + 2024 + 2026
    expect(w[3].stockThen).toBe(3); // up to 2016: only 2014
  });
  it("counts declared completions up to now, never future years", () => {
    const w = developmentWindows(starts, done, 2026);
    expect(w[1].declaredDone).toBe(3); // 2024-2026 window: 2025 only (3); 2028 is future
    expect(w[3].declaredDone).toBe(5); // 2017-2026: 2019 (2) + 2025 (3)
  });
});

describe("indexChange", () => {
  const pts = Array.from({ length: 12 }, (_, i) => ({ value: 100 + i * 5, period: `Q${(i % 4) + 1}.${2023 + Math.floor(i / 4)}-${String(24 + Math.floor(i / 4))}`, provisional: false, yoy_pct: null, unit: "i", measure: "rbi_hpi" as const, base: "b", as_of: null }));
  it("changes over N years use 4N quarters back, and say 'series begins' when too short", () => {
    expect(indexChange(pts, 1)).toMatchObject({ pct: ((155 - 135) / 135) * 100 });
    expect(indexChange(pts, 5)).toMatchObject({ pct: null, note: expect.stringContaining("series begins") });
  });
});

describe("rentToPrice", () => {
  it("is annual typical rent over typical buy price, from the band midpoints, and null without both", () => {
    expect(rentToPrice(card({ typical_low: 20000, typical_high: 60000, price_unit: "per_month", listing_type: "rent" }), card({ typical_low: 5_000_000, typical_high: 15_000_000 }))).toBeCloseTo(0.048, 3);
    expect(rentToPrice(null, card({}))).toBeNull();
  });
});

describe("rangeRows", () => {
  it("keeps a row only when it has a range, and carries listings and typical band", () => {
    const rows = rangeRows([card({}), card({ ptype: "house", low: null, high: null })], "sale", "residential", ["flat", "house"], "total");
    expect(rows.map((r) => r.label)).toEqual(["Flat"]);
    expect(rows[0]).toMatchObject({ n: 5, low: 1, high: 10, tl: 2, th: 8 });
  });
});

import { rankGrowth } from "@/lib/boards/area-brief";
describe("rankGrowth", () => {
  const row = (slug: string, s: number, b: number) => ({ slug, started: { "1": s, "3": s, "5": s }, before: { "1": b, "3": b, "5": b } });
  it("ranks by started / before, drops bases under the minimum (counting them), and ignores areas with no new start", () => {
    const { ranked, thin } = rankGrowth([row("a", 10, 20), row("b", 3, 5), row("c", 2, 2), row("d", 0, 50), row("e", 9, 6)], "3", 5, 12);
    expect(ranked.map((r) => [r.slug, Math.round(r.pct)])).toEqual([["e", 150], ["a", 50], ["b", 60]].sort((x, y) => (y[1] as number) - (x[1] as number)));
    expect(thin).toBe(1); // c has a new start but a base of 2
  });
  it("caps the list", () => {
    const many = Array.from({ length: 30 }, (_, i) => row(`x${i}`, i + 1, 10));
    expect(rankGrowth(many, "3", 5, 12).ranked).toHaveLength(12);
  });
});
