import { describe, expect, it } from "vitest";
import { pickSearchTarget } from "@/lib/search-pick";

const R = (name: string, url: string) => ({ name, url });
describe("pickSearchTarget: one rule for the JS and the no-JS search", () => {
  it("goes straight to an exact name match (case-insensitive)", () => {
    expect(pickSearchTarget("surat", [R("Surat", "/gujarat/surat"), R("Suratgarh", "/rajasthan/suratgarh")])).toEqual({ go: "/gujarat/surat" });
  });
  it("goes to a single result", () => expect(pickSearchTarget("palD", [R("Paldi", "/gujarat/ahmedabad/paldi")])).toEqual({ go: "/gujarat/ahmedabad/paldi" }));
  it("lists an ambiguous query instead of jumping to the first result", () => {
    expect(pickSearchTarget("ah", [R("Maharashtra", "/maharashtra"), R("Ahmedabad", "/gujarat/ahmedabad")])).toEqual({ list: "/search?q=ah" });
  });
  it("never navigates to an off-site or script URL from the API", () => {
    for (const bad of ["//evil.example/x", "javascript:alert(1)", "https://evil.example/", "/ok/../../x", "/Upper"]) {
      expect(pickSearchTarget("x", [R("X", bad)]), bad).toEqual({ list: "/search?q=x" });
    }
  });
  it("no result: the list page says so", () => expect(pickSearchTarget("zz q", [])).toEqual({ list: "/search?q=zz%20q" }));
});

describe("same-name places (live: Gandhinagar is a city AND an Ahmedabad area)", () => {
  it("two exact matches: list them, never pick one", async () => {
    const { pickSearchTarget } = await import("@/lib/search-pick");
    expect(pickSearchTarget("Gandhinagar", [R("Gandhinagar", "/gujarat/gandhinagar"), R("Gandhinagar", "/gujarat/ahmedabad/gandhinagar")])).toEqual({ list: "/search?q=Gandhinagar" });
  });
  it("the list names each one's kind and place", async () => {
    const { searchContext } = await import("@/lib/search-pick");
    expect(searchContext("/gujarat/gandhinagar", "city")).toBe("City in Gujarat");
    expect(searchContext("/gujarat/ahmedabad/gandhinagar", "locality")).toBe("Area in Ahmedabad, Gujarat");
    expect(searchContext("/tamil-nadu", "state")).toBe("State or union territory");
  });
});

describe("spelling-variant results", () => {
  it("goes straight to a single folded match but only lists a review candidate", () => {
    expect(pickSearchTarget("Wadaj", [{ name: "Vadaj", url: "/gujarat/ahmedabad/vadaj", match: "folded" }])).toEqual({ go: "/gujarat/ahmedabad/vadaj" });
    expect(pickSearchTarget("Sola", [{ name: "Sali", url: "/gujarat/ahmedabad/sali", match: "review" }])).toEqual({ list: "/search?q=Sola" });
  });
});
