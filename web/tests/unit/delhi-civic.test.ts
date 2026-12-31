import { describe, expect, it } from "vitest";
import { byLine, hierarchy, rankWards } from "@/lib/delhi-civic";
import type { CivicColony, CivicStation, CivicWard } from "@/lib/api";

const w = (n: number, pop: number): CivicWard => ({ ward_no: n, ward_name: `W${n}`, ac_no: 1, ac_name: "A", total_population: pop, sc_population: null });
const s = (line: string, y: number | null, layout = "Elevated"): CivicStation => ({ line, station_name: `${line}${y}`, opened: "", opened_year: y, station_layout: layout });
const c = (ward: number, name: string): CivicColony => ({ locality: name, ward_no: ward, ward_name: `W${ward}`, ac_no: 1, ac_name: "A", census_ward_no: "", total_population: null, sc_population: null, match: "exact" });

describe("delhi civic", () => {
  it("ranks wards by population, ties by ward number, and caps the list", () => {
    expect(rankWards([w(1, 5), w(2, 9), w(3, 9)], 2).map((x) => x.ward_no)).toEqual([2, 3]);
  });
  it("groups stations by line with opening years and never invents a missing year", () => {
    const l = byLine([s("Blue", 2005), s("Blue", 2010, "Underground"), s("Pink", null)]);
    expect(l[0]).toEqual({ line: "Blue", stations: 2, first: 2005, last: 2010, underground: 1 });
    expect(l[1].first).toBeNull();
  });
  it("groups matched colonies under their ward in ward order", () => {
    expect(hierarchy([c(7, "B"), c(2, "A"), c(7, "C")]).map((h) => [h.wardNo, h.colonies.length])).toEqual([[2, 1], [7, 2]]);
  });
});
