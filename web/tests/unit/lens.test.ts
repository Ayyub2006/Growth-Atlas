import { describe, expect, it } from "vitest";
import { basisLabel, hasEvidence, nearbyWithData, pickType, typeLabel, type LensData } from "@/lib/lens";

const tracking = { slug: "a", name: "A", status: "tracking" as const, message: "Tracking this area" };
const ranged = { slug: "b", name: "B", status: "range" as const, size_sqft_range: { low: 100, high: 200 }, price_range: { low: 1, high: 2 }, area_basis: "carpet", as_of: null };

describe("budget lens helpers", () => {
  it("has evidence only when some area has a range or figure", () => {
    expect(hasEvidence({ areas: [tracking], assumptions: [] } as LensData)).toBe(false);
    expect(hasEvidence({ areas: [{ ...tracking, status: "updating" }], assumptions: [] } as LensData)).toBe(false);
    expect(hasEvidence({ areas: [tracking, ranged], assumptions: [] } as LensData)).toBe(true);
    expect(hasEvidence(null)).toBe(false);
  });
  it("keeps the chosen type when it has evidence, else the first type that does, else none", () => {
    expect(pickType({ flat: true, house: false, plot: true }, "plot")).toBe("plot");
    expect(pickType({ flat: false, house: false, plot: true }, "flat")).toBe("plot");
    expect(pickType({ flat: false, house: false, plot: false }, "flat")).toBeNull();
  });
  it("labels the output with the type and its stated area basis", () => {
    expect(typeLabel("plot", "carpet")).toBe("Plot, carpet area");
    expect(typeLabel("flat", "super_built_up")).toBe("Flat, super built up area");
    expect(basisLabel("carpet")).toBe("carpet area");
    expect(basisLabel("unknown")).toBe(""); // never the bare word "unknown"
    expect(typeLabel("flat", "unknown")).toBe("Flat"); // concise: the indicative cue is added by the card
  });
  const card = (slug: string, tier: string) => ({ slug, name: slug.toUpperCase(), url: `/${slug}`, tier });
  it("lists at most 3 nearby areas with data, in the order of the nearest list, never the chosen areas", () => {
    const lists = { flat: [card("x", "range"), card("y", "coming_soon"), card("z", "figure")], house: [card("w", "range")], plot: [card("x", "range"), card("me", "range"), card("q", "range")] };
    const got = nearbyWithData(lists, ["q", "z", "x", "w"], ["me"], 3);
    expect(got.nearby.map((g) => g.slug)).toEqual(["q", "z", "x"]);
    expect(got.nearby[2].types).toEqual(["flat", "plot"]);
  });
  it("never calls a far area nearby: a non-near slug with data appears only under other", () => {
    const got = nearbyWithData({ flat: [card("far", "range"), card("near1", "coming_soon")] }, ["near1", "near2"], [], 3);
    expect(got.nearby).toEqual([]);
    expect(got.other.map((g) => g.slug)).toEqual(["far"]);
  });
  it("keeps the two lists apart even when both have entries", () => {
    const got = nearbyWithData({ flat: [card("far", "range"), card("n1", "range")] }, ["n1"], [], 3);
    expect(got.nearby.map((g) => g.slug)).toEqual(["n1"]);
    expect(got.other.map((g) => g.slug)).toEqual(["far"]);
  });
});

describe("budget field and area comparison (board Budget Lens, 2026-11-26)", () => {
  it("reads a typed budget in lakh or crore and rejects drafts that are not a number", async () => {
    const { parseBudget } = await import("@/lib/lens");
    expect(parseBudget("100")).toBe(100);
    expect(parseBudget(" 85 lakh")).toBe(85);
    expect(parseBudget("1.5 cr")).toBe(150);
    expect(parseBudget("1.25 crore")).toBe(125);
    for (const bad of ["", "abc", "1..2", "-40", "0"]) expect(parseBudget(bad), bad).toBeNull();
  });
  it("clamps to the lens range and rounds to the slider step", async () => {
    const { clampBudget } = await import("@/lib/lens");
    expect(clampBudget(5)).toBe(30);
    expect(clampBudget(999)).toBe(200);
    expect(clampBudget(87)).toBe(85);
    expect(clampBudget(88)).toBe(90);
  });
  it("compares areas per measure, never pooling carpet with super built-up, and labels a basis-less range indicative", async () => {
    const { compareRows } = await import("@/lib/lens");
    const rows = compareRows({ assumptions: [], areas: [
      { slug: "bopal", name: "Bopal", status: "range", size_sqft_range: { low: 520, high: 3410 }, area_basis: "unknown", indicative: true,
        typical_sizes: [{ area_basis: "carpet", size_sqft: { low: 630, high: 1110 }, price_typical: { low: 6800, high: 11900 }, n_listings: 150, as_of: "2026-11-26" },
          { area_basis: "super_built_up", size_sqft: { low: 930, high: 1880 }, price_typical: { low: 4000, high: 8000 }, n_listings: 61, as_of: "2026-11-25" }] },
      { slug: "shela", name: "Shela", status: "range", size_sqft_range: { low: 600, high: 2100 }, area_basis: "unknown", indicative: true, typical_sizes: [] },
      { slug: "x", name: "X", status: "tracking" },
    ] } as never, "bopal");
    expect(rows).toEqual([
      { slug: "bopal", name: "Bopal", here: true, carpet: "630–1,110", superBuiltUp: "930–1,880", wide: null, n: 150 },
      { slug: "shela", name: "Shela", here: false, carpet: null, superBuiltUp: null, wide: "600–2,100", n: null },
      { slug: "x", name: "X", here: false, carpet: null, superBuiltUp: null, wide: null, n: null },
    ]);
  });
});
