import { describe, expect, it } from "vitest";
import { commonPeriod, nhbRowNote, nhbSubtitle, nhbTip } from "@/lib/index-labels";

const row = (name: string, yoy: number | null, period: string) => ({ name, yoy, period });
const SAME = [row("Ahmedabad", 5.2, "Q2 FY2025–26"), row("Pune", 7.1, "Q2 FY2025–26"), row("Empty", null, "")];
const MIXED = [row("Ahmedabad", 5.2, "Q2 FY2025–26"), row("Pune", 7.1, "Q1 FY2025–26")];

describe("NHB source labels carry the observed quarter", () => {
  it("names the shared quarter in the subtitle and ignores rows with no value", () => {
    expect(commonPeriod(SAME)).toBe("Q2 FY2025–26");
    expect(nhbSubtitle(SAME)).toContain("Q2 FY2025–26 against a year earlier");
  });
  it("says the quarters differ when they do, and each tip names its own quarter", () => {
    expect(commonPeriod(MIXED)).toBeNull();
    expect(nhbSubtitle(MIXED)).toContain("not all measured in the same quarter");
    expect(nhbTip(MIXED[1])).toContain("NHB RESIDEX, Q1 FY2025–26, lender valuations");
  });
  it("puts each city's own quarter beside its ranked row when quarters differ, including undated and unplaced rows", () => {
    const mixed = [...MIXED, row("Unplaced Town", 3.3, "")];
    expect(nhbSubtitle(mixed)).toContain("beside its row");
    expect(nhbRowNote(mixed, mixed[0])).toBe("Q2 FY2025–26");
    expect(nhbRowNote(mixed, mixed[1])).toBe("Q1 FY2025–26");
    expect(nhbRowNote(mixed, mixed[2])).toBe("quarter not stated");
  });
  it("adds no per-row note when every row shares the quarter", () => {
    expect(nhbRowNote(SAME, SAME[0])).toBeUndefined();
  });
  it("never invents a date: an undated row says so", () => {
    expect(commonPeriod([row("X", 1, "")])).toBeNull();
    expect(nhbTip(row("X", 1, " "))).toContain("quarter not stated");
  });
});
