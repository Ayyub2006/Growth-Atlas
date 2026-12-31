import { describe, expect, it } from "vitest";
import type { ContextFact } from "@/lib/api";
import { contextBlocks } from "@/lib/city-context";

const f = (indicator: string, period: string, value: number, extra: Partial<ContextFact> = {}): ContextFact =>
  ({ dataset: "x", scope: "city", indicator, period, label: "", value, value2: null, unit: "", source: "S", ...extra });

describe("contextBlocks", () => {
  it("returns nothing for a place with no facts, never zeros", () => {
    const b = contextBlocks({ city: [], state: [] });
    expect(b.metro && b.smart && b.pmay && b.hpi && b.market && b.stamp && b.loans).toBeFalsy();
  });
  it("derives completion shares only from the two figures it divides", () => {
    const b = contextBlocks({ city: [f("pmay_houses_sanctioned", "to date", 200), f("pmay_houses_completed", "to date", 150),
      f("sc_projects", "latest", 40), f("sc_completed", "latest", 30)], state: [] });
    expect(Math.round(b.pmay!.completionPct!)).toBe(75);
    expect(Math.round(b.smart!.completionPct!)).toBe(75);
    expect(contextBlocks({ city: [f("pmay_houses_sanctioned", "to date", 200)], state: [] }).pmay!.completionPct).toBeNull();
  });
  it("orders the index series by quarter and takes the yearly change the source period named", () => {
    const b = contextBlocks({ city: [f("hpi_index", "Q4 2025-26", 121), f("hpi_index", "Q4 2024-25", 110), f("hpi_index", "Q1 2025-26", 112), f("hpi_yoy_pct", "Q4 2025-26", 10)], state: [] });
    expect(b.hpi!.series.map((p) => p.period)).toEqual(["Q4 2024-25", "Q1 2025-26", "Q4 2025-26"]);
    expect(b.hpi!.yoy).toBe(10);
  });
  it("sorts stamp duty by fiscal year, keeps the basis, and computes growth only between like bases", () => {
    const s = (fy: string, v: number, label: string) => f("stamp_duty_revenue", fy, v, { scope: "state", label });
    const b = contextBlocks({ city: [], state: [s("2024-2025", 120, "accounts"), s("2023-2024", 100, "accounts"), s("2025-2026", 150, "budget estimate")] });
    expect(b.stamp!.series.map((p) => p.period)).toEqual(["2023-2024", "2024-2025", "2025-2026"]);
    expect(b.stamp!.growthPct).toBeCloseTo(20, 6);      // accounts vs accounts
    expect(b.stamp!.latest.label).toBe("budget estimate");
  });
  it("flags a regional figure (NCR) so the page can say it is not the city's alone", () => {
    const b = contextBlocks({ city: [f("kf_sales_h1", "H1 2026", 24862, { label: "NCR region" })], state: [] });
    expect(b.market!.region).toBe("NCR region");
  });
  it("builds the state economy from urban population, per-capita income and construction output, each with its own growth", () => {
    const st = (i: string, p: string, v: number) => f(i, p, v, { scope: "state" });
    const b = contextBlocks({ city: [], state: [st("urban_population", "2001", 12906), st("urban_population", "2011", 16369),
      st("nsdp_per_capita", "2022-23", 252768), st("nsdp_per_capita", "2023-24", 271490), st("construction_gsva", "2021-22", 40928.71), st("construction_gsva", "2022-23", 47583.59)] });
    expect(b.economy!.urban!.latest.value).toBe(16369);
    expect(b.economy!.urban!.growthPct).toBeCloseTo(26.83, 1);          // 2001 -> 2011, the Census gap, not yearly
    expect(b.economy!.nsdp!.growthPct).toBeCloseTo(7.4, 1);
    expect(b.economy!.gsva!.latest.period).toBe("2022-23");
    expect(contextBlocks({ city: [], state: [] }).economy).toBeNull();
  });
});
