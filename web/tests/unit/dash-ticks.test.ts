import { describe, expect, it } from "vitest";
import { ticks } from "@/components/atlas/dash/ticks";

describe("dashboard axis ticks", () => {
  it("reaches the max with round steps", () => {
    const t = ticks(47, String, 4);
    expect(t.list.map((x) => x.v)).toEqual([20, 40, 60]);
    expect(t.max).toBe(60);
  });
  it("returns no ticks, and does not loop, for a chart with no data (NaN, Infinity, 0, negative)", () => {
    for (const bad of [NaN, Infinity, -Infinity, 0, -5]) expect(ticks(bad, String, 4)).toEqual({ max: 1, list: [] });
  });
});
