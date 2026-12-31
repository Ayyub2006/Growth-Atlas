import { describe, expect, it } from "vitest";
import { disagreement, rankYoy, sparkPath, twoCityLines } from "@/lib/boards/india-cards";

const pt = (period: string, as_of: string, value: number, yoy_pct: number | null) => ({ period, as_of, value, yoy_pct });

describe("India index cards", () => {
  it("ranks cities by their own latest year-on-year change, skipping cities without one", () => {
    const r = rankYoy([{ city: "A", yoy_pct: 2 }, { city: "B", yoy_pct: -1.5 }, { city: "C", yoy_pct: null }, { city: "D", yoy_pct: 7.3 }]);
    expect(r.map((x) => x.city)).toEqual(["D", "A", "B"]);
    expect(r[2].yoy).toBe(-1.5);
  });
  it("sparklines scale each city to its own range (shape, not level)", () => {
    const d = sparkPath([100, 110, 105, 120], 60, 20);
    expect(d.startsWith("M0.0 20.0")).toBe(true); // lowest value at the bottom
    expect(d).toContain("60.0 0.0"); // highest at the top right
  });
  it("disagreement compares RBI and NHB at the SAME quarter end only", () => {
    const rbi = { Ahmedabad: [pt("Q4.2024-25", "2025-03-31", 120, 4.1), pt("Q1.2025-26", "2025-06-30", 121, 3.2)], Pune: [pt("Q1.2025-26", "2025-06-30", 130, 2)] };
    const nhb = [{ city: "Ahmedabad", as_of: "2025-03-31", yoy_pct: 5.91 }, { city: "Pune", as_of: "2025-03-31", yoy_pct: 3 }, { city: "Surat", as_of: "2025-03-31", yoy_pct: 6 }];
    const d = disagreement(rbi, nhb);
    expect(d).toEqual([{ city: "Ahmedabad", rbi: 4.1, nhb: 5.91, gap: 1.81, asOf: "2025-03-31" }]); // Pune has no RBI point at that date
  });
  it("two-city lines share one index axis (same base) and keep every quarter's own label", () => {
    const l = twoCityLines([pt("Q1", "2022-06-30", 100, null), pt("Q2", "2022-09-30", 110, null)], [pt("Q1", "2022-06-30", 95, null), pt("Q2", "2022-09-30", 99, null)], 300, 120);
    expect(l.min).toBe(95);
    expect(l.max).toBe(110);
    expect(l.labels).toEqual(["Q1", "Q2"]);
    expect(l.a.split("L")).toHaveLength(2);
  });
});

describe("prices vs inflation", () => {
  it("averages CPI into Indian fiscal quarters and rebases to FY2022-23 = 100, the RBI index base", async () => {
    const { cpiQuarterly } = await import("@/lib/boards/india-cards");
    const months = [] as { year: number; month: number; index: number }[];
    for (let y = 2022; y <= 2023; y++) for (let m = 1; m <= 12; m++) months.push({ year: y, month: m, index: 100 + (y - 2022) * 12 + m });
    const q = cpiQuarterly(months);
    expect(q[0].period).toBe("Q4.2021-22"); // Jan-Mar 2022 is a complete fiscal quarter
    expect(q.find((p) => p.period === "Q1.2022-23")!.as_of).toBe("2022-06-30"); // Apr-Jun 2022
    expect(q.find((p) => p.period === "Q4.2022-23")!.as_of).toBe("2023-03-31");
    const fy = q.filter((p) => p.period.endsWith("2022-23")).map((p) => p.value);
    expect(fy.reduce((a, b) => a + b, 0) / fy.length).toBeCloseTo(100, 5);
    expect(q.every((p) => p.complete)).toBe(true);
  });
});
