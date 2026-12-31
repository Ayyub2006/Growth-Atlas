import { describe, expect, it } from "vitest";
import { assignSlugs, getDeveloper, insightsOf, listDevelopers, monthsBetween, registry, seriesOf, totalsOf, type DevProject, type Developer, type Market } from "@/lib/developer-profile";

const TODAY = new Date("2026-12-12");
const MARKET: Market = {
  buildMonths: { 2019: 40, 2020: 40, 2021: 40, 2022: 40, 2023: 40 },
  districtBooked: { Ahmedabad: 0.5 },
  unitsByDistrict: { Ahmedabad: [10, 50, 100, 300, 900] },
};
const P = (o: Partial<DevProject> = {}): DevProject => ({
  reg_no: "R" + Math.random(), name: "P", area: "bopal", start: 2021, startDate: "2021-01-01", completion: "2024-05-01", status: "ongoing",
  units: 100, booked: 50, unbooked: 50, basis: "block", classes: { residential: 100 }, bhk: { "2 BHK": 100 }, bhk_sqft: { "2 BHK": [900, 100] },
  land_sqft: 50000, cost: 1e8, ext: 0, price_min: 4e6, price_max: 6e6, ...o,
});
const D = (projects: DevProject[], o: Partial<Developer> = {}): Developer => ({
  slug: "x", id: "x|company", name: "X BUILDERS", type: "COMPANY", district: "Ahmedabad", projects, indexable: projects.length >= 3,
  coverage: { total: projects.length, withUnits: projects.length, withDates: projects.length }, ...o,
});

describe("slugs", () => {
  it("appends the district only on a collision", () => {
    const m = assignSlugs([
      { id: "alpha-homes|company", district: "Surat", type: "COMPANY" },
      { id: "beta|company", district: "Surat", type: "COMPANY" },
      { id: "alpha-homes|company", district: "Rajkot", type: "COMPANY" },
    ]);
    expect(m.get("beta|company|Surat")).toBe("beta");
    expect(m.get("alpha-homes|company|Surat")).toBe("alpha-homes-surat");
    expect(m.get("alpha-homes|company|Rajkot")).toBe("alpha-homes-rajkot");
  });
});

describe("totals", () => {
  it("clamps booked to total so pending is never negative", () => {
    const t = totalsOf(D([P({ units: 40, booked: 55, unbooked: 0 })]), TODAY);
    expect(t.pending).toBe(0);
    expect(t.booked).toBe(40);
  });
  it("a builder with one project and null dates yields no NaN", () => {
    const d = D([P({ start: null, startDate: null, completion: null, units: null, booked: null, unbooked: null, basis: null, ext: null, price_min: null, price_max: null })]);
    const s = seriesOf(d, MARKET, TODAY);
    const t = totalsOf(d, TODAY);
    expect(JSON.stringify({ s, t })).not.toMatch(/NaN|Infinity/);
    expect(s.inventory).toBeNull();
  });
  it("months between two ISO dates is calendar-accurate", () => {
    expect(monthsBetween("2021-01-01", "2024-01-01")).toBe(36);
    expect(monthsBetween(null, "2024-01-01")).toBeNull();
  });
});

