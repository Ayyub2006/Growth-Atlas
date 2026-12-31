import { describe, expect, it } from "vitest";
import { searchOptions } from "@/lib/search-options";

describe("search options", () => {
  it("gives two results with the same name distinct selectable values", () => {
    const o = searchOptions([{ type: "state", name: "Delhi", url: "/delhi" }, { type: "city", name: "Delhi", url: "/delhi/delhi" }, { type: "locality", name: "Bopal", url: "/gujarat/ahmedabad/bopal" }]);
    expect(o.map((x) => x.value)).toEqual(["Delhi (state)", "Delhi (city)", "Bopal"]);
    expect(new Set(o.map((x) => x.value)).size).toBe(3); // every option can be chosen
    expect(o.find((x) => x.value === "Delhi (city)")?.url).toBe("/delhi/delhi");
  });
  it("leaves unique names alone", () => {
    expect(searchOptions([{ type: "city", name: "Pune", url: "/maharashtra/pune" }])[0].value).toBe("Pune");
  });
});
