import { describe, expect, it } from "vitest";
import { INDEX_BINS, indexCitiesByState } from "@/lib/boards/india-map";

describe("published price-index markets per state (named geographies, not reconciled cities)", () => {
  it("dedupes a city in both RBI and NHB by name within its state, never across states", () => {
    const rbi = [{ city: "Ahmedabad", state: "Gujarat" }, { city: "Pune", state: "Maharashtra" }];
    const nhb = [{ city: "ahmedabad ", state: "Gujarat" }, { city: "Surat", state: "Gujarat" }, { city: "Aurangabad", state: "Maharashtra" }, { city: "Aurangabad", state: "Bihar" }];
    const m = indexCitiesByState(rbi, nhb);
    expect(m.get("Gujarat")).toEqual(["Ahmedabad", "Surat"]);
    expect(m.get("Maharashtra")).toEqual(["Aurangabad", "Pune"]);
    expect(m.get("Bihar")).toEqual(["Aurangabad"]);
  });
  it("bins are labelled numeric ranges and zero has no bin (neutral fill)", () => {
    expect(INDEX_BINS.map((b) => b.label)).toEqual(["1", "2", "3–4", "5–9", "10+"]);
    const binOf = (n: number) => INDEX_BINS.findIndex((b) => n >= b.min && n <= b.max);
    expect([1, 2, 3, 4, 5, 9, 10, 40].map(binOf)).toEqual([0, 1, 2, 2, 3, 3, 4, 4]);
    expect(binOf(0)).toBe(-1);
  });
});
