import { describe, expect, it } from "vitest";
import { finitePoints, splitByFrame } from "@/lib/boards/frame-split";

const P = (name: string, lng: number, lat: number) => ({ name, lng, lat });
describe("map points vs the drawn frame", () => {
  it("drops non-finite coordinates instead of letting a NaN poison the frame", () => {
    expect(finitePoints([P("a", 72.5, 23), P("b", NaN, 23), P("c", 72.6, Infinity)]).map((p) => p.name)).toEqual(["a"]);
  });
  it("splits by frame: inside drawn, outside listed (bounds inclusive)", () => {
    const { inside, outside } = splitByFrame([P("in", 72.5, 23.0), P("edge", 72.4, 22.9), P("out", 72.3, 23.0)], [72.4, 22.9, 72.75, 23.2]);
    expect(inside.map((p) => p.name)).toEqual(["in", "edge"]);
    expect(outside.map((p) => p.name)).toEqual(["out"]);
  });
});

describe("a dropped (non-finite) point is still accounted for", () => {
  it("joins the unplaced list, so plotted + unplaced still equals the places", async () => {
    const { placeable } = await import("@/lib/boards/frame-split");
    const r = placeable([P("a", 72.5, 23), P("b", NaN, 23)], ["c"]);
    expect(r.points.map((p) => p.name)).toEqual(["a"]);
    expect(r.unplaced).toEqual(["c", "b"]);
    expect(r.points.length + r.unplaced.length).toBe(3);
  });
});

describe("malformed boundary extents and duplicate names", () => {
  it("a non-finite or inverted extent falls back to the points' frame", async () => {
    const { safeFrame } = await import("@/lib/boards/frame-split");
    const fb: [number, number, number, number] = [72, 22, 73, 23];
    expect(safeFrame([NaN, 22, 73, 23], fb)).toEqual(fb);
    expect(safeFrame([73, 22, 72, 23], fb)).toEqual(fb);
    expect(safeFrame(null, fb)).toEqual(fb);
    expect(safeFrame([72.4, 22.9, 72.75, 23.2], fb)).toEqual([72.4, 22.9, 72.75, 23.2]);
  });
  it("placeable() never lists the same place twice", async () => {
    const { placeable } = await import("@/lib/boards/frame-split");
    expect(placeable([P("b", NaN, 23)], ["b", "c"]).unplaced).toEqual(["b", "c"]);
  });
});
