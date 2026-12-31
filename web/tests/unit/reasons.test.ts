import { describe, expect, it } from "vitest";
import { reasonLines, REASON_COPY } from "@/lib/reasons";

describe("status copy", () => {
  it("explains each range reason briefly and without naming or counting sources", () => {
    for (const k of ["limited_data", "prices_vary_widely", "area_measure_not_stated"]) {
      const t = reasonLines([k], "range")[0];
      expect(t.length, k).toBeLessThan(90); // concise
      expect(t).not.toMatch(/source|famil|independent|three|needs|enough|disagree|wider/i); // no source identities, old gates or a fake extra band
    }
    expect(reasonLines(["prices_vary_widely"], "range")[0]).toMatch(/vary widely, so the range is wide/);
    expect(reasonLines(["area_measure_not_stated"], "range")[0]).toMatch(/Indicative: the area measure is not stated/);
  });
  it("has copy for every reason code, with no vendor names", () => {
    for (const k of ["no_price_data", "limited_data", "prices_vary_widely", "area_measure_not_stated", "received_only_date", "public_refresh_pending"]) {
      expect(REASON_COPY[k], k).toBeTruthy();
      expect(REASON_COPY[k]).not.toMatch(/magicbricks|99acres|housing\.com|nobroker|squareyards/i);
    }
  });
  it("falls back to a generic line for an unknown code on a tracking card, and none on a range", () => {
    expect(reasonLines(["brand_new_code"], "coming_soon").length).toBe(1);
    expect(reasonLines(undefined, "range")).toEqual([]);
  });
});
