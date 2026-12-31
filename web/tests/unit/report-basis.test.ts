import { describe, expect, it } from "vitest";
import { basisText } from "@/lib/report-basis";

describe("measure-aware basis footer (Third Eye 2026-11-27)", () => {
  it("project charts: matched projects of the district total, no 'sample'", () => {
    expect(basisText({ kind: "projects", matched: 59, total: 2684, measure: "by declared start year", date: "24 Nov 2026" })).toBe("Matched projects: 59 of 2,684 · by declared start year · 24 Nov 2026");
    expect(basisText({ kind: "projects", matched: 7, measure: "by type" })).toBe("Matched projects: 7 · by type");
  });
  it("asking ranges: listing n and as-of", () => {
    expect(basisText({ kind: "listings", n: 112, measure: "flat asking band, typical", asOf: "26 Nov 2026" })).toBe("Listings n = 112 · flat asking band, typical · as of 26 Nov 2026");
  });
  it("index lines and context charts never print an N", () => {
    const t = basisText({ kind: "index", source: "RBI house price index (registered transactions)", period: "Q1 FY2026-27", coverage: "city level, 16 points" });
    expect(t).toBe("RBI house price index (registered transactions) · Q1 FY2026-27 · city level, 16 points");
    expect(t).not.toMatch(/\bn =|Based on N|sample/i);
    expect(basisText({ kind: "context", source: "RBI policy repo rate", period: "weekly readings", note: "not a home-loan offer" })).toBe("RBI policy repo rate · weekly readings · not a home-loan offer");
  });
});
