import { describe, expect, it } from "vitest";
import { NO_FILTERS, leadsQuery, rangeText, togglePage } from "@/lib/leads-query";

describe("leads query helpers", () => {
  it("sends only the filters that are set", () => {
    expect(leadsQuery(NO_FILTERS)).toBe("");
    expect(leadsQuery({ ...NO_FILTERS, q: " 3bhk ", status: "won" })).toBe("?q=3bhk&status=won");
    expect(leadsQuery({ ...NO_FILTERS, from: "2027-01-01", to: "2027-01-31" }, 3)).toBe("?from=2027-01-01&to=2027-01-31&page=3");
    expect(leadsQuery({ ...NO_FILTERS, q: "a&b=c" })).toBe("?q=a%26b%3Dc");
  });
  it("describes the visible range", () => {
    expect(rangeText(1, 25, 0)).toBe("none");
    expect(rangeText(2, 25, 61)).toBe("26 to 50 of 61");
    expect(rangeText(3, 25, 61)).toBe("51 to 61 of 61");
  });
  it("selects and clears a page without touching other pages", () => {
    const kept = new Set([99]);
    const on = togglePage(kept, [1, 2]);
    expect([...on].sort((a, b) => a - b)).toEqual([1, 2, 99]);
    expect([...togglePage(on, [1, 2])]).toEqual([99]);
    expect(togglePage(kept, []).size).toBe(1);
  });
});
