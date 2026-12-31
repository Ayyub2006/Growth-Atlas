import { describe, expect, it } from "vitest";
import { histories, ladder, movers, periodKey, rents } from "@/lib/market-rates";
import type { MarketRate } from "@/lib/api";

const r = (o: Partial<MarketRate>): MarketRate => ({ locality: "", kind: "locality_rate", segment: "Multistorey Apartment", period: "", name: "", low: null, avg: null, high: null, change_pct: null, n: null, feeds: 1, unit: "Rs/sq ft", ...o });

describe("market rates", () => {
  it("orders period labels of both styles", () => {
    expect(periodKey("Jul-Sep 2025")).toBeLessThan(periodKey("Oct-Dec 2025"));
    expect(periodKey("Sep 2026")).toBeGreaterThan(periodKey("Jun 2026"));
    expect(periodKey("Apr-Jun'26")).toBe(periodKey("Apr-Jun 2026"));
    expect(Number.isNaN(periodKey("n/a"))).toBe(true);
  });
  it("ladder ranks by average and needs the whole range", () => {
    const l = ladder([r({ locality: "A", avg: 5, low: 4, high: 6 }), r({ locality: "B", avg: 9, low: 8, high: 10 }), r({ locality: "C", avg: 99 })]);
    expect(l.map((x) => x.locality)).toEqual(["B", "A"]);
  });
  it("movers split rises and falls", () => {
    const m = movers([r({ locality: "A", change_pct: 9 }), r({ locality: "B", change_pct: -4 }), r({ locality: "C", change_pct: 0 })]);
    expect([m.up.map((x) => x.locality), m.down.map((x) => x.locality)]).toEqual([["A"], ["B"]]);
  });
  it("histories need two periods and run oldest first", () => {
    const s = (p: string, v: number) => r({ kind: "locality_series", locality: "Z", period: p, avg: v });
    const h = histories([s("Oct-Dec'25", 2), s("Jul-Sep'25", 1), r({ kind: "locality_series", locality: "Solo", period: "Jul-Sep'25", avg: 1 })]);
    expect(h).toHaveLength(1);
    expect(h[0].pts.map((p) => p.v)).toEqual([1, 2]);
  });
  it("rents follow home size", () => {
    const x = (s: string, v: number) => r({ kind: "rent_unit", segment: s, avg: v });
    expect(rents([x("3 Bhk", 3), x("Studio", 0.5), x("1 Bhk", 1)]).map((q) => q.segment)).toEqual(["Studio", "1 Bhk", "3 Bhk"]);
  });
});