describe("insights", () => {
  const own = (months: number) => Array.from({ length: 3 }, () => P({ startDate: "2021-01-01", completion: new Date(Date.UTC(2021, months, 1)).toISOString().slice(0, 10) }));
  it("fires the build-time strength at six months shorter and not at five", () => {
    expect(insightsOf(D(own(34)), MARKET, TODAY).some((i) => i.id === "buildtime" && i.kind === "strength")).toBe(true);
    expect(insightsOf(D(own(35)), MARKET, TODAY).some((i) => i.id === "buildtime")).toBe(false);
  });
  it("fires the build-time weakness at six months longer", () => {
    expect(insightsOf(D(own(46)), MARKET, TODAY).some((i) => i.id === "buildtime" && i.kind === "weakness")).toBe(true);
  });
  it("needs three projects with both dates", () => {
    expect(insightsOf(D(own(30).slice(0, 2)), MARKET, TODAY).some((i) => i.id === "buildtime")).toBe(false);
  });
  it("says nothing about booking when no project has block inventory", () => {
    const d = D(Array.from({ length: 4 }, () => P({ booked: null, unbooked: null, basis: "units" })));
    expect(insightsOf(d, MARKET, TODAY).some((i) => i.id === "booked")).toBe(false);
  });
  it("booked share is compared with the district by ten points", () => {
    const hi = D(Array.from({ length: 3 }, () => P({ units: 100, booked: 80, unbooked: 20 })));
    const flat = D(Array.from({ length: 3 }, () => P({ units: 100, booked: 55, unbooked: 45 })));
    expect(insightsOf(hi, MARKET, TODAY).find((i) => i.id === "booked")?.kind).toBe("strength");
    expect(insightsOf(flat, MARKET, TODAY).some((i) => i.id === "booked")).toBe(false);
  });
  it("flags extensions as a weakness at 30 percent of three or more projects", () => {
    const d = D([P({ ext: 1 }), P({ ext: 0 }), P({ ext: 0 })]);
    expect(insightsOf(d, MARKET, TODAY).find((i) => i.id === "extensions")?.kind).toBe("weakness");
  });
  it("never uses accusing wording and always carries a figure and a source", () => {
    const ins = [...insightsOf(D(own(46)), MARKET, TODAY), ...insightsOf(D(own(30)), MARKET, TODAY), ...insightsOf(D([P({ ext: 1 }), P({ ext: 1 }), P({ ext: 0 })]), MARKET, TODAY)];
    expect(ins.length).toBeGreaterThan(0);
    for (const i of ins) {
      expect(`${i.text} ${i.figure}`).not.toMatch(/delay|late|avoid|score|rank|worst|best|scam|fraud/i);
      expect(i.figure.length).toBeGreaterThan(0);
      expect(i.source.length).toBeGreaterThan(0);
    }
  });
});

describe("series", () => {
  it("counts projects started per year and sums units per year", () => {
    const s = seriesOf(D([P({ start: 2021, units: 10 }), P({ start: 2021, units: 5 }), P({ start: 2022, units: 7 })]), MARKET, TODAY);
    expect(s.byYear).toEqual([{ year: 2021, projects: 2, units: 15 }, { year: 2022, projects: 1, units: 7 }]);
  });
  it("the timeline marks a project past its declared completion date only when the register does not mark it completed", () => {
    const s = seriesOf(D([P({ completion: "2025-01-01", status: "ongoing" }), P({ completion: "2025-01-01", status: "completed" }), P({ completion: "2030-01-01" })]), MARKET, TODAY);
    expect(s.timeline.map((r) => r.pastDeclared)).toEqual([true, false, false]);
  });
  it("shows each project's booked share only from block inventory", () => {
    const s = seriesOf(D([P({ basis: "block", units: 100, booked: 25, unbooked: 75 }), P({ basis: "units", booked: null, unbooked: null })]), MARKET, TODAY);
    expect(s.inventory?.n).toBe(1);
    expect(s.inventory?.booked).toBe(25);
  });
  it("positions the builder's size among builders of the same district by units", () => {
    const s = seriesOf(D([P({ units: 400 })]), MARKET, TODAY);
    expect(s.scale?.percentile).toBe(80);
  });
});

describe("registry (real shipped data)", () => {
  it("every builder slug is unique and resolves back to its builder", () => {
    const { devs } = registry();
    expect(new Set(devs.map((d) => d.slug)).size).toBe(devs.length);
    expect(getDeveloper(devs[0].slug)?.id).toBe(devs[0].id);
  });
  it("a builder with more than six projects carries all of them, not the capped city-page list", () => {
    const top = [...listDevelopers()].sort((a, b) => b.projects.length - a.projects.length)[0];
    expect(top.projects.length).toBeGreaterThan(20);
  });
  it("government bodies and sub-threshold builders are not in the index list", () => {
    expect(listDevelopers().every((d) => d.projects.length >= 3 && !/GOVERNMENT/.test(d.type))).toBe(true);
  });
  it("typical sizes by BHK average the projects weighted by units", () => {
    const d = D([P({ bhk_sqft: { "2 BHK": [1000, 10] } }), P({ bhk_sqft: { "2 BHK": [1200, 30] } })]);
    expect(totalsOf(d, TODAY).bhkSizes).toEqual({ "2 BHK": { sqft: 1150, units: 40 } });
  });
});
