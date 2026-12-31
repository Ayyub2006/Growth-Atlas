import { describe, expect, it } from "vitest";
import { localityFindings, peakYear } from "@/lib/findings";
import type { PriceNumber } from "@/lib/api";

const price = (over: Partial<PriceNumber> = {}): PriceNumber => ({ value: null, low: null, high: null, tier: "coming_soon", unit: "inr_per_sqft", measure: "asking_inr_sqft", as_of: null, date_basis: null, ptype: null, area_basis: null, status_reasons: [], ...over });
const base = { name: "Bopal", price: price(), priceAsOf: null, projects: { value: 31, as_of: "2026-11-24" }, future: { value: 31, as_of: "2026-11-24" }, startYears: [{ key: 2022, projects: 4 }, { key: 2023, projects: 14 }, { key: 2024, projects: 9 }], completionYears: [{ key: 2026, projects: 9 }, { key: 2027, projects: 12 }] };

describe("locality findings", () => {
  it("leads with the price range once one exists, then the project count, then a start-year peak", () => {
    const f = localityFindings({ ...base, price: price({ tier: "range", low: 4200, high: 5800, indicative: true }), priceAsOf: "2026-11-01" });
    expect(f).toHaveLength(3);
    expect(f[0]).toMatch(/^Asking range here: ₹4,200–₹5,800\/sqft \(indicative\), as of /);
    expect(f[1]).toMatch(/31 registered projects are matched to Bopal; 31 list a future completion date, as of 24 Nov 2026/);
    expect(f[2]).toBe("Most registered start dates here fall in 2023 (14 projects)."); // dates on the register, never "started construction"
  });
  it("names the property type when the lead range is a house or plot range", () => {
    const f = localityFindings({ ...base, priceType: "plot", price: price({ tier: "range", low: 300, high: 500, indicative: true }) });
    expect(f[0]).toMatch(/^Plot asking range here: ₹300–₹500\/sqft \(indicative\)/);
  });
  it("without a price it still gives 2 or 3 real findings and never boilerplate caveats", () => {
    const f = localityFindings(base);
    expect(f.length).toBeGreaterThanOrEqual(2);
    expect(f.join(" ")).not.toMatch(/not proof|not sale prices|two dated imports|single file/i);
    expect(f[0]).toMatch(/31 registered projects/);
  });
  it("an explicit zero says none are matched; an unknown count never becomes zero", () => {
    const none = { ...base, future: { value: null, as_of: null }, startYears: [], completionYears: [] };
    expect(localityFindings({ ...none, projects: { value: 0, as_of: "2026-11-24" } })).toEqual(["No registered project is matched to Bopal yet."]);
    expect(localityFindings({ ...none, projects: { value: null, as_of: null } })).toEqual(["The project count for Bopal is not available yet."]);
  });
  it("never claims construction started: the wording speaks of registered dates", () => {
    expect(localityFindings(base).join(" ")).not.toMatch(/\bstarted\b|construction began/i);
  });
  it("peakYear ignores non-numeric keys and empty counts, and the latest year wins a tie", () => {
    expect(peakYear([{ key: "unknown", projects: 99 }, { key: 2021, projects: 5 }, { key: 2024, projects: 5 }, { key: 2022, projects: 0 }])).toEqual({ year: 2024, projects: 5 });
    expect(peakYear([])).toBeNull();
  });
});
