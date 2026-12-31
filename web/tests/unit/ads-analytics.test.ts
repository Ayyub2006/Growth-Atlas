import { describe, expect, it } from "vitest";
import { changeText, linePoints, pctText, presetRange, todayIst } from "@/lib/ads-analytics";

describe("ads analytics helpers", () => {
  it("builds inclusive preset ranges ending today", () => {
    expect(presetRange(7, "2027-01-20")).toEqual({ from: "2027-01-14", to: "2027-01-20" });
    expect(presetRange(28, "2027-03-01")).toEqual({ from: "2027-02-02", to: "2027-03-01" });
  });
  it("uses the IST day, not the UTC day", () => {
    expect(todayIst(new Date("2027-01-20T19:00:00Z"))).toBe("2027-01-21");
    expect(todayIst(new Date("2027-01-20T10:00:00Z"))).toBe("2027-01-20");
  });
  it("never invents a number when there is nothing to compare", () => {
    expect(pctText(null)).toBe("n/a");
    expect(pctText(0.25)).toBe("25.00%");
    expect(changeText({ previous: null, change: null, change_pct: null })).toBe("no earlier data");
    expect(changeText({ previous: 0, change: 4, change_pct: null })).toBe("+4 (earlier: 0)");
    expect(changeText({ previous: 1, change: 3, change_pct: 300 })).toBe("+300.0%");
    expect(changeText({ previous: 10, change: -2, change_pct: -20 })).toBe("-20.0%");
    expect(changeText({ previous: 0.1, change: 0.05, change_pct: 50 }, "ctr")).toBe("+5.00 points");
  });
  it("scales a series into the box and keeps a flat zero series on the baseline", () => {
    expect(linePoints([0, 5, 10], 100, 50, 10)).toBe("0,50.0 50,25.0 100,0.0");
    expect(linePoints([0, 0], 100, 50, 0)).toBe("0,50.0 100,50.0");
    expect(linePoints([], 100, 50, 0)).toBe("");
  });
});
