import { describe, expect, it } from "vitest";
import type { CityAskingData } from "@/lib/api";
import { askingBlocks, askingDescription } from "@/lib/city-asking";

const row = (o: Partial<CityAskingData["rows"][number]>) => ({ source_platform: "MagicBricks", state: "Rajasthan", city: "Jaipur", transaction_type: "Sale" as const, property_type: "Residential", sub_type: "Apartment", bedrooms: "3", as_of: "2026-11-27", n: 40, price_p10: 4_000_000, price_median: 6_500_000, price_p90: 12_000_000, drop_id: "d", ...o });
const data: CityAskingData = {
  id: "city_listing_summary", title: "t", as_of: "2026-11-27", caveats: null,
  rows: [row({}), row({ bedrooms: "2", price_p10: 2_500_000, price_median: 4_000_000, price_p90: 7_000_000 }), row({ sub_type: "all", bedrooms: "all", n: 90 }), row({ as_of: "2026-11-26", n: 5 }), row({ source_platform: "SquareYards", n: 12 })],
  coverage: [{ source_platform: "MagicBricks", transaction_type: "Sale", as_of: "2026-11-27", rows_total: 100, rows_used: 91, rows_out_of_bounds: 6, rows_invalid: 3 }],
};

describe("askingBlocks", () => {
  it("one block per source and transaction, newest capture date only, labelled and city-level", () => {
    const b = askingBlocks(data, "Jaipur");
    expect(b.map((x) => x.source)).toEqual(["Source A", "Source B"]);
    const mb = b[0];
    expect(mb.asOf).toBe("2026-11-27"); // the 26 Nov rows are not mixed into the 27 Nov block
    expect(mb.rows.map((r) => r.label)).toEqual(["2 BHK apartments", "3 BHK apartments", "All residential types (a mix: apartments, houses, villas, floors, PG)"]);
    expect(mb.rows[0].note).toBe("₹40 L"); // the median is its own field, not part of the label
    expect(mb.basis).toContain("91 of 100"); // usable vs delivered is stated
    expect(mb.basis).toContain("not source coverage");
    expect(mb.takeaway).toContain("not an area");
  });
  it("labels an older snapshot with its age but still shows it", () => {
    const old = askingBlocks(data, "Jaipur", new Date("2026-12-20T00:00:00Z"));
    expect(old.length).toBeGreaterThan(0); // never hidden
    expect(old[0].basis).toContain("Older snapshot: captured 23 days ago");
    expect(askingBlocks(data, "Jaipur", new Date("2026-11-28T00:00:00Z"))[0].basis).not.toContain("Older snapshot");
  });
  it("lists buying before renting", () => {
    const d2 = { ...data, rows: [...data.rows, row({ transaction_type: "Rent", price_p10: 10000, price_median: 20000, price_p90: 40000 })] };
    const kinds = askingBlocks(d2, "Jaipur").map((b) => b.id.split("-").pop());
    expect(kinds).toContain("rent");
    expect(kinds.lastIndexOf("sale")).toBeLessThan(kinds.indexOf("rent"));
  });
  it("renders nothing without data and describes ranges only when they exist", () => {
    expect(askingBlocks(null, "Jaipur")).toEqual([]);
    expect(askingBlocks({ ...data, rows: [] }, "Jaipur")).toEqual([]);
    expect(askingDescription([])).toBe("");
    const d = askingDescription(askingBlocks(data, "Jaipur"));
    expect(d).toContain("Source A and Source B");
    expect(d).toContain("2 BHK apartments ₹25 L to ₹70 L"); // the home size is not repeated ("BHK BHK") and the band is stated as a range
    expect(d).not.toMatch(/BHK BHK|apartments apartments/);
  });
});
