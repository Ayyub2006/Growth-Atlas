import { describe, expect, it } from "vitest";
import { toClientRows, type GrowthRow } from "@/lib/growth-rows";
import { rankGrowth } from "@/lib/boards/area-brief";

const row = (slug: string, s: [number, number, number], b: [number, number, number]): GrowthRow => ({ slug, name: slug, href: `/g/s/${slug}`, total: 9, future: 4, started: { "1": s[0], "3": s[1], "5": s[2] }, before: { "1": b[0], "3": b[1], "5": b[2] } });

describe("toClientRows (server to client payload)", () => {
  const rows = [row("a", [1, 3, 5], [9, 7, 5]), row("b", [0, 0, 0], [9, 9, 9]), row("c", [0, 2, 2], [1, 1, 1])];
  it("drops href and future, and areas with no declared start in any window", () => {
    const out = toClientRows(rows);
    expect(out.map((r) => r.slug)).toEqual(["a", "c"]);
    expect(Object.keys(out[0]).sort()).toEqual(["before", "name", "slug", "started", "total"]);
  });
  it("ranks and counts thin areas exactly as the full rows do, in every window", () => {
    for (const w of ["1", "3", "5"] as const) {
      const full = rankGrowth(rows, w, 5, 12), slim = rankGrowth(toClientRows(rows), w, 5, 12);
      expect(slim.ranked.map((r) => r.slug)).toEqual(full.ranked.map((r) => r.slug));
      expect(slim.thin).toBe(full.thin);
    }
  });
});
