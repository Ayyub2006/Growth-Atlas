import { describe, expect, it } from "vitest";
import { resolveCityName } from "@/lib/site";

// A city page exists exactly when the sitemap may list it: reviewed areas, an index, or usable listings (cityIsIndexable).
describe("city page resolution", () => {
  const ev = { areasCity: null, indexCities: ["Gandhinagar", "Surat"], totals: [{ city: "Bharuch", usable: 812 }, { city: "Surat", usable: 4133 }] };
  it("resolves a market-only city (listings, no index, no reviewed areas): Bharuch", () => expect(resolveCityName("bharuch", ev)).toBe("Bharuch"));
  it("resolves an index-only city", () => expect(resolveCityName("gandhinagar", ev)).toBe("Gandhinagar"));
  it("resolves a city with reviewed areas by the areas endpoint's name", () => expect(resolveCityName("ahmedabad", { ...ev, areasCity: "Ahmedabad", indexCities: [...ev.indexCities, "Ahmedabad"] })).toBe("Ahmedabad"));
  it("keeps a city with reviewed areas a 404 under a state that does not list it", () =>
    expect(resolveCityName("ahmedabad", { areasCity: "Ahmedabad", indexCities: ["Mumbai"], totals: [] })).toBeNull());
  it("keeps an unknown slug a 404 (null)", () => expect(resolveCityName("atlantis", ev)).toBeNull());
  it("does not count a listings group with zero usable listings as evidence", () =>
    expect(resolveCityName("x", { ...ev, totals: [{ city: "X", usable: 0 }] })).toBeNull());
});
