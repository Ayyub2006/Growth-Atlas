import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { matchName, nameIndex } from "@/lib/name-key";

const vec = JSON.parse(readFileSync("../shared/name_key_vectors.json", "utf8")).fold as [string, string, string][];
describe("matchName (shared vectors, mirrored in Python)", () => {
  for (const [a, b, want] of vec) it(`${a} ~ ${b} = ${want}`, () => { expect(matchName(a, b)).toBe(want); expect(matchName(b, a)).toBe(want); });
});
describe("nameIndex", () => {
  const areas = [{ n: "Vadaj" }, { n: "Kubernagar" }, { n: "Bopal" }, { n: "South Bopal" }];
  const ix = nameIndex(areas, (a) => a.n);
  it("links spelling variants, never ambiguous or different places", () => {
    expect(ix.find("Wadaj")).toMatchObject({ item: { n: "Vadaj" }, how: "folded" });
    expect(ix.find("KUBERNAGR")?.item.n).toBe("Kubernagar");
    expect(ix.find("Bopal")?.how).toBe("exact");
    expect(ix.find("Vastral")).toBeNull();
  });
  it("offers review candidates without linking them", () => {
    expect(nameIndex([{ n: "Sali" }], (a) => a.n).find("Sola")).toBeNull();
    expect(nameIndex([{ n: "Sali" }], (a) => a.n).review("Sola")).toHaveLength(1);
  });
});
