import { describe, expect, it } from "vitest";
import { siblingLinks } from "@/lib/area-siblings";

// Third Eye r17 review: the complete text index keeps EVERY sibling page (keyed by slug); only the dot map (keyed by name,
// the OSM point key) drops ambiguous names so a dot never opens the wrong page.
describe("siblingLinks", () => {
  const list = [
    { name: "Bopal", slug: "bopal" }, { name: "Naroda", slug: "naroda" },
    { name: "Shilaj", slug: "shilaj-west" }, { name: "Shilaj", slug: "shilaj-east" }, { name: "Paldi", slug: "paldi" },
  ];
  const r = siblingLinks(list, "paldi", "/gujarat/ahmedabad");
  it("index: every sibling except the current page, both same-name pages as distinct links with disambiguation", () => {
    expect(r.index.map((x) => x.href)).toEqual(["/gujarat/ahmedabad/bopal", "/gujarat/ahmedabad/naroda", "/gujarat/ahmedabad/shilaj-east", "/gujarat/ahmedabad/shilaj-west"]);
    const shilaj = r.index.filter((x) => x.name === "Shilaj");
    expect(shilaj).toHaveLength(2);
    expect(new Set(shilaj.map((x) => x.label)).size, "the two same-name links read differently").toBe(2);
    expect(r.index.find((x) => x.slug === "bopal")!.label).toBe("Bopal");
  });
  it("dot map: unique names only; an ambiguous name is never linked", () => {
    expect(r.dots).toEqual({ Bopal: "/gujarat/ahmedabad/bopal", Naroda: "/gujarat/ahmedabad/naroda" });
    expect(r.dots.Shilaj).toBeUndefined();
  });
});
