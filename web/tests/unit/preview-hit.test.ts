import { describe, expect, it } from "vitest";
import { hitRadii } from "@/lib/preview-hit";

describe("hitRadii: invisible tap circles for linked map dots", () => {
  it("uses the full target when neighbours are far", () => {
    expect(hitRadii([{ x: 0, y: 0 }, { x: 100, y: 0 }], 10)).toEqual([10, 10]);
  });
  it("dense case (gap smaller than two visible dots): hit circles shrink below the dot rather than overlap", () => {
    // Ahmedabad at 390px: nearest gaps ~3px against ~9px dots. The visible dot takes no taps (CSS), so only these count.
    const r = hitRadii([{ x: 0, y: 0 }, { x: 1, y: 0 }], 10);
    expect(r).toEqual([0.475, 0.475]);
    expect(r[0] + r[1]).toBeLessThanOrEqual(1);
  });
  it("caps each radius at half the gap to the nearest neighbour, so circles never overlap", () => {
    const pts = [{ x: 0, y: 0 }, { x: 8, y: 0 }, { x: 40, y: 0 }];
    const r = hitRadii(pts, 10);
    expect(r).toEqual([3.8, 3.8, 10]);
    for (let i = 0; i < pts.length; i++) for (let j = i + 1; j < pts.length; j++)
      expect(r[i] + r[j]).toBeLessThanOrEqual(Math.hypot(pts[i].x - pts[j].x, pts[i].y - pts[j].y) + 1e-9);
  });
});

describe("previewHits: tap radii + how many linked dots are too tight to tap", () => {
  it("ignores unlinked dots and counts tight ones", async () => {
    const { previewHits } = await import("@/lib/preview-hit");
    const pv = { viewBox: "0 0 260 260", minx: 0, maxy: 260, cos: 1 }; // 1 unit = 1 CSS px at 260px
    const h = previewHits(pv, [
      { key: "a", lng: 10, lat: 250, href: "/a" }, { key: "b", lng: 14, lat: 250, href: "/b" }, // 4px apart: tight
      { key: "c", lng: 200, lat: 100, href: "/c" }, { key: "d", lng: 12, lat: 252 }, // d unlinked: no circle, not counted
    ]);
    expect(h.linked).toBe(3);
    expect(h.radii.get("/a")).toBeCloseTo(1.9);
    expect(h.radii.has("/d")).toBe(false);
    expect(h.tight).toBe(2);
  });
});
