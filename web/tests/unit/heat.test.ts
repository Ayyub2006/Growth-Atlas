import { describe, expect, it } from "vitest";
import { heatPoints } from "@/lib/boards/heat";

const coords = { A: [72.5, 23.0], B: [72.6, 23.1], C: [72.7, 23.2], D: [72.8, 23.3], E: [72.9, 23.4] } as Record<string, [number, number]>;

describe("heat points", () => {
  it("colours by value quintile and sizes by listings, keeping each tooltip", () => {
    const r = heatPoints([10, 20, 30, 40, 50].map((v, i) => ({ name: "ABCDE"[i], value: v, n: (i + 1) * 100, tip: `t${i}` })), coords);
    expect(r.points.map((p) => p.bin)).toEqual([0, 1, 2, 3, 4]);
    expect(r.points[4].r).toBeGreaterThan(r.points[0].r!);
    expect(r.points[0].tip).toBe("t0");
  });
  it("lists names without a checked point as unplaced, never guessing a position", () => {
    const r = heatPoints([{ name: "A", value: 1, n: 5, tip: "" }, { name: "Nowhere", value: 2, n: 5, tip: "" }], coords);
    expect(r.points.map((p) => p.name)).toEqual(["A"]);
    expect(r.unplaced).toEqual(["Nowhere"]);
  });
  it("draws a point without a value as an outlined no-range dot (bin undefined), not as a low value", () => {
    const r = heatPoints([{ name: "A", value: null, n: 3, tip: "" }, { name: "B", value: 5, n: 9, tip: "" }], coords);
    expect(r.points.find((p) => p.name === "A")!.bin).toBeUndefined();
  });
});

describe("heat universe and labels", () => {
  it("keeps every reviewed city, grey when it has no flat card, and labels basis and date per place", async () => {
    const { heatUniverse } = await import("@/lib/boards/heat-data");
    const cards = { Surat: { low: 2e6, high: 9e6, typical_low: 3e6, typical_high: 6e6, n_listings: 900, price_as_of: "2026-11-26" }, Bhuj: { low: 1e6, high: 4e6, typical_low: null, typical_high: null, n_listings: 5, price_as_of: "2026-11-25" } };
    const rows = heatUniverse(["Surat", "Bhuj", "Amreli"], (n) => (cards as unknown as Record<string, never>)[n]);
    expect(rows.map((r) => [r.name, r.basis, r.asOf])).toEqual([["Surat", "typical", "2026-11-26"], ["Bhuj", "observed", "2026-11-25"], ["Amreli", null, null]]);
    expect(rows[2].value).toBeNull();
    expect(rows[1].tip).toContain("(observed)");
  });
});

describe("heat links", () => {
  it("carries each place's internal page link, including grey no-range places", async () => {
    const { heatUniverse } = await import("@/lib/boards/heat-data");
    const rows = heatUniverse(["Amreli"], () => null, (n) => `/gujarat/${n.toLowerCase()}`);
    expect(rows[0].href).toBe("/gujarat/amreli");
    expect(heatPoints(rows, { Amreli: [71.2, 21.6] }).points[0].href).toBe("/gujarat/amreli");
  });
});
