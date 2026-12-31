import { describe, expect, it } from "vitest";
import { noticeTitle, unitSupplyView } from "@/lib/boards/supply";
import type { UnitSupply } from "@/lib/api";

const district: UnitSupply = {
  level: "district", scope: "ahmedabad", collected_through: "2026-11-25T16:01:14Z", low_coverage: false,
  coverage: { projects_with_units: 3847, registry_projects: 4882, placed_projects: 2197 },
  mix: [
    { unit_class: "residential", projects: 2202, units: 271762 }, { unit_class: "commercial", projects: 1457, units: 111167 },
    { unit_class: "other", projects: 577, units: 68699 }, { unit_class: "mixed", projects: 397, units: 64738 },
    { unit_class: "plot", projects: 30, units: 1100 },
  ],
  due: [{ year: 2026, units: 57610, projects: 370 }, { year: 2027, units: 52057, projects: 340 }],
  booking: { projects_valid: 1075, projects_zero: 549, projects_over: 0, projects_none: 2771, booked: 24606, total: 174704, share: 24606 / 174704 },
};

describe("unit supply view", () => {
  it("draws every class, plot included, and the segments sum to the published total", () => {
    const v = unitSupplyView(district, "Ahmedabad district")!;
    expect(v.segments.map((s) => s.label)).toEqual(["Residential", "Commercial", "Other or unstated", "Mixed use", "Plot"]);
    expect(v.total).toBe(517466);
    expect(v.segments.reduce((a, s) => a + s.units, 0)).toBe(v.total);
  });

  it("states coverage against the registry, not the file", () => {
    const v = unitSupplyView(district, "Ahmedabad district")!;
    expect(v.coverage).toContain("3,847 of 4,882 registered projects");
    expect(v.date).toBe("collected through 25 Nov 2026");
  });

  it("labels the due years as declared completion, not delivery", () => {
    expect(unitSupplyView(district, "x")!.dueNote).toMatch(/declared completion year/i);
  });

  it("folds declared years before the window into one earlier figure", () => {
    const v = unitSupplyView({ ...district, due: [{ year: 2015, units: 40, projects: 2 }, { year: 2019, units: 60, projects: 3 }, { year: 2026, units: 9, projects: 1 }] }, "x", 2026)!;
    expect(v.due.map((d) => d.year)).toEqual([2026]);
    expect(v.dueEarlier).toBe("Declared before 2023: 100 units in 5 projects.");
  });

  it("keeps the year axis continuous: a year with no declared units is an empty column, not skipped", () => {
    const v = unitSupplyView({ ...district, due: [{ year: 2031, units: 9, projects: 1 }, { year: 2034, units: 3, projects: 1 }] }, "x", 2026)!;
    expect(v.due.map((d) => [d.year, d.units])).toEqual([[2031, 9], [2032, 0], [2033, 0], [2034, 3]]);
  });

  it("turns a timestamped file name into a readable title", () => {
    expect(noticeTitle("acceptanceandconditionszundal01272025040744089.pdf")).toBe("acceptanceandconditionszundal");
    expect(noticeTitle("dtps-417-bhathijan-geratnagaron29-5-202106022021115313236.pdf")).toBe("dtps 417 bhathijan geratnagaron29 5");
    expect(noticeTitle("12022025Sanand Notice.pdf")).toBe("Sanand Notice");
  });

  it("gives the booked share with its denominator and the zero reports", () => {
    expect(unitSupplyView(district, "x")!.booking).toMatchObject({ value: "14%", note: expect.stringContaining("1,075 projects") });
    expect(unitSupplyView(district, "x")!.booking!.note).toContain("549 report zero");
  });

  it("withholds the share in a small area but keeps the counts and an indicative label", () => {
    const small: UnitSupply = { ...district, level: "locality", scope: "ahmedabad/x", low_coverage: true, coverage: { projects: 3 },
      booking: { projects_valid: 2, projects_zero: 0, projects_over: 0, projects_none: 1, booked: 5, total: 40, share: null } };
    const v = unitSupplyView(small, "X")!;
    expect(v.badge).toBe("Few filings · indicative");
    expect(v.coverage).toBe("Unit figures use filings for 3 matched projects in X.");
    expect(v.booking!.value).toBeNull();
  });

  it("area: names the unit-filing project count and the separate linked-register count with its own date, never a ratio", () => {
    const paldi: UnitSupply = { ...district, level: "locality", scope: "ahmedabad/paldi", low_coverage: false, coverage: { projects: 94 } };
    const v = unitSupplyView(paldi, "Paldi", 2026, { count: 131, asOf: "2026-11-24" })!;
    expect(v.coverage).toBe("Unit figures use filings for 94 matched projects in Paldi; the 131 above is the separate linked-register count (GujRERA addresses matched to Paldi, 24 Nov 2026).");
    expect(v.coverage).not.toMatch(/%|of 131/);
    // live 2026-11-24/25 pairs (Third Eye): Ambawadi differs too; Bopal is the equal-count control, still named by source
    for (const [name, units, reg] of [["Ambawadi", 27, 39], ["Bopal", 79, 79]] as const) {
      const w = unitSupplyView({ ...paldi, coverage: { projects: units } }, name, 2026, { count: reg, asOf: "2026-11-24" })!;
      expect(w.coverage).toBe(`Unit figures use filings for ${units} matched projects in ${name}; the ${reg} above is the separate linked-register count (GujRERA addresses matched to ${name}, 24 Nov 2026).`);
    }
    const one = unitSupplyView({ ...paldi, coverage: { projects: 1 } }, "Paldi", 2026, { count: 131, asOf: null })!;
    expect(one.coverage).toBe("Unit figures use filings for 1 matched project in Paldi; the 131 above is the separate linked-register count (GujRERA addresses matched to Paldi, date not given).");
  });

  it("returns nothing for an unknown scope (unknown is not zero)", () => {
    expect(unitSupplyView({ ...district, mix: [], coverage: null, booking: null }, "x")).toBeNull();
  });
});
