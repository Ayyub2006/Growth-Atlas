import { describe, expect, it } from "vitest";
import { packSpans } from "@/components/atlas/dash/group";

/** CSS `grid-auto-flow: dense` placement of items in DOM order on a 3-column grid: each item takes the first row with room for its span. */
const dense = (spans: number[]) => {
  const grid: boolean[][] = [];
  for (const s of spans) {
    let r = 0;
    for (;; r++) {
      grid[r] ??= [false, false, false];
      const c = [0, 1, 2].find((c0) => c0 + s <= 3 && grid[r].slice(c0, c0 + s).every((x) => !x));
      if (c !== undefined) { for (let k = c; k < c + s; k++) grid[r][k] = true; break; }
    }
  }
  return grid;
};

describe("dashboard row packing", () => {
  it("leaves no hole in a 3-column dense grid", () => {
    for (const input of [[1, 1, 1, 1, 1, 2, 1, 1], [2, 1, 1, 1, 1], [2, 2, 2], [1], [1, 1], [2], [3, 1, 2], [1, 2, 1, 2, 1], [1, 1, 1, 1, 1, 1, 1], [2, 2]]) {
      const out = packSpans(input);
      expect(out.length).toBe(input.length);
      expect(dense(out).every((row) => row.every(Boolean)), `${input} -> ${out}`).toBe(true);
    }
  });
  it("keeps a full row as it is and stretches only what cannot fill", () => {
    expect(packSpans([1, 1, 1])).toEqual([1, 1, 1]);
    expect(packSpans([1, 1])).toEqual([1, 2]);
    expect(packSpans([1])).toEqual([3]);
    expect(packSpans([2, 1])).toEqual([2, 1]);
  });
});
