import { describe, expect, it } from "vitest";
import { districtRows, PROJECT_BINS, projectBin } from "@/lib/boards/gujarat-map";
import { GJ_DISTRICT_BY_LGD } from "@/lib/district-codes";

describe("Gujarat district map", () => {
  it("labels fixed numeric bins and leaves no-count districts neutral", () => {
    expect(PROJECT_BINS.map((b) => b.label)).toEqual(["1–9", "10–49", "50–249", "250–999", "1,000+"]);
    expect([1, 9, 10, 249, 250, 999, 1000, 4882].map(projectBin)).toEqual([0, 0, 1, 2, 3, 3, 4, 4]);
    expect(projectBin(null)).toBeNull();
    expect(projectBin(0)).toBeNull();
  });
  it("Vav-Tharad is listed, never coloured alone, and Banaskantha's tooltip says it contains it", () => {
    const rows = districtRows([{ district: "Banaskantha", projects_total: 94 }, { district: "Vav-Tharad", projects_total: null }], "24 Nov 2026");
    const vt = rows.find((r) => r.name === "Vav-Tharad")!, bk = rows.find((r) => r.name === "Banaskantha")!;
    expect(vt.polygon).toBe("Banaskantha");
    expect(vt.bin).toBeNull();
    expect(bk.tip).toContain("also contains Vav-Tharad");
    expect(rows.every((r) => !("href" in r))).toBe(true); // districts are not city pages
  });
  it("the code table covers 33 distinct canonical districts", () => {
    expect(new Set(Object.values(GJ_DISTRICT_BY_LGD)).size).toBe(33);
  });
});

describe("Gujarat footprint fills (2025 outlines)", () => {
  it("Vav-Tharad with no count never overwrites Banaskantha; the outline is marked incomplete", async () => {
    const { footprintFills } = await import("@/lib/boards/gujarat-map");
    const f = footprintFills([{ district: "Vav-Tharad", projects_total: null }, { district: "Banaskantha", projects_total: 94 }, { district: "Surat", projects_total: 2684 }], "24 Nov 2026");
    expect(Object.keys(f).sort()).toEqual(["Banaskantha", "Surat"]);
    expect(f.Banaskantha.bin).toBe(2);
    expect(f.Banaskantha.tip).toContain("may be incomplete for this outline");
  });
  it("when both have counts the outline is coloured by the combined total, labelled combined", async () => {
    const { footprintFills } = await import("@/lib/boards/gujarat-map");
    const f = footprintFills([{ district: "Banaskantha", projects_total: 240 }, { district: "Vav-Tharad", projects_total: 30 }], "24 Nov 2026");
    expect(f.Banaskantha.bin).toBe(3); // 270 -> 250-999
    expect(f.Banaskantha.tip).toContain("Banaskantha + Vav-Tharad (one 2025 outline): 270");
  });
});

describe("Gujarat map inputs", () => {
  it("API empty: all 34 districts listed from the code table, every outline neutral, counts flagged unavailable", async () => {
    const { gujaratDistrictInputs, footprintFills, districtRows } = await import("@/lib/boards/gujarat-map");
    const { ds, countsOk } = gujaratDistrictInputs(null);
    expect(countsOk).toBe(false);
    expect(ds).toHaveLength(34);
    expect(districtRows(ds, "–")).toHaveLength(34);
    const f = footprintFills(ds, "–");
    expect(Object.keys(f)).toHaveLength(33);
    expect(Object.values(f).every((x) => x.bin === null)).toBe(true);
  });
  it("API normal: counts joined by canonical name", async () => {
    const { gujaratDistrictInputs } = await import("@/lib/boards/gujarat-map");
    const { ds, countsOk } = gujaratDistrictInputs([{ district: "Surat", projects_total: 2684 }]);
    expect(countsOk).toBe(true);
    expect(ds.find((d) => d.district === "Surat")!.projects_total).toBe(2684);
    expect(ds.find((d) => d.district === "Dang")!.projects_total).toBeNull();
  });
});
