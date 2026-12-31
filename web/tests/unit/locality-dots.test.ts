import { describe, expect, it } from "vitest";
import { localityDots } from "@/lib/boards/locality-dots";

const card = (name: string, slug: string, n: number | null) => ({ name, slug, supply: { projects: { value: n } } });

describe("generic city map dots: linked, city-qualified, unknown count kept", () => {
  it("links every placed area to its own page and keeps a checked point with no count as an explicit no-count dot", () => {
    const { dots, unplaced } = localityDots([card("Bopal", "bopal", 250), card("Shela", "shela", null), card("Zzz", "zzz", 5)], "Ahmedabad", "gujarat", "ahmedabad");
    expect(dots.map((d) => [d.key, d.href, d.bin])).toEqual([["Bopal", "/gujarat/ahmedabad/bopal", 4], ["Shela", "/gujarat/ahmedabad/shela", -1]]);
    expect(dots[1].label).toBe("Shela: no project count yet, open the area page");
    expect(unplaced).toEqual(["Zzz"]);
  });
  it("never plots another city's same-named area", () => {
    const { dots, unplaced } = localityDots([card("Bopal", "bopal", 250)], "Pune", "maharashtra", "pune");
    expect(dots).toEqual([]);
    expect(unplaced).toEqual(["Bopal"]);
  });
});
