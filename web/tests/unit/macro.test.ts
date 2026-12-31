import { describe, expect, it } from "vitest";
import { changes, growthPct, latest, line, periodKey, ranked } from "@/lib/macro";
import type { MacroPoint } from "@/lib/api";

const p = (o: Partial<MacroPoint>): MacroPoint => ({ dataset: "d", series: "s", grp: "", period: "", state: "", value: 0, value2: null, unit: "", note: "", source: "", ...o });

describe("macro periods", () => {
  it("orders every period style used by the tables", () => {
    const o = (a: string, b: string) => expect(periodKey(a), `${a} < ${b}`).toBeLessThan(periodKey(b));
    o("2008-04-26", "2008-05-10"); o("2008-09", "2009-10"); o("2022-2023", "2023-2024"); o("FY 2024-25", "H1 FY 2025-26");
    o("Mar 2021", "Mar 2025"); o("31 Mar 2026", "30 Jun 2026"); o("Q1 2025-26", "Q1 2026-27");
    expect(Number.isNaN(periodKey("n/a"))).toBe(true);
  });
  it("line sorts oldest first and drops unreadable periods; latest finds the newest", () => {
    const rows = [p({ series: "r", period: "2009-01-01", value: 2 }), p({ series: "r", period: "2008-01-01", value: 1 }), p({ series: "r", period: "x", value: 9 })];
    expect(line(rows, "d", "r").map((r) => r.value)).toEqual([1, 2]);
    expect(latest(rows)).toBe("2009-01-01");
  });
  it("ranked, growth and step changes", () => {
    expect(ranked([p({ period: "a", value: 1 }), p({ period: "a", value: 3 }), p({ period: "b", value: 9 })], "a").map((r) => r.value)).toEqual([3, 1]);
    expect(growthPct([p({ value: 100 }), p({ value: 150 })])).toBe(50);
    expect(growthPct([p({ value: 0 }), p({ value: 5 })])).toBeNull();
    expect(changes([p({ value: 5 }), p({ value: 5 }), p({ value: 6 })]).map((r) => r.value)).toEqual([5, 6]);
  });
});

import { axis, yearly } from "@/lib/macro";
describe("macro axes", () => {
  it("yearly carries a step series forward through years with no change", () => {
    const pts = [p({ period: "2008-04-26", value: 7.75 }), p({ period: "2010-03-19", value: 5 })];
    expect(yearly(pts)).toEqual([{ x: "2008", v: 7.75 }, { x: "2009", v: 7.75 }, { x: "2010", v: 5 }]);
    expect(yearly(pts, 2011).at(-1)).toEqual({ x: "2011", v: 5 });
  });
  it("axis merges labels of different series oldest first", () => {
    expect(axis(["Q2 2023", "Q1 2023"], ["Q3 2023", "Q1 2023"])).toEqual(["Q1 2023", "Q2 2023", "Q3 2023"]);
    expect(axis(["2009", "2008"], ["2010"])).toEqual(["2008", "2009", "2010"]);
  });
});
