import { describe, expect, it } from "vitest";
import { pct } from "@/lib/console-types";

describe("pct", () => {
  it("is a one-decimal share of the whole", () => expect(pct(1, 8)).toBe("12.5%"));
  it("is n/a, not zero, when there is nothing to divide by", () => expect(pct(0, 0)).toBe("n/a"));
});
