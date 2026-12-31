import { describe, expect, it } from "vitest";
import { axis, share, span } from "@/lib/tpl";

describe("reference band geometry", () => {
  it("places a range inside 0-100 percent on a log axis", () => {
    const ax = axis([1_000_000, 100_000_000]);
    const s = span(1_000_000, 100_000_000, ax);
    expect(parseFloat(s.left)).toBeGreaterThan(0);
    expect(parseFloat(s.left) + parseFloat(s.width)).toBeLessThanOrEqual(100);
  });
  it("never draws a zero-width band", () => {
    expect(parseFloat(span(5, 5, axis([5, 50])).width)).toBeGreaterThan(0);
  });
  it("a non-zero share is at least 1 percent", () => {
    expect(share(1, 10_000)).toBe("1%");
    expect(share(0, 10)).toBe("0%");
    expect(share(1, 0)).toBe("");
  });
});
